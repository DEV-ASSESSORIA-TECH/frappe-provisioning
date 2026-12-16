"""Opt-in ownership orchestration with transaction-aware reservation settlement."""

import sys
from dataclasses import replace
from uuid import uuid4

from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.state import Claim, OwnershipIdentity

ADOPTION_REQUIRED = "existing resource requires explicit adoption"
MISSING_ID = ADOPTION_REQUIRED + "; declare an id to adopt it"


def require_lock():
	import frappe

	from frappe_provisioning.engine.locking import lock_name

	database = frappe.db.sql("SELECT DATABASE()")[0][0]
	name = lock_name(database)
	if frappe.db.sql("SELECT IS_USED_LOCK(%s)=CONNECTION_ID()", (name,))[0][0] != 1:
		raise ProvisioningError("persistent provisioning requires execution_lock through commit or rollback")


def identity(handler, resource):
	result = handler.ownership_identity(resource.spec)
	if (
		not isinstance(result, OwnershipIdentity)
		or not result.logical
		or (result.physical and not result.token)
	):
		raise ProvisioningError("ownership handler returned an invalid stable identity")
	return result


def needs_adoption(change):
	"""Return whether a planned violation only lacks a first explicit adoption."""
	reason = change.differences.get("ownership", (None,))[0]
	return change.action == "violation" and reason in (ADOPTION_REQUIRED, MISSING_ID)


def inspect(plan, handlers, store, run_id="", identities=None):
	if identities is None:
		identities = {id(c.resource): identity(handlers[c.resource.type], c.resource) for c in plan.changes}
	physical = [item.physical for item in identities.values() if item.physical]
	if len(physical) != len(set(physical)):
		raise ProvisioningError("duplicate physical ownership target")
	claims = store.read([key for item in identities.values() for key in item.keys])
	for change in plan.changes:
		if change.resource.policy == "validate" or (change.resource.policy == "default" and change.exists):
			continue
		item = identities[id(change.resource)]
		relevant = [claims[key] for key in item.keys if key in claims]
		reason = None
		for claim in relevant:
			if claim.consumer != change.resource.source.app:
				if change.resource.policy == "managed" or change.action == "create":
					reason = "owned by another consumer"
			elif claim.status != "owned" and claim.run_id != run_id:
				reason = "unresolved ownership requires explicit adoption"
			elif claim.status == "owned" and item.physical and claim.token and item.token != claim.token:
				reason = "record was replaced; explicit adoption is required"
		if change.resource.policy == "managed" and change.exists and not relevant:
			reason = ADOPTION_REQUIRED if change.resource.id is not None else MISSING_ID
		if reason:
			change.action = "violation"
			change.differences = {"ownership": (reason, change.resource.source.app)}
	return identities, claims


class OwnershipExecution:
	def __init__(self, plan, handlers, store, *, journal=None):
		self.plan, self.handlers, self.store = plan, handlers, store
		self.journal = journal
		self.outcome_registered = False
		self.run_id = journal.run_id if journal is not None else uuid4().hex
		self.original = {}
		self.reservations = {}
		self.resources = {}
		self.completed = {}
		self.failed_schema = set()
		self.closed = False
		self.succeeded = False
		self.primary_error = None
		self.settlement_error = None

	def reserve(self, changes):
		from frappe_provisioning.engine.planner import Plan

		subset = Plan(list(changes))
		identities = {
			id(c.resource): identity(self.handlers[c.resource.type], c.resource) for c in subset.changes
		}
		# Under the execution lock, keys already reserved by this run cannot change: skip state round trips.
		if all(self.reserved(change.resource, identities[id(change.resource)]) for change in subset.writes):
			for change in subset.writes:
				self.resources[id(change.resource)] = (change.resource, identities[id(change.resource)])
			return
		identities, claims = inspect(subset, self.handlers, self.store, self.run_id, identities)
		if subset.violations:
			raise ProvisioningError(
				"ownership changed or requires adoption; nothing in this batch was applied"
			)
		desired = []
		for change in subset.writes:
			item = identities[id(change.resource)]
			self.resources[id(change.resource)] = (change.resource, item)
			for key in item.keys:
				if key not in self.original:
					self.original[key] = claims.get(key)
				claim = Claim(key, change.resource.source.app, "reserved", self.run_id, item.token)
				desired.append(claim)
				self.reservations[key] = claim
		if desired:
			self.store.reserve(desired, run_id=self.run_id)

	def reserved(self, resource, item):
		return all(
			self.reservations.get(key) == Claim(key, resource.source.app, "reserved", self.run_id, item.token)
			for key in item.keys
		)

	def before_write(self, changes):
		if self.journal is not None:
			self.journal.batch("batch_apply", changes, schema_attempted=self.plan.execution.schema_attempted)

	def after_batch(self, changes):
		desired = []
		for change in changes:
			item = identity(self.handlers[change.resource.type], change.resource)
			if not item.physical:
				raise ProvisioningError("written resource cannot be resolved; ownership remains uncertain")
			self.completed[id(change.resource)] = item
			for key in item.keys:
				if key not in self.original:
					self.original[key] = None
				claim = Claim(key, change.resource.source.app, "reserved", self.run_id, item.token)
				if self.reservations.get(key) != claim:
					self.reservations[key] = claim
					desired.append(claim)
		if desired:
			self.store.reserve(desired, run_id=self.run_id)
		if self.journal is not None:
			self.journal.batch(
				"batch_completed", changes, schema_attempted=self.plan.execution.schema_attempted
			)

	def register_outcome(self):
		import frappe

		frappe.db.after_commit.add(lambda: self.settle_callback("commit"))
		frappe.db.after_rollback.add(lambda: self.settle_callback("rollback"))
		self.outcome_registered = True

	def settle_callback(self, outcome):
		active = sys.exception()
		try:
			self.settle(outcome)
		except BaseException as cleanup_error:
			if outcome == "commit" and isinstance(cleanup_error, Exception):
				# The commit is already durable; raising here would report it as failed and skip later callbacks.
				self.settlement_error = cleanup_error
				return
			if self.primary_error is None or active is not self.primary_error:
				raise
			self.primary_error.add_note("State settlement failed: " + type(cleanup_error).__name__)

	def settle(self, outcome):
		if self.closed:
			return
		failure = None
		try:
			self._settle_claims(outcome)
		except BaseException as error:
			failure = error
		if self.journal is not None:
			try:
				self.journal.transaction(outcome, state_error=failure)
			except BaseException as journal_error:
				if failure is None:
					failure = journal_error
				else:
					failure.add_note("History settlement failed: " + type(journal_error).__name__)
			finally:
				self.journal.close()
		if failure is not None:
			raise failure

	def _settle_claims(self, outcome):
		if self.closed:
			return
		self.succeeded = False
		require_lock()
		results = {}
		for resource_id, (resource, before) in self.resources.items():
			current = identity(self.handlers[resource.type], resource)
			completed = self.completed.get(resource_id)
			for key in set(before.keys) | (set(completed.keys) if completed else set()):
				original = self.original.get(key)
				if completed and current.physical == completed.physical and current.token == completed.token:
					results[key] = Claim(key, resource.source.app, "owned", token=current.token)
				elif (
					original
					and resource_id not in self.failed_schema
					and original.status == "owned"
					and (not current.physical or original.token == current.token)
				):
					results[key] = original
				elif outcome == "rollback" and not current.physical:
					results[key] = None
				else:
					results[key] = Claim(key, resource.source.app, "uncertain", self.run_id, current.token)
		self.store.finish(self.run_id, results)
		verified = self.store.read(results)
		if any(verified.get(key) != claim for key, claim in results.items()):
			raise ProvisioningError("ownership settlement changed concurrently or could not be verified")
		self.closed = True

	def failed(self, error):
		self.primary_error = error
		state = self.plan.execution
		if state is not None and state.stage == "apply":
			self.failed_schema = {
				id(change.resource)
				for change in state.current_batch
				if self.handlers[change.resource.type].changes_schema
			}
		try:
			uncertain = {key: replace(claim, status="uncertain") for key, claim in self.reservations.items()}
			self.store.finish(self.run_id, uncertain)
		except BaseException as state_error:
			error.add_note("State persistence failed: " + type(state_error).__name__)
		try:
			self.register_outcome()
		except BaseException as callback_error:
			error.add_note("State callback registration failed: " + type(callback_error).__name__)

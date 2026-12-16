"""Durable execution observations, never a substitute for resource transaction control."""

import sys

from frappe_provisioning.engine.json_report import format_json_report
from frappe_provisioning.engine.json_values import loads
from frappe_provisioning.engine.planner import ExecutionState, Plan
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.state.history import HistoryStore, new_record, retention_cutoff, utc_now


class RunJournal:
	def __init__(self, store, operation, consumers, actor, *, on_close=None):
		self.store = store
		self.record = new_record(operation, consumers, actor)
		self.run_id = self.record["run_id"]
		self.operation = operation
		self.schema_attempted = False
		self.primary_error = None
		self._settled = False
		self.settlement_error = None
		self._on_close = on_close or (lambda: None)
		store.start_run(self.record)

	def event(self, kind, data, *, updates=None):
		self.store.append_event(self.run_id, kind, data, updates=updates)

	def batch(self, kind, changes, *, schema_attempted):
		self.schema_attempted |= schema_attempted
		subset = Plan(
			list(changes),
			applied=list(changes) if kind == "batch_completed" else None,
			execution=ExecutionState(
				status="running",
				stage="apply",
				current_batch=list(changes) if kind == "batch_apply" else [],
				schema_attempted=self.schema_attempted,
			),
		)
		report = loads(format_json_report(subset, operation="apply"))
		self.event(kind, {"report": report}, updates={"schema_attempted": self.schema_attempted})

	def execution(self, plan=None, *, error=None, references=()):
		self.primary_error = error
		self.schema_attempted |= bool(plan and plan.execution and plan.execution.schema_attempted)
		updates = {
			"status": "failed" if error is not None else "completed",
			"completed_at": utc_now(),
			"schema_attempted": self.schema_attempted,
		}
		data = {}
		if self.operation == "apply":
			try:
				report = loads(format_json_report(plan, operation="apply", error=error))
			except Exception:
				if error is None:
					raise
				report = loads(format_json_report(operation="apply", error=error))
			data["report"] = report
			updates["result"] = report
		else:
			data["references"] = list(references)
			if error is not None:
				import re

				name = type(error).__name__
				data["error_type"] = name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", name) else "Exception"
		self.event("execution_failed" if error is not None else "execution_completed", data, updates=updates)

	def transaction(self, outcome, *, state_error=None):
		if self._settled:
			return
		outcome = {"commit": "committed", "rollback": "rolled_back_open_transaction"}.get(outcome, outcome)
		self.event(
			"transaction_settled",
			{"transaction_outcome": outcome, "schema_commits_possible": self.schema_attempted},
			updates={"transaction_outcome": outcome},
		)
		self._settled = True
		if state_error is not None:
			self.event("state_finalization_failed", {"error_type": type(state_error).__name__})

	def close(self):
		self._on_close()

	def settle_callback(self, outcome):
		active = sys.exception()
		try:
			self.transaction(outcome)
		except BaseException as cleanup_error:
			if outcome == "commit" and isinstance(cleanup_error, Exception):
				# The commit is already durable; keep the failure instead of raising it from commit().
				self.settlement_error = cleanup_error
				return
			if self.primary_error is None or active is not self.primary_error:
				raise
			self.primary_error.add_note("History settlement failed: " + type(cleanup_error).__name__)
		finally:
			self.close()

	def register_outcome(self):
		import frappe

		frappe.db.after_commit.add(lambda: self.settle_callback("commit"))
		frappe.db.after_rollback.add(lambda: self.settle_callback("rollback"))


def begin_journal(store, operation, consumers):
	if not isinstance(store, HistoryStore):
		return None
	import frappe

	connection = frappe.db._conn
	active = getattr(frappe.local, "provisioning_active_history", {})
	if any(value is connection for value in active.values()):
		raise ProvisioningError(
			"finish the current tracked transaction before another provisioning operation"
		)
	active = {key: value for key, value in active.items() if value is connection}
	frappe.local.provisioning_active_history = active
	# The caller holds the database execution lock; prior cooperative operations cannot still be running.
	seen = set()
	while pending := store.pending_runs():
		for record in pending:
			if record["run_id"] in seen:
				raise ProvisioningError("history backend did not confirm recovery of an interrupted run")
			seen.add(record["run_id"])
			updates = {"transaction_outcome": "unknown"}
			if record["status"] == "running":
				updates.update(status="interrupted", completed_at=utc_now())
			store.append_event(
				record["run_id"], "interrupted", {"transaction_outcome": "unknown"}, updates=updates
			)
	if (days := frappe.conf.get("provisioning_history_retention_days")) is not None:
		# Opt-in retention runs only under the execution lock, before the new run is recorded.
		store.prune_runs(before=retention_cutoff(days), dry_run=False)
	journal = RunJournal(
		store, operation, consumers, frappe.session.user, on_close=lambda: active.pop(journal.run_id, None)
	)
	active[journal.run_id] = connection
	return journal


def note_failure(journal, plan, error, *, references=(), metadata=False):
	if journal is None:
		return
	try:
		journal.execution(plan, error=error, references=references)
		if metadata:
			journal.transaction("unknown")
	except BaseException as journal_error:
		error.add_note("History persistence failed: " + type(journal_error).__name__)
	if metadata:
		journal.close()

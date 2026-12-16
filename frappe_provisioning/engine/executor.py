from itertools import groupby

from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.planner import ExecutionState, Plan, plan_resource, register_targets
from frappe_provisioning.engine.resource import ProvisioningError


def execute(plan: Plan, handlers: dict[str, Handler], *, observer=None) -> None:
	"""Apply and verify a plan, retaining progress on failure; the caller owns transactions."""
	plan.applied = []
	plan.unstable = []
	plan.final_violations = []
	plan.execution = state = ExecutionState()
	try:
		apply_batches(plan, handlers, state, observer)
		verify(plan, handlers, state)
	except BaseException:
		state.status = "failed"
		raise
	state.current_batch = []
	state.status = "completed"


def apply_batches(plan, handlers, state, observer=None):
	if plan.violations:
		raise ProvisioningError(
			"plan has violations; nothing was applied:\n"
			+ "\n".join(f"- {change.resource} ({change.resource.source})" for change in plan.violations)
		)
	targets = {}
	refresh = False
	for resource_type, changes in groupby(plan.changes, key=lambda change: change.resource.type):
		handler = handlers[resource_type]
		state.stage = "preflight"
		state.current_batch = list(changes)
		batch = Plan(
			[plan_resource(change.resource, handler) if refresh else change for change in state.current_batch]
		)
		if batch.violations:
			raise ProvisioningError(
				"site changed after planning; remaining resources were not applied:\n"
				+ "\n".join(f"- {change.resource} ({change.resource.source})" for change in batch.violations)
			)
		register_targets(targets, batch.changes)
		if observer is not None:
			observer.reserve(batch.changes)
		for change in batch.writes:
			handler.check_write(change)
		if batch.writes:
			state.stage = "apply"
			state.current_batch = batch.writes
			state.schema_attempted |= handler.changes_schema
			if observer is not None and hasattr(observer, "before_write"):
				observer.before_write(batch.writes)
			handler.apply_changes(batch.writes)
			plan.applied.extend(batch.writes)
			if observer is not None:
				observer.after_batch(batch.writes)
			refresh |= handler.changes_schema
		state.current_batch = []


def verify(plan, handlers, state):
	state.stage = "verify"
	written = {id(change.resource) for change in plan.applied}
	created = {id(change.resource) for change in plan.applied if change.action == "create"}
	for change in plan.changes:
		if change.resource.policy not in {"managed", "validate"} and id(change.resource) not in written:
			continue
		state.current_batch = [change]
		check = plan_resource(change.resource, handlers[change.resource.type])
		if check.action in {"create", "update"}:
			plan.unstable.append(check)
		elif check.action == "violation":
			plan.final_violations.append(check)
		elif id(change.resource) in created and check.differences:
			# Policies that never update existing resources still report differences of their own creates.
			plan.unstable.append(check)
	if plan.final_violations:
		state.current_batch = plan.final_violations[:]
		raise ProvisioningError(
			"final validation failed after apply:\n"
			+ "\n".join(f"- {change.resource} ({change.resource.source})" for change in plan.final_violations)
		)

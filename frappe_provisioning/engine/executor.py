from itertools import groupby

from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.planner import Plan, plan_resource, register_targets
from frappe_provisioning.engine.resource import ProvisioningError


def execute(plan: Plan, handlers: dict[str, Handler]) -> None:
	"""Write the plan's creates and updates, in plan order, then check that the site matches.

	A plan with violations writes nothing. Changes that still differ after the writes are stored in
	`plan.unstable`: the site changed the declared value on save. After a write by a handler that changes
	schema, later batches are reread against the site before writing; `plan.applied` holds the writes
	performed. The caller owns the transaction: this function does not commit.
	"""
	if plan.violations:
		raise ProvisioningError(
			"plan has violations; nothing was applied:\n"
			+ "\n".join(f"- {change.resource} ({change.resource.source})" for change in plan.violations)
		)

	writes = []
	targets = {}
	refresh = False
	for resource_type, changes in groupby(plan.changes, key=lambda change: change.resource.type):
		handler = handlers[resource_type]
		batch = Plan([plan_resource(change.resource, handler) if refresh else change for change in changes])
		if batch.violations:
			raise ProvisioningError(
				"site changed after planning; remaining resources were not applied:\n"
				+ "\n".join(f"- {change.resource} ({change.resource.source})" for change in batch.violations)
			)
		register_targets(targets, batch.changes)
		if batch.writes:
			handler.apply_changes(batch.writes)
			refresh = refresh or handler.changes_schema
			writes.extend(batch.writes)
	plan.applied = writes

	written = {id(change.resource) for change in writes}
	check = Plan(
		[
			plan_resource(change.resource, handlers[change.resource.type])
			for change in plan.changes
			if change.resource.policy in {"managed", "validate"} or id(change.resource) in written
		]
	)
	plan.unstable = check.writes
	plan.final_violations = check.violations
	if plan.final_violations:
		raise ProvisioningError(
			"final validation failed after apply:\n"
			+ "\n".join(f"- {change.resource} ({change.resource.source})" for change in plan.final_violations)
		)

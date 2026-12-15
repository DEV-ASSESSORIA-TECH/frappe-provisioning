from itertools import groupby

from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.planner import Plan, plan_resource
from frappe_provisioning.engine.resource import ProvisioningError


def execute(plan: Plan, handlers: dict[str, Handler]) -> None:
	"""Write the plan's creates and updates, in plan order, then check that the site matches.

	A plan with violations writes nothing. Changes that still differ after the writes are stored in
	`plan.unstable`: the site changed the declared value on save. The caller owns the transaction: this
	function does not commit.
	"""
	if plan.violations:
		raise ProvisioningError(
			"plan has violations; nothing was applied:\n"
			+ "\n".join(f"- {change.resource} ({change.resource.source})" for change in plan.violations)
		)

	writes = []
	refresh = False
	for resource_type, changes in groupby(plan.changes, key=lambda change: change.resource.type):
		handler = handlers[resource_type]
		batch = Plan([plan_resource(change.resource, handler) if refresh else change for change in changes])
		if batch.violations:
			raise ProvisioningError("site changed after planning; remaining resources were not applied")
		if batch.writes:
			handler.apply_changes(batch.writes)
			refresh = refresh or any(handler.planning_effect(change) is not None for change in batch.writes)
			writes.extend(batch.writes)

	if writes:
		check = Plan([plan_resource(change.resource, handlers[change.resource.type]) for change in writes])
		plan.unstable = check.writes

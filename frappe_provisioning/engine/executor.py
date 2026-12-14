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

	writes = plan.writes
	for resource_type, changes in groupby(plan.changes, key=lambda change: change.resource.type):
		batch = Plan(list(changes)).writes
		if batch:
			handlers[resource_type].apply_changes(batch)

	if writes:
		check = Plan([plan_resource(change.resource, handlers[change.resource.type]) for change in writes])
		plan.unstable = check.writes

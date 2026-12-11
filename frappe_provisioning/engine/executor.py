from itertools import groupby

from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.planner import Plan, build_plan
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
	for resource_type, changes in groupby(writes, key=lambda change: change.resource.type):
		handlers[resource_type].apply_changes(list(changes))

	if writes:
		check = build_plan([change.resource for change in writes], handlers)
		plan.unstable = check.writes

from frappe_provisioning.engine import policies
from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.planner import Plan
from frappe_provisioning.engine.resource import ProvisioningError


def execute(plan: Plan, handlers: dict[str, Handler]) -> None:
	"""Write the plan's creates and updates, in plan order.

	A plan with violations writes nothing. The caller owns the transaction: this function does not commit.
	"""
	if plan.violations:
		raise ProvisioningError(
			"plan has violations; nothing was applied:\n"
			+ "\n".join(f"- {change.resource} ({change.resource.source})" for change in plan.violations)
		)

	for change in plan.writes:
		handler = handlers[change.resource.type]
		if change.action == policies.CREATE:
			handler.create(change.resource.spec)
		else:
			handler.update(
				change.resource.spec, {name: declared for name, (_, declared) in change.differences.items()}
			)

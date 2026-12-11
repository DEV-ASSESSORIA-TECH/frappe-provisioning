from frappe_provisioning.engine import policies
from frappe_provisioning.engine.planner import Change, Plan

SYMBOLS = {policies.CREATE: "+", policies.UPDATE: "~", policies.VIOLATION: "!"}


def format_plan(plan: Plan) -> str:
	"""Text report of a plan: one block per create, update or violation, then a summary line."""
	lines = []
	for change in plan.changes:
		if change.action != policies.UNCHANGED:
			lines.extend(format_change(change))
	for change in plan.unstable:
		lines.append(
			f"? unstable {change.resource} ({change.resource.source}): the site changed the value on save"
		)
		lines.extend(format_differences(change))
	lines.append(summary(plan))
	return "\n".join(lines)


def format_change(change: Change) -> list[str]:
	resource = change.resource
	lines = [f"{SYMBOLS[change.action]} {change.action} {resource.type} {resource.key} ({resource.source})"]
	if change.action == policies.VIOLATION and not change.exists:
		lines.append("    missing on the site")
	lines.extend(format_differences(change))
	return lines


def format_differences(change: Change) -> list[str]:
	return [
		f"    {name}: {current!r} -> {declared!r}" for name, (current, declared) in change.differences.items()
	]


def summary(plan: Plan) -> str:
	counts = {action: len(plan.by_action(action)) for action in [*SYMBOLS, policies.UNCHANGED]}
	return (
		f"Plan: {counts[policies.CREATE]} to create, {counts[policies.UPDATE]} to update, "
		f"{counts[policies.UNCHANGED]} unchanged, {counts[policies.VIOLATION]} violations"
		+ (f", {len(plan.unstable)} unstable." if plan.unstable else ".")
	)

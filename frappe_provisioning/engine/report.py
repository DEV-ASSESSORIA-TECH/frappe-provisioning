from frappe_provisioning.engine import policies
from frappe_provisioning.engine.planner import Change, Plan

SYMBOLS = {policies.CREATE: "+", policies.UPDATE: "~", policies.VIOLATION: "!"}


def format_plan(plan: Plan) -> str:
	"""Text report of a plan: one block per create, update or violation, then a summary line."""
	lines = [line for source in plan.sources for line in format_source(source)]
	for change in plan.changes:
		if change.action != policies.UNCHANGED:
			lines.extend(format_change(change))
	if applied_differs(plan):
		lines.append("Applied after rereading the site:")
		for change in plan.applied:
			lines.extend(format_change(change))
	for change in plan.final_violations:
		lines.append("Final validation:")
		lines.extend(format_change(change))
	for change in plan.unstable:
		lines.append(f"? unstable {change.resource} ({change.resource.source}): the site differs after apply")
		lines.extend(format_differences(change))
	if plan.execution and plan.execution.status == "failed":
		lines.append(format_execution(plan))
	lines.append(summary(plan))
	return "\n".join(lines)


def format_source(source: dict) -> list[str]:
	"""One line per external source with its revision, then one line per skipped group."""
	revision = source.get("revision") or {}
	if revision.get("vcs") == "git":
		state = f"at {revision['commit'][:12]}" if revision["commit"] else "without commits"
		if revision["tags"]:
			state += f" ({', '.join(revision['tags'])})"
		if revision["dirty"]:
			state += " with uncommitted changes"
	elif revision:
		state = f"without Git revision ({revision['reason']})"
	else:
		state = "without Git revision"
	lines = [f"Source {source['name']}: {source['root']} {state}"]
	for group in source["groups"]:
		if group["status"] == "skipped":
			lines.append(f"    skipped {group['path']}: missing {', '.join(group['missing_apps'])}")
	return lines


def format_sources(sources: list[dict]) -> str:
	"""Text listing of described sources, with manifest counts of active groups when present."""
	lines = []
	for source in sources:
		lines.extend(format_source(source)[:1])
		for group in source["groups"]:
			if group["status"] == "skipped":
				lines.append(f"    {group['path']}: skipped, missing {', '.join(group['missing_apps'])}")
			else:
				lines.append(f"    {group['path']}: {group.get('files', 0)} manifest(s)")
	return "\n".join(lines)


def format_change(change: Change) -> list[str]:
	resource = change.resource
	lines = [f"{SYMBOLS[change.action]} {change.action} {resource} ({resource.source})"]
	if change.action == policies.VIOLATION and not change.exists:
		lines.append("    missing on the site")
	lines.extend(format_differences(change))
	return lines


def format_differences(change: Change) -> list[str]:
	return [
		f"    {name}: {current!r} -> {declared!r}" for name, (current, declared) in change.differences.items()
	]


def applied_differs(plan: Plan) -> bool:
	"""Whether the writes performed differ from the planned writes, after a schema reread."""

	if plan.execution and plan.execution.status == "failed":
		return False

	def describe(change):
		return id(change.resource), change.action, repr(change.differences)

	return plan.applied is not None and list(map(describe, plan.applied)) != list(map(describe, plan.writes))


def summary(plan: Plan) -> str:
	counts = {action: len(plan.by_action(action)) for action in [*SYMBOLS, policies.UNCHANGED]}
	return (
		f"Plan: {counts[policies.CREATE]} to create, {counts[policies.UPDATE]} to update, "
		f"{counts[policies.UNCHANGED]} unchanged, {counts[policies.VIOLATION]} violations"
		+ (f", {len(plan.final_violations)} final violations" if plan.final_violations else "")
		+ (f", {len(plan.unstable)} unstable" if plan.unstable else "")
		+ (f", {len(plan.applied)} applied after reread." if applied_differs(plan) else ".")
	)


def format_execution(plan: Plan) -> str:
	"""Failure diagnostics without claiming that writes committed or rolled back."""
	state = plan.execution
	if state is None:
		return ""
	lines = [
		f"Execution {state.status} during {state.stage}.",
		f"Completed writes (not confirmed commits): {len(plan.applied or [])}.",
	]
	for change in plan.applied or []:
		lines.append(f"- completed {change.resource} ({change.resource.source})")
	if state.current_batch:
		label = {"apply": "possibly partial", "preflight": "not started", "verify": "being verified"}[
			state.stage
		]
		lines.append(f"Current batch ({label}):")
		lines.extend(f"- {change.resource} ({change.resource.source})" for change in state.current_batch)
	if state.schema_attempted:
		lines.append(
			"Schema writes were attempted; metadata and preceding writes may already be committed, even if DDL failed."
		)
	return "\n".join(lines)

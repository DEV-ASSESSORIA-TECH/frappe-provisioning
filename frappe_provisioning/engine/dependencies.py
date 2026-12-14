"""Validate declaration IDs and order resources before handlers read their state."""

import heapq
import re

from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.resource import ProvisioningError, Resource

ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*", re.ASCII)


def valid_id(value) -> bool:
	return isinstance(value, str) and ID_PATTERN.fullmatch(value) is not None


def valid_reference(value) -> bool:
	return (
		isinstance(value, str)
		and 1 <= len(value.split(":")) <= 2
		and all(valid_id(part) for part in value.split(":"))
	)


def qualify(app: str, reference: str) -> str:
	return reference if ":" in reference else f"{app}:{reference}"


def declaration_errors(entry: dict) -> list[str]:
	errors = []
	if "id" in entry and not valid_id(entry["id"]):
		errors.append(
			"'id' must start with an ASCII letter or number and contain only letters, numbers, _, - or ."
		)
	dependencies = entry.get("depends_on", [])
	if not isinstance(dependencies, list):
		return [*errors, "'depends_on' must be a list"]
	for reference in dependencies:
		if not valid_reference(reference):
			errors.append(f"invalid dependency {reference!r}; expected an ID or app:ID")
	return errors


def order_resources(resources: list[Resource], handlers: dict[str, Handler]) -> list[Resource]:
	identifiers = {}
	errors = []
	for index, resource in enumerate(resources):
		if resource.type not in handlers:
			errors.append(f"{resource.source}: unknown resource type '{resource.type}'")
		entry = {"depends_on": list(resource.depends_on)}
		if resource.id is not None:
			entry["id"] = resource.id
		errors.extend(f"{resource.source}: {error}" for error in declaration_errors(entry))
		if resource.id is not None and valid_id(resource.id):
			identifier = f"{resource.source.app}:{resource.id}"
			if identifier in identifiers:
				previous = resources[identifiers[identifier]]
				errors.append(
					f"{resource.source}: ID '{identifier}' is already declared at {previous.source}"
				)
			else:
				identifiers[identifier] = index

	prerequisites = [[] for _ in resources]
	dependents = [[] for _ in resources]
	for index, resource in enumerate(resources):
		seen = set()
		for reference in resource.depends_on:
			if not valid_reference(reference):
				continue
			identifier = qualify(resource.source.app, reference)
			if identifier in seen:
				errors.append(f"{resource.source}: repeated dependency '{identifier}'")
				continue
			seen.add(identifier)
			target = identifiers.get(identifier)
			if target is None:
				errors.append(f"{resource.source}: dependency '{identifier}' does not exist")
			elif target == index:
				errors.append(f"{resource.source}: resource cannot depend on itself ('{identifier}')")
			else:
				prerequisites[index].append(target)
				dependents[target].append(index)
	if errors:
		raise ProvisioningError("invalid dependencies:\n" + "\n".join(f"- {error}" for error in errors))

	def priority(index):
		resource = resources[index]
		return handlers[resource.type].order, resource.type, index

	indegrees = [len(targets) for targets in prerequisites]
	ready = [priority(index) for index, count in enumerate(indegrees) if count == 0]
	heapq.heapify(ready)
	ordered = []
	while ready:
		_, _, index = heapq.heappop(ready)
		ordered.append(resources[index])
		for dependent in dependents[index]:
			indegrees[dependent] -= 1
			if indegrees[dependent] == 0:
				heapq.heappush(ready, priority(dependent))
	if len(ordered) != len(resources):
		cycle = find_cycle(prerequisites, {index for index, count in enumerate(indegrees) if count})
		path = " -> ".join(
			f"{resources[index].source.app}:{resources[index].id} ({resources[index].source})"
			for index in cycle
		)
		raise ProvisioningError(f"dependency cycle: {path}")
	return ordered


def find_cycle(prerequisites: list[list[int]], remaining: set[int]) -> list[int]:
	complete = set()
	for start in sorted(remaining):
		if start in complete:
			continue
		path = [start]
		active = {start: 0}
		stack = [(start, iter(prerequisites[start]))]
		while stack:
			index, targets = stack[-1]
			target = next(targets, None)
			if target is None:
				stack.pop()
				path.pop()
				active.pop(index)
				complete.add(index)
			elif target in active:
				return [*path[active[target] :], target]
			elif target in remaining and target not in complete:
				active[target] = len(path)
				path.append(target)
				stack.append((target, iter(prerequisites[target])))
	return []

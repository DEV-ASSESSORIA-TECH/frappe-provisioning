from dataclasses import dataclass, field
from typing import Any

from frappe_provisioning.engine import policies
from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.resource import Resource


@dataclass
class Change:
	"""What a plan does with one resource."""

	resource: Resource
	action: str
	exists: bool
	# attribute -> (site value, declared value)
	differences: dict[str, tuple[Any, Any]] = field(default_factory=dict)


@dataclass
class Plan:
	changes: list[Change]
	# Filled by the executor: writes after which the site still differs from the manifest.
	unstable: list[Change] = field(default_factory=list)

	def by_action(self, action: str) -> list[Change]:
		return [change for change in self.changes if change.action == action]

	@property
	def violations(self) -> list[Change]:
		return self.by_action(policies.VIOLATION)

	@property
	def writes(self) -> list[Change]:
		return [change for change in self.changes if change.action in (policies.CREATE, policies.UPDATE)]


def build_plan(resources: list[Resource], handlers: dict[str, Handler]) -> Plan:
	"""Compare every resource with the site. Writes nothing."""
	ordered = sorted(
		enumerate(resources), key=lambda item: (handlers[item[1].type].order, item[1].type, item[0])
	)
	return Plan([plan_resource(resource, handlers[resource.type]) for _, resource in ordered])


def plan_resource(resource: Resource, handler: Handler) -> Change:
	current = handler.read(resource.spec)
	exists = current is not None
	differences = diff(resource.spec, current, handler.compared_fields(resource.spec)) if exists else {}
	action = policies.POLICIES[resource.policy](exists, differences)
	return Change(resource, action, exists, differences)


def diff(spec: dict[str, Any], current: dict[str, Any], fields: list[str]) -> dict[str, tuple[Any, Any]]:
	return {
		name: (current.get(name), spec[name])
		for name in fields
		if normalize(current.get(name)) != normalize(spec[name])
	}


def normalize(value: Any) -> str:
	"""Comparable form of a value: the database returns `0`, `"0"` or `None` for what a manifest writes as
	`false`, `0` or `""`."""
	if value is None:
		return ""
	if isinstance(value, bool):
		value = int(value)
	if isinstance(value, float) and value.is_integer():
		value = int(value)
	return str(value)

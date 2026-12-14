from dataclasses import dataclass, field
from typing import Any

from frappe_provisioning.engine import policies
from frappe_provisioning.engine.comparison import diff as diff
from frappe_provisioning.engine.comparison import normalize as normalize
from frappe_provisioning.engine.dependencies import order_resources
from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.resource import ProvisioningError, Resource


@dataclass
class Change:
	"""What a plan does with one resource."""

	resource: Resource
	action: str
	exists: bool
	# attribute -> (site value, declared value)
	differences: dict[str, tuple[Any, Any]] = field(default_factory=dict)
	target: tuple[str, str] | None = None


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
	ordered = order_resources(resources, handlers)
	changes = [plan_resource(resource, handlers[resource.type]) for resource in ordered]
	targets = {}
	errors = []
	for change in changes:
		if change.target is None:
			continue
		if previous := targets.get(change.target):
			errors.append(
				f"{change.resource.source}: target {change.target!r} is already declared at {previous.source}"
			)
		else:
			targets[change.target] = change.resource
	if errors:
		raise ProvisioningError("duplicate resolved targets:\n" + "\n".join(errors))
	return Plan(changes)


def plan_resource(resource: Resource, handler: Handler) -> Change:
	current = handler.read(resource.spec)
	exists = current is not None
	differences = (
		handler.compare(resource.spec, current) if exists else handler.compare_missing(resource.spec)
	)
	action = policies.POLICIES[resource.policy](exists, differences)
	return Change(
		resource,
		action,
		exists,
		differences,
		handler.resolved_identity(resource.spec, current) if exists else None,
	)

from dataclasses import dataclass, field
from typing import Any, Literal

from frappe_provisioning.engine import policies
from frappe_provisioning.engine.comparison import diff as diff
from frappe_provisioning.engine.comparison import normalize as normalize
from frappe_provisioning.engine.dependencies import order_resources, qualify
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
class ExecutionState:
	"""Observed execution progress; completed writes do not establish commit status."""

	status: Literal["running", "completed", "failed"] = "running"
	stage: Literal["preflight", "apply", "verify"] = "preflight"
	current_batch: list[Change] = field(default_factory=list)
	schema_attempted: bool = False


@dataclass
class Plan:
	changes: list[Change]
	# Final managed drift and disappeared writes, including initially unchanged managed resources.
	unstable: list[Change] = field(default_factory=list)
	# Completed batches, updated during execution. Does not establish which writes were committed.
	applied: list[Change] | None = None
	final_violations: list[Change] = field(default_factory=list)
	execution: ExecutionState | None = None
	# Value-free descriptions of the external sources read, with their revisions.
	sources: list[dict] = field(default_factory=list)

	def by_action(self, action: str) -> list[Change]:
		return [change for change in self.changes if change.action == action]

	@property
	def violations(self) -> list[Change]:
		return self.by_action(policies.VIOLATION)

	@property
	def writes(self) -> list[Change]:
		return [change for change in self.changes if change.action in (policies.CREATE, policies.UPDATE)]


@dataclass(frozen=True)
class PlanningNode:
	position: int
	parents: tuple["PlanningNode", ...]
	effect: Any
	violation: Resource | None
	has_context: bool = field(init=False)

	def __post_init__(self):
		object.__setattr__(
			self,
			"has_context",
			self.effect is not None
			or self.violation is not None
			or any(parent.has_context for parent in self.parents),
		)


def ancestor_context(parents):
	"""Materialize only the current reader's context from shared direct dependency edges."""
	seen = set()
	stack = list(parents)
	effects, violations = [], []
	while stack:
		node = stack.pop()
		if node.position in seen or not node.has_context:
			continue
		seen.add(node.position)
		if node.effect is not None:
			effects.append(node)
		if node.violation is not None:
			violations.append(node)
		stack.extend(node.parents)
	return (
		[node.effect for node in sorted(effects, key=lambda node: node.position)],
		[node.violation for node in sorted(violations, key=lambda node: node.position)],
	)


def build_plan(resources: list[Resource], handlers: dict[str, Handler]) -> Plan:
	"""Compare every resource with the site. Writes nothing."""
	ordered = order_resources(resources, handlers)
	changes = []
	nodes = {}
	cache = {}
	for resource in ordered:
		parents = tuple(nodes[qualify(resource.source.app, reference)] for reference in resource.depends_on)
		effects, violated = ancestor_context(parents)
		handler = handlers[resource.type]
		reader = handler.for_plan(effects, cache=cache)
		try:
			change = plan_resource(resource, reader)
		except ProvisioningError as error:
			if not violated:
				raise
			blocking = ", ".join(str(item) for item in violated)
			raise ProvisioningError(
				f"{resource.source}: {resource} cannot be planned while its dependencies are violations "
				f"({blocking}): {error}"
			) from error
		if change.action in (policies.CREATE, policies.UPDATE):
			reader.check_write(change)
		changes.append(change)
		effect = handler.planning_effect(change)
		if resource.id is not None:
			nodes[qualify(resource.source.app, resource.id)] = PlanningNode(
				len(changes), parents, effect, resource if change.action == policies.VIOLATION else None
			)
	register_targets({}, changes)
	return Plan(changes)


def register_targets(targets: dict[tuple[str, str], Resource], changes: list[Change]) -> None:
	"""Record resolved targets; fail if two resources resolve to the same target."""
	errors = []
	for change in changes:
		if change.target is None:
			continue
		previous = targets.get(change.target)
		if previous is not None and previous is not change.resource:
			errors.append(
				f"{change.resource.source}: target {change.target!r} is already declared at {previous.source}"
			)
		else:
			targets[change.target] = change.resource
	if errors:
		raise ProvisioningError("duplicate resolved targets:\n" + "\n".join(errors))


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

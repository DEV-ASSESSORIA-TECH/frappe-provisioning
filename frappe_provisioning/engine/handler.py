from decimal import Decimal
from typing import TYPE_CHECKING, Any, ClassVar

from frappe_provisioning.engine.comparison import diff

if TYPE_CHECKING:
	from frappe_provisioning.engine.planner import Change

SCALAR_TYPES = (str, int, float, Decimal, bool, type(None))


class Handler:
	"""Reads, creates and updates the resources of one resource type.

	Subclasses set `resource_type` and implement `validate`, `key`, `read`, `create` and `update`.
	Handlers are registered through the `provisioning_handlers` hook.
	"""

	resource_type: ClassVar[str] = ""

	# Resource types are applied in ascending `order`; resources of the same type keep manifest order.
	order: ClassVar[int] = 100

	# Spec attributes that identify the resource. They are never compared or updated.
	identity_fields: ClassVar[tuple[str, ...]] = ()

	# Identity fields that may be left out of a spec.
	optional_identity_fields: ClassVar[tuple[str, ...]] = ()

	# Whether writes of this type change metadata. The executor rereads later batches after such writes.
	changes_schema: ClassVar[bool] = False

	def validate(self, spec: dict[str, Any]) -> list[str]:
		"""Return the errors in `spec`. An empty list means the spec is valid.

		The base implementation checks that identity fields are non-empty strings.
		"""
		errors = []
		for name in self.identity_fields:
			value = spec.get(name)
			if value is None and name in self.optional_identity_fields:
				continue
			if not value:
				errors.append(f"missing required attribute '{name}'")
			elif not isinstance(value, str):
				errors.append(f"attribute '{name}' must be a string")
		return errors

	def key(self, spec: dict[str, Any]) -> str:
		"""Return the string that identifies the resource among all resources of this type."""
		raise NotImplementedError

	def for_plan(self, effects: list[Any], *, cache: dict | None = None) -> "Handler":
		"""Return a reader scoped to schema effects from explicit dependency ancestors.

		`cache` is shared by the readers of one plan and discarded with it.
		"""
		return self

	def planning_effect(self, change: "Change") -> Any:
		"""Describe a planned schema write, or None; never mutate the site or this handler."""
		return None

	def check_write(self, change: "Change") -> None:
		"""Raise if a planned create or update cannot be written; read the site only.

		Runs while planning, with the planning reader, and again before the batch is written.
		"""

	def read(self, spec: dict[str, Any]) -> dict[str, Any] | None:
		"""Return the current value of every compared attribute, or None if the resource does not exist."""
		raise NotImplementedError

	def resolved_identity(self, spec: dict[str, Any], current: dict[str, Any]) -> tuple[str, str] | None:
		"""Return an optional physical target identity for duplicate detection after reads."""
		return None

	def compare(self, spec: dict[str, Any], current: dict[str, Any]) -> dict[str, tuple[Any, Any]]:
		"""Return field -> (current, desired) differences; defaults to scalar compatibility."""
		return diff(spec, current, self.compared_fields(spec))

	def compare_missing(self, spec: dict[str, Any]) -> dict[str, tuple[Any, Any]]:
		"""Return optional creation details; defaults to no differences for missing resources."""
		return {}

	def create(self, spec: dict[str, Any]) -> None:
		raise NotImplementedError

	def update(self, spec: dict[str, Any], changes: dict[str, Any]) -> None:
		"""Write `changes` (attribute -> declared value) to the existing resource."""
		raise NotImplementedError

	def apply_changes(self, changes: list["Change"]) -> None:
		"""Write one contiguous batch of creates and updates of this type, in order.

		A handler may receive multiple batches when dependencies interleave resource types.
		Override to share work within each batch; call the base implementation for the writes.
		"""
		from frappe_provisioning.engine import policies

		for change in changes:
			if change.action == policies.CREATE:
				self.create(change.resource.spec)
			else:
				self.update(
					change.resource.spec,
					{name: declared for name, (_, declared) in change.differences.items()},
				)

	def export(self, selector, *, fields, tables=None):
		"""Return a selected spec; optional for existing external handlers."""
		from frappe_provisioning.engine.resource import ProvisioningError

		raise ProvisioningError(f"export is not supported for resource type '{self.resource_type}'")

	def check_recovery(self, spec):
		from frappe_provisioning.engine.resource import ProvisioningError

		raise ProvisioningError(f"recovery is not supported for resource type '{self.resource_type}'")

	def check_adoption(self, spec):
		from frappe_provisioning.engine.resource import ProvisioningError

		raise ProvisioningError(f"adoption is not supported for resource type '{self.resource_type}'")

	def ownership_identity(self, spec):
		"""Return a stable OwnershipIdentity; required only when persistent ownership is enabled."""
		from frappe_provisioning.engine.resource import ProvisioningError

		raise ProvisioningError(f"ownership is not supported for resource type '{self.resource_type}'")

	def compared_fields(self, spec: dict[str, Any]) -> list[str]:
		"""Return the spec attributes compared with the site."""
		return [name for name in spec if name not in self.identity_fields]


def non_scalar_errors(spec: dict[str, Any]) -> list[str]:
	"""Errors for spec attributes that are not a string, number, boolean or null."""
	return [
		f"attribute '{name}' must be a string, number, boolean or null"
		for name, value in spec.items()
		if not isinstance(value, SCALAR_TYPES)
	]

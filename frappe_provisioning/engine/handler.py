from typing import Any, ClassVar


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

	def validate(self, spec: dict[str, Any]) -> list[str]:
		"""Return the errors in `spec`. An empty list means the spec is valid."""
		return [f"missing required attribute '{name}'" for name in self.identity_fields if not spec.get(name)]

	def key(self, spec: dict[str, Any]) -> str:
		"""Return the string that identifies the resource among all resources of this type."""
		raise NotImplementedError

	def read(self, spec: dict[str, Any]) -> dict[str, Any] | None:
		"""Return the current value of every compared attribute, or None if the resource does not exist."""
		raise NotImplementedError

	def create(self, spec: dict[str, Any]) -> None:
		raise NotImplementedError

	def update(self, spec: dict[str, Any], changes: dict[str, Any]) -> None:
		"""Write `changes` (attribute -> declared value) to the existing resource."""
		raise NotImplementedError

	def compared_fields(self, spec: dict[str, Any]) -> list[str]:
		"""Return the spec attributes compared with the site."""
		return [name for name in spec if name not in self.identity_fields]

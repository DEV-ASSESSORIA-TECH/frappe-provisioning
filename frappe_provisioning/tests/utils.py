from typing import Any, ClassVar

from frappe_provisioning.engine.handler import Handler


class MemoryHandler(Handler):
	"""A handler that keeps its resources in a dict, for tests that do not touch the database."""

	resource_type: ClassVar[str] = "memory"
	identity_fields: ClassVar[tuple[str, ...]] = ("name",)

	def __init__(self, existing: dict[str, dict[str, Any]] | None = None):
		self.store = existing or {}
		self.calls: list[tuple[str, str]] = []

	def key(self, spec):
		return spec["name"]

	def read(self, spec):
		return self.store.get(spec["name"])

	def create(self, spec):
		self.calls.append(("create", spec["name"]))
		self.store[spec["name"]] = dict(spec)

	def update(self, spec, changes):
		self.calls.append(("update", spec["name"]))
		self.store[spec["name"]].update(changes)

from typing import Any, ClassVar

from frappe_provisioning.engine.handler import Handler


class MemoryHandler(Handler):
	"""A handler that keeps its resources in a dict, for tests that do not touch the database."""

	resource_type: ClassVar[str] = "memory"
	identity_fields: ClassVar[tuple[str, ...]] = ("name",)

	def __init__(self, existing: dict[str, dict[str, Any]] | None = None, on_save=None):
		self.store = existing or {}
		self.calls: list[tuple[str, str]] = []
		# Optional function applied to every stored record, like a controller that changes values on save.
		self.on_save = on_save or (lambda record: record)

	def key(self, spec):
		return spec["name"]

	def read(self, spec):
		return self.store.get(spec["name"])

	def create(self, spec):
		self.calls.append(("create", spec["name"]))
		self.store[spec["name"]] = self.on_save(dict(spec))

	def update(self, spec, changes):
		self.calls.append(("update", spec["name"]))
		self.store[spec["name"]] = self.on_save({**self.store[spec["name"]], **changes})

"""Provision resources through selected consumer hooks or explicit configuration."""

from collections.abc import Mapping, Sequence

from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.export import export_resources
from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.json_report import format_json_report
from frappe_provisioning.engine.locking import execution_lock
from frappe_provisioning.engine.manifest import ManifestSource, load_manifest_sources
from frappe_provisioning.engine.planner import ExecutionState, Plan, build_plan
from frappe_provisioning.engine.registry import build_handlers
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.schemas import get_schema

__all__ = [
	"ExecutionState",
	"ManifestSource",
	"Provisioner",
	"default_handlers",
	"execution_lock",
	"export_resources",
	"format_json_report",
	"get_schema",
]


def native_factory(admitted_doctypes):
	from frappe_provisioning.handlers.document import DocumentHandler

	def instantiate(handler_class):
		handler = handler_class()
		if isinstance(handler, DocumentHandler):
			handler.set_admitted_doctypes(admitted_doctypes)
		return handler

	return instantiate


def default_handlers(*, admitted_doctypes=()) -> dict[str, Handler]:
	"""Return fresh native handlers with explicit admission, empty by default."""
	from frappe_provisioning.defaults import HANDLER_PATHS
	from frappe_provisioning.handlers.document import validate_admission

	validate_admission(admitted_doctypes)
	return build_handlers([("frappe_provisioning", HANDLER_PATHS)], factory=native_factory(admitted_doctypes))


class Provisioner:
	def __init__(self, *, manifests: Sequence[ManifestSource], handlers: Mapping[str, Handler]):
		self.last_plan: Plan | None = None
		self.manifests = tuple(manifests)
		if any(not isinstance(source, ManifestSource) for source in self.manifests):
			raise ProvisioningError("manifests must contain ManifestSource instances")
		self.handlers = dict(handlers)
		for resource_type, handler in self.handlers.items():
			if not isinstance(handler, Handler) or handler.resource_type != resource_type:
				raise ProvisioningError(f"invalid handler for resource type '{resource_type}'")

	@classmethod
	def from_apps(cls, *apps: str):
		"""Read only selected installed consumers, in installation order."""
		import frappe

		from frappe_provisioning.defaults import HANDLER_PATHS
		from frappe_provisioning.engine.discovery import (
			handler_declarations,
			installed_apps,
			manifest_sources,
		)
		from frappe_provisioning.handlers.document import validate_admission

		selected = installed_apps(apps)
		admitted = []
		for app in selected:
			declared = frappe.get_hooks("provisioning_document_doctypes", app_name=app) or []
			validate_admission(declared)
			admitted.extend(declared)
		declarations = [("frappe_provisioning", HANDLER_PATHS), *handler_declarations(selected)]
		return cls(
			manifests=manifest_sources(selected),
			handlers=build_handlers(declarations, factory=native_factory(tuple(dict.fromkeys(admitted)))),
		)

	def plan(self) -> Plan:
		"""Reload and compare manifests. Does not write or manage site context."""
		return build_plan(load_manifest_sources(self.manifests, self.handlers), self.handlers)

	def apply(self) -> Plan:
		"""Build and execute a fresh plan. The caller owns the transaction."""
		self.last_plan = None
		result = self.plan()
		self.last_plan = result
		execute(result, self.handlers)
		return result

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
from frappe_provisioning.state import StateStore
from frappe_provisioning.state.frappe_store import FrappeStateStore, configured_store
from frappe_provisioning.state.history import HistoryStore

_UNSET = object()

__all__ = [
	"ExecutionState",
	"FrappeStateStore",
	"HistoryStore",
	"ManifestSource",
	"Provisioner",
	"StateStore",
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
	def __init__(self, *, manifests: Sequence[ManifestSource], handlers: Mapping[str, Handler], store=None):
		if store is not None and not isinstance(store, StateStore):
			raise ProvisioningError("store must implement StateStore")
		self.store = store
		self._ownership_run = None
		self._journal = None
		self.last_run_id: str | None = None
		self.last_plan: Plan | None = None
		self.manifests = tuple(manifests)
		if any(not isinstance(source, ManifestSource) for source in self.manifests):
			raise ProvisioningError("manifests must contain ManifestSource instances")
		self.handlers = dict(handlers)
		for resource_type, handler in self.handlers.items():
			if not isinstance(handler, Handler) or handler.resource_type != resource_type:
				raise ProvisioningError(f"invalid handler for resource type '{resource_type}'")

	@classmethod
	def from_apps(cls, *apps: str, store=_UNSET):
		"""Read only selected installed consumers, in installation order."""
		import frappe

		from frappe_provisioning.defaults import HANDLER_PATHS
		from frappe_provisioning.engine.discovery import (
			handler_declarations,
			installed_apps,
			manifest_sources,
		)
		from frappe_provisioning.handlers.document import validate_admission

		if store is _UNSET:
			store = configured_store()
		selected = installed_apps(apps)
		admitted = []
		for app in selected:
			declared = frappe.get_hooks("provisioning_document_doctypes", app_name=app) or []
			validate_admission(declared)
			admitted.extend(declared)
		declarations = [("frappe_provisioning", HANDLER_PATHS), *handler_declarations(selected)]
		return cls(
			store=store,
			manifests=manifest_sources(selected),
			handlers=build_handlers(declarations, factory=native_factory(tuple(dict.fromkeys(admitted)))),
		)

	def plan(self) -> Plan:
		"""Reload and compare manifests. Does not write or manage site context."""
		result = build_plan(load_manifest_sources(self.manifests, self.handlers), self.handlers)
		if self.store is not None:
			from frappe_provisioning.state.ownership import inspect

			run = self._ownership_run
			inspect(
				result,
				self.handlers,
				self.store,
				run.run_id if run and not run.closed and run.succeeded else "",
			)
		return result

	def apply(self) -> Plan:
		"""Apply a fresh plan; resource transactions remain caller-owned."""
		self.last_plan = None
		self.last_run_id = None
		self._journal = None
		if self.store is None:
			result = self.plan()
			self.last_plan = result
			execute(result, self.handlers)
			return result
		from frappe_provisioning.state.journal import begin_journal, note_failure
		from frappe_provisioning.state.ownership import OwnershipExecution, require_lock

		require_lock()
		journal = begin_journal(
			self.store, "apply", [source.app for source in self.manifests if source.paths]
		)
		self.last_run_id = journal.run_id if journal else None
		self._journal = journal
		observer = None
		try:
			result = self.plan()
			self.last_plan = result
			if result.violations:
				execute(result, self.handlers)
			observer = self._ownership_run = OwnershipExecution(
				result, self.handlers, self.store, journal=journal
			)
			observer.reserve(result.changes)
			execute(result, self.handlers, observer=observer)
			if journal:
				journal.execution(result)
			observer.succeeded = True
			observer.register_outcome()
			return result
		except BaseException as error:
			if observer is not None:
				observer.failed(error)
			note_failure(journal, self.last_plan, error)
			if journal is not None and observer is None:
				try:
					journal.register_outcome()
				except BaseException as callback_error:
					error.add_note("History callback registration failed: " + type(callback_error).__name__)
					journal.close()
			elif journal is not None and not observer.outcome_registered:
				journal.close()
			raise

	@property
	def history_enabled(self):
		return isinstance(self.store, HistoryStore)

	@property
	def history(self):
		if not self.history_enabled:
			raise ProvisioningError("configured state store does not support execution history")
		return self.store

	@property
	def settlement_error(self):
		"""Return a state settlement failure observed after the caller's commit, if any."""
		run = self._ownership_run
		if run is not None and run.settlement_error is not None:
			return run.settlement_error
		return self._journal.settlement_error if self._journal is not None else None

	def adoption_candidates(self):
		"""Return app:ID references whose existing managed records only await a first adoption."""
		from frappe_provisioning.state.adoption import adoption_candidates

		return adoption_candidates(self)

	def adopt(self, *references, dry_run=True):
		"""Preview or explicitly adopt app:ID resources; never change their values."""
		from frappe_provisioning.state.adoption import adopt

		return adopt(self, references, dry_run=dry_run)

	def recover(self, *references, dry_run=True):
		"""Release only unresolved own reservations for missing resources, after explicit review."""
		from frappe_provisioning.state.adoption import adopt

		return adopt(self, references, dry_run=dry_run, recovery=True)

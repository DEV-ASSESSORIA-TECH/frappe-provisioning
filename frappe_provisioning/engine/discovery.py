"""Adapt installed Frappe apps and hooks to explicit engine inputs."""

from pathlib import Path

from frappe_provisioning.engine.manifest import ManifestSource
from frappe_provisioning.engine.resource import ProvisioningError


def installed_apps(requested=()):
	import frappe

	installed = frappe.get_installed_apps()
	if any(not isinstance(app, str) or not app for app in requested):
		raise ProvisioningError("selected apps must be non-empty strings")
	unknown = set(requested) - set(installed)
	if unknown:
		raise ProvisioningError("selected apps are not installed: " + ", ".join(sorted(unknown)))
	return [app for app in installed if not requested or app in requested]


def manifest_sources(apps=None):
	import frappe

	return [
		ManifestSource(
			app,
			Path(frappe.get_app_path(app)),
			frappe.get_hooks("provisioning_manifests", app_name=app) or (),
		)
		for app in (installed_apps() if apps is None else apps)
	]


def handler_declarations(apps=None):
	import frappe

	return [
		(app, frappe.get_hooks("provisioning_handlers", app_name=app) or {})
		for app in (installed_apps() if apps is None else apps)
	]


def bench_apps():
	import frappe

	try:
		return frappe.get_all_apps(with_internal_apps=True)
	except Exception:
		# Embedded sites may have no readable apps.txt; installed apps remain reserved.
		return []


def configured_sources(installed=None, *, requested=()):
	"""Check all source names, then load only the requested external consumers."""
	import frappe

	from frappe_provisioning.engine.external import (
		RESERVED_NAMES,
		descriptor_name,
		read_source_descriptor,
		source_from_descriptor,
	)

	declared = frappe.conf.get("provisioning_sources")
	if declared is None:
		return []
	if not isinstance(declared, list):
		raise ProvisioningError("provisioning_sources must be a list of objects with an absolute path")
	installed = frappe.get_installed_apps() if installed is None else installed
	reserved = {*installed, *bench_apps(), *RESERVED_NAMES}
	descriptors = []
	names = set()
	for index, entry in enumerate(declared):
		if not isinstance(entry, dict) or set(entry) != {"path"}:
			raise ProvisioningError(f"provisioning_sources[{index}] must be an object with only 'path'")
		root, content = read_source_descriptor(entry["path"])
		errors = []
		name = descriptor_name(content, reserved, errors)
		if errors:
			raise ProvisioningError(f"invalid external source {root}: " + "; ".join(errors))
		if name in names:
			raise ProvisioningError(f"provisioning_sources declares source '{name}' twice")
		names.add(name)
		descriptors.append((name, root, content))
	return [
		source_from_descriptor(root, content, installed_apps=installed, reserved_names=reserved)
		for name, root, content in descriptors
		if not requested or name in requested
	]


def select_consumers(requested=()):
	"""Return the selected installed apps and configured sources, both in their declared order."""
	import frappe

	if any(not isinstance(name, str) or not name for name in requested):
		raise ProvisioningError("selected apps must be non-empty strings")
	installed = frappe.get_installed_apps()
	sources = configured_sources(installed, requested=requested)
	unknown = set(requested) - set(installed) - {source.name for source in sources}
	if unknown:
		raise ProvisioningError(
			"selected apps are not installed or configured as sources: " + ", ".join(sorted(unknown))
		)
	return (
		[app for app in installed if not requested or app in requested],
		[source for source in sources if not requested or source.name in requested],
	)

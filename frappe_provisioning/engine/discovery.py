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

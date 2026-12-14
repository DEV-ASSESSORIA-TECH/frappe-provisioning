from pathlib import Path
from typing import Any

from frappe_provisioning.engine.dependencies import declaration_errors
from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.json_values import loads
from frappe_provisioning.engine.policies import POLICIES
from frappe_provisioning.engine.resource import ProvisioningError, Resource, Source

RESOURCE_ATTRIBUTES = {"type", "policy", "spec", "id", "depends_on"}
MANIFEST_ATTRIBUTES = {"policy", "resources"}


def get_manifest_files() -> list[tuple[str, Path]]:
	"""Return (app, file) for every manifest declared through the `provisioning_manifests` hook.

	Each hook entry is a path relative to the app's package directory: a JSON file, or a directory
	whose `*.json` files are read in name order. Apps are read in installation order.
	"""
	import frappe

	files = []
	for app in frappe.get_installed_apps():
		app_path = Path(frappe.get_app_path(app)).resolve()
		for entry in frappe.get_hooks("provisioning_manifests", app_name=app) or []:
			if not isinstance(entry, str):
				raise ProvisioningError(f"manifest path {entry!r} declared by '{app}' must be a string")
			path = (app_path / entry).resolve()
			if not path.is_relative_to(app_path):
				raise ProvisioningError(f"manifest path '{entry}' declared by '{app}' is outside the app")
			if path.is_dir():
				for file in sorted(path.glob("*.json")):
					checked_file(file, app_path, app)
					files.append((app, file))
			elif path.is_file():
				files.append((app, path))
			else:
				raise ProvisioningError(f"manifest path '{entry}' declared by '{app}' does not exist")
	return files


def load_resources(handlers: dict[str, Handler]) -> list[Resource]:
	"""Read, validate and identify every declared resource. Raise with all errors found."""
	import frappe

	resources = []
	errors = []

	for app, file in get_manifest_files():
		app_path = Path(frappe.get_app_path(app)).resolve()
		resolved = checked_file(file, app_path, app)
		relative_path = file.relative_to(app_path).as_posix()
		try:
			content = loads(resolved.read_text(encoding="utf-8"))
		except ValueError as e:
			errors.append(f"{app}:{relative_path}: invalid JSON: {e}")
			continue
		parsed, file_errors = parse_manifest(content, app, relative_path, handlers)
		resources.extend(parsed)
		errors.extend(file_errors)

	errors.extend(find_duplicates(resources))

	if errors:
		raise ProvisioningError("invalid manifests:\n" + "\n".join(f"- {error}" for error in errors))

	return resources


def parse_manifest(
	content: Any, app: str, path: str, handlers: dict[str, Handler]
) -> tuple[list[Resource], list[str]]:
	"""Turn the content of one manifest into resources. Return the resources and the errors found."""
	location = f"{app}:{path}"

	if not isinstance(content, dict):
		return [], [f"{location}: a manifest must be a JSON object"]

	errors = [
		f"{location}: unknown attribute '{name}'" for name in content if name not in MANIFEST_ATTRIBUTES
	]
	default_policy = content.get("policy")
	if default_policy is not None and (not isinstance(default_policy, str) or default_policy not in POLICIES):
		errors.append(f"{location}: unknown policy '{default_policy}'")

	entries = content.get("resources")
	if not isinstance(entries, list):
		return [], [*errors, f"{location}: 'resources' must be a list"]

	resources = []
	for index, entry in enumerate(entries):
		source = Source(app, path, index)
		resource, entry_errors = parse_resource(entry, source, default_policy, handlers)
		errors.extend(f"{source}: {error}" for error in entry_errors)
		if resource:
			resources.append(resource)

	return resources, errors


def parse_resource(
	entry: Any, source: Source, default_policy: str | None, handlers: dict[str, Handler]
) -> tuple[Resource | None, list[str]]:
	if not isinstance(entry, dict):
		return None, ["a resource must be a JSON object"]

	errors = [f"unknown attribute '{name}'" for name in entry if name not in RESOURCE_ATTRIBUTES]

	errors.extend(declaration_errors(entry))

	resource_type = entry.get("type")
	handler = handlers.get(resource_type) if isinstance(resource_type, str) else None
	if not handler:
		errors.append(f"unknown resource type '{resource_type}'")

	policy = entry.get("policy", default_policy)
	if policy is None:
		errors.append("missing policy")
	elif not isinstance(policy, str) or policy not in POLICIES:
		errors.append(f"unknown policy '{policy}'")

	spec = entry.get("spec")
	if not isinstance(spec, dict):
		errors.append("'spec' must be a JSON object")
	elif handler:
		errors.extend(handler.validate(spec))

	if errors:
		return None, errors

	return Resource(
		resource_type,
		policy,
		spec,
		source,
		handler.key(spec),
		entry.get("id"),
		tuple(entry.get("depends_on", [])),
	), []


def find_duplicates(resources: list[Resource]) -> list[str]:
	seen: dict[tuple[str, str], Resource] = {}
	errors = []
	for resource in resources:
		identity = (resource.type, resource.key)
		if identity in seen:
			errors.append(f"{resource.source}: {resource} is already declared at {seen[identity].source}")
		else:
			seen[identity] = resource
	return errors


def checked_file(path: Path, app_path: Path, app: str) -> Path:
	resolved = path.resolve()
	if not resolved.is_relative_to(app_path):
		raise ProvisioningError(f"manifest file '{path.name}' declared by '{app}' is outside the app")
	if not resolved.is_file():
		raise ProvisioningError(f"manifest file '{path.name}' declared by '{app}' is not a file")
	return resolved

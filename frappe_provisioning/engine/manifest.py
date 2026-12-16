import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from frappe_provisioning.engine.dependencies import declaration_errors
from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.json_values import loads
from frappe_provisioning.engine.policies import POLICIES
from frappe_provisioning.engine.resource import ProvisioningError, Resource, Source

RESOURCE_ATTRIBUTES = {"type", "policy", "spec", "id", "depends_on"}
MANIFEST_ATTRIBUTES = {"$schema", "policy", "resources"}


@dataclass(frozen=True)
class ManifestSource:
	"""A consumer namespace, permitted package root and relative manifest paths.

	With `recursive`, directories include `*.json` files in visible subdirectories too.
	"""

	app: str
	root: Path
	paths: tuple[str, ...]
	recursive: bool = False

	def __post_init__(self):
		if not isinstance(self.app, str) or not self.app.strip():
			raise ProvisioningError("manifest source app must be a non-empty string")
		if not isinstance(self.paths, (list, tuple)):
			raise ProvisioningError("manifest source paths must be a list or tuple")
		if not isinstance(self.recursive, bool):
			raise ProvisioningError("manifest source recursive must be a boolean")
		object.__setattr__(self, "root", Path(self.root).resolve())
		object.__setattr__(self, "paths", tuple(self.paths))


def source_files(source: ManifestSource) -> list[Path]:
	files = []
	for entry in source.paths:
		if not isinstance(entry, str):
			raise ProvisioningError(f"manifest path {entry!r} declared by '{source.app}' must be a string")
		path = (source.root / entry).resolve()
		if not path.is_relative_to(source.root):
			raise ProvisioningError(f"manifest path '{entry}' declared by '{source.app}' is outside the app")
		if path.is_dir():
			for file in tree_files(path) if source.recursive else sorted(path.glob("*.json")):
				checked_file(file, source.root, source.app)
				files.append(file)
		elif path.is_file():
			files.append(path)
		else:
			raise ProvisioningError(f"manifest path '{entry}' declared by '{source.app}' does not exist")
	return files


def tree_files(directory: Path) -> list[Path]:
	"""Return visible `*.json` files below `directory`, ordered by relative path.

	Hidden entries (names starting with a dot) are skipped and directory links are not followed.
	"""
	found = []
	for current, directories, names in os.walk(directory):
		directories[:] = [name for name in directories if not name.startswith(".")]
		base = Path(current)
		found.extend(base / name for name in names if name.endswith(".json") and not name.startswith("."))
	return sorted(found, key=lambda file: file.relative_to(directory).parts)


def get_manifest_files() -> list[tuple[str, Path]]:
	"""Discover manifests through the hooks of all installed apps."""
	from frappe_provisioning.engine.discovery import manifest_sources

	return [(source.app, file) for source in manifest_sources() for file in source_files(source)]


def load_resources(handlers: dict[str, Handler]) -> list[Resource]:
	"""Load all installed-app manifests; retained for existing integrations."""
	import frappe

	files = [(app, Path(frappe.get_app_path(app)).resolve(), file) for app, file in get_manifest_files()]
	return load_files(files, handlers)


def load_manifest_sources(sources, handlers: dict[str, Handler]) -> list[Resource]:
	files = [(source.app, source.root, file) for source in sources for file in source_files(source)]
	return load_files(files, handlers)


def load_files(files, handlers: dict[str, Handler]) -> list[Resource]:
	resources = []
	errors = []
	for app, root, file in files:
		resolved = checked_file(file, root, app)
		relative_path = file.relative_to(root).as_posix()
		try:
			content = loads(resolved.read_text(encoding="utf-8"))
		except ValueError as error:
			errors.append(f"{app}:{relative_path}: invalid JSON: {error}")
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
	if "$schema" in content and (not isinstance(content["$schema"], str) or not content["$schema"].strip()):
		errors.append(f"{location}: $schema must be a non-empty string")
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

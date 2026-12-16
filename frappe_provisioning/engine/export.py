"""Explicit, read-only resource export without installed-app discovery."""

from copy import deepcopy

from frappe_provisioning.engine.dependencies import declaration_errors, order_resources
from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.json_values import dumps
from frappe_provisioning.engine.manifest import find_duplicates, parse_manifest
from frappe_provisioning.engine.resource import ProvisioningError, Resource, Source

CREDENTIAL_NAMES = frozenset(
	{
		"password",
		"passwd",
		"pwd",
		"api_key",
		"api_secret",
		"access_token",
		"refresh_token",
		"secret",
		"token",
		"encryption_key",
		"authorization",
	}
)


def sensitive_name(name):
	return isinstance(name, str) and any(
		name.lower() == part or name.lower().endswith("_" + part) for part in CREDENTIAL_NAMES
	)


def check_values(value):
	if isinstance(value, dict):
		for name, item in value.items():
			if sensitive_name(name):
				raise ProvisioningError("credential fields cannot be exported")
			check_values(item)
	elif isinstance(value, list):
		for item in value:
			check_values(item)


def field_names(value, label):
	if not isinstance(value, list) or any(not isinstance(name, str) or not name for name in value):
		raise ProvisioningError(f"{label} must be a list of field names")
	if len(value) != len(set(value)):
		raise ProvisioningError(f"{label} contains duplicate fields")
	if any(sensitive_name(name) for name in value):
		raise ProvisioningError("credential fields cannot be exported")
	return value


class ExportedSpec(dict):
	def __init__(self, values, target):
		super().__init__(values)
		self.target = target


def validate_selection(selection, handlers):
	if (
		not isinstance(selection, dict)
		or "resources" not in selection
		or set(selection) - {"resources", "$schema"}
	):
		raise ProvisioningError("selection must contain resources and optional $schema")
	if "$schema" in selection and (
		not isinstance(selection["$schema"], str) or not selection["$schema"].strip()
	):
		raise ProvisioningError("$schema must be a non-empty string")
	if not isinstance(selection["resources"], list):
		raise ProvisioningError("selection resources must be a list")
	resources = []
	for index, entry in enumerate(selection["resources"]):
		if not isinstance(entry, dict) or set(entry) - {
			"type",
			"selector",
			"fields",
			"tables",
			"id",
			"depends_on",
		}:
			raise ProvisioningError(f"invalid export selection at index {index}")
		kind = entry.get("type")
		if not isinstance(kind, str) or kind not in handlers:
			raise ProvisioningError("unknown export resource type")
		if not isinstance(entry.get("selector"), dict):
			raise ProvisioningError("selector must be an object")
		field_names(entry.get("fields"), "fields")
		errors = declaration_errors(entry)
		if errors or any(":" in ref for ref in entry.get("depends_on", [])):
			raise ProvisioningError("export dependencies must use valid local IDs")
		tables = entry.get("tables", {})
		if not isinstance(tables, dict):
			raise ProvisioningError("tables must be an object")
		field_names(list(tables), "tables")
		for table in tables.values():
			if not isinstance(table, dict) or set(table) != {"strategy", "key", "fields"}:
				raise ProvisioningError("table selection requires strategy, key and fields")
			if table["strategy"] not in ("replace", "merge", "append"):
				raise ProvisioningError("invalid table strategy")
			if not field_names(table["key"], "table key"):
				raise ProvisioningError("table key must not be empty")
			field_names(table["fields"], "table fields")
		resources.append(
			Resource(
				kind,
				"managed",
				{},
				Source("export", "selection.json", index),
				id=entry.get("id"),
				depends_on=tuple(entry.get("depends_on", [])),
			)
		)
	order_resources(resources, handlers)
	return resources


def export_resources(selection, *, policy, handlers=None):
	"""Return a complete manifest; never write site data, files or transactions."""
	if not isinstance(policy, str) or policy not in ("managed", "default", "validate"):
		raise ProvisioningError("export requires an explicit managed, default or validate policy")
	selection = deepcopy(selection)
	if handlers is None:
		from frappe_provisioning.api import default_handlers

		handlers = default_handlers()
	handlers = dict(handlers)
	if any(not isinstance(h, Handler) or h.resource_type != kind for kind, h in handlers.items()):
		raise ProvisioningError("invalid export handler registration")
	resources = validate_selection(selection, handlers)
	entries, targets = [], set()
	for entry, resource in zip(selection["resources"], resources, strict=True):
		handler = handlers[resource.type]
		spec = handler.export(entry["selector"], fields=entry["fields"], tables=entry.get("tables", {}))
		if not isinstance(spec, dict):
			raise ProvisioningError("export handler must return a spec object")
		check_values(spec)
		dumps(spec)
		target = getattr(spec, "target", None)
		if target is not None:
			if target in targets:
				raise ProvisioningError("duplicate physical export target")
			targets.add(target)
		resource.spec = dict(spec)
		resource.policy = policy
		resource.key = handler.key(spec)
		result = {"type": resource.type, "spec": dict(spec)}
		for name in ("id", "depends_on"):
			if name in entry:
				result[name] = deepcopy(entry[name])
		entries.append(result)
	if errors := find_duplicates(resources):
		raise ProvisioningError("duplicate exported resources: " + "; ".join(errors))
	manifest = {"policy": policy, "resources": entries}
	_, errors = parse_manifest(manifest, "export", "manifest.json", handlers)
	if errors:
		raise ProvisioningError("invalid exported manifest: " + "; ".join(errors))
	return canonical(manifest)


def canonical(value):
	if isinstance(value, dict):
		return {name: canonical(value[name]) for name in sorted(value)}
	if isinstance(value, list):
		return [canonical(item) for item in value]
	return value

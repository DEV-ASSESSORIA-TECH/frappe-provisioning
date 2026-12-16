"""Permission-aware native export; no hooks, writes or transaction control."""

from copy import copy, deepcopy

import frappe
from frappe.model import get_permitted_fields

from frappe_provisioning.engine.export import ExportedSpec, sensitive_name
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.child_tables import index_rows
from frappe_provisioning.handlers.document import check_field, stored_numbers
from frappe_provisioning.handlers.document_fields import field_errors, normalize
from frappe_provisioning.handlers.schema import permitted_fields, table_readable
from frappe_provisioning.handlers.schema_reads import check_read, read_record


def checked_names(names):
	if errors := field_errors(dict.fromkeys(names), "export fields"):
		raise ProvisioningError("; ".join(errors))
	if any(sensitive_name(name) for name in names):
		raise ProvisioningError("credential fields cannot be exported")


def schema_export(handler, selector, *, fields, tables):
	if tables:
		raise ProvisioningError("schema records do not support table selection")
	custom = handler.resource_type == "custom_field"
	required = {"dt", "fieldname"} if custom else {"doc_type", "property"}
	allowed = required if custom else required | {"field_name"}
	if not required <= selector.keys() or selector.keys() - allowed:
		raise ProvisioningError("invalid schema selector")
	if any(not isinstance(selector[name], str) or not selector[name].strip() for name in required):
		raise ProvisioningError("schema selector identities must be non-empty strings")
	if not custom and selector.get("field_name") is not None and not isinstance(selector["field_name"], str):
		raise ProvisioningError("field_name must be a string or null")
	mandatory = {"fieldtype"} if custom else {"value", "property_type"}
	if not mandatory <= set(fields):
		raise ProvisioningError("export requires fields: " + ", ".join(sorted(mandatory)))
	checked_names(fields)
	if "is_system_generated" in fields or sensitive_name(
		selector.get("fieldname") or selector.get("field_name")
	):
		raise ProvisioningError("protected schema fields cannot be exported")
	doctype = "Custom Field" if custom else "Property Setter"
	check_read(doctype)
	meta = frappe.get_meta(doctype)
	if any(not meta.get_field(name) for name in fields):
		raise ProvisioningError("unknown schema export field")
	if custom:
		name = frappe.db.get_value(doctype, selector)
		extra = []
	else:
		reader = copy(handler)
		reader.planning_effects = ()
		reader.check_target({**selector, "value": None})
		target = frappe.get_meta(selector["doc_type"]).get_field(selector.get("field_name"))
		if target and target.fieldtype == "Password":
			raise ProvisioningError("Password fields cannot be exported")
		name = reader.existing_name(selector)
		extra = ["row_name"]
	if not name:
		raise ProvisioningError("selected schema resource does not exist")
	values = read_record(doctype, name, list(dict.fromkeys([*fields, *extra])))
	if (custom and values["fieldtype"] == "Password") or (not custom and values.get("row_name")):
		raise ProvisioningError("Password fields and row Property Setters cannot be exported")
	spec = {**deepcopy(selector), **{name: values[name] for name in fields}}
	if errors := handler.validate(spec):
		raise ProvisioningError("; ".join(errors))
	return ExportedSpec(spec, (doctype, name))


def document_export(handler, selector, *, fields, tables):
	allowed = {"doctype"} if handler.single else {"doctype", "identity"}
	if set(selector) != allowed:
		raise ProvisioningError("invalid document selector")
	spec = {**deepcopy(selector), "fields": {}}
	if errors := handler.validate(spec):
		raise ProvisioningError("; ".join(errors))
	doctype = selector["doctype"]
	identifiers = selector.get("identity", {}).get("fields", {})
	checked_names([*fields, *identifiers, *tables])
	meta = frappe.get_meta(doctype)
	if bool(meta.issingle) != handler.single or meta.istable or meta.is_virtual:
		raise ProvisioningError("export requires the selected stored parent or Single DocType")
	frappe.has_permission(doctype, "read", throw=True)
	permitted = permitted_fields(meta, get_permitted_fields(doctype, permission_type="read"))
	for name in [*fields, *identifiers]:
		check_field(meta, name, permitted, identifiers=name in identifiers)
	child_metadata = {}
	for name, selection in tables.items():
		df = check_field(
			meta, name, [name] if table_readable(meta, name) else [], types={"Table", "Table MultiSelect"}
		)
		child = frappe.get_meta(df.options)
		if not child.istable or child.issingle or child.is_virtual:
			raise ProvisioningError("export requires a stored child DocType")
		names = list(dict.fromkeys([*selection["key"], *selection["fields"]]))
		checked_names(names)
		readable = permitted_fields(
			child,
			get_permitted_fields(child.name, parenttype=doctype, permission_type="read"),
			parenttype=doctype,
		)
		for field in names:
			check_field(child, field, readable, identifiers=field in selection["key"])
		child_metadata[name] = (child, names)
	reader = copy(handler)
	reader.planning_effects = ()
	doc = reader.existing(selector)
	if doc is None:
		raise ProvisioningError("selected document does not exist")
	exact = stored_numbers(meta, fields, {"name": doc.name})
	exact = exact[0] if exact else {}
	spec["fields"] = {
		name: normalize(meta.get_field(name).fieldtype, exact.get(name, doc.get(name)), stored=True)
		for name in fields
	}
	if tables:
		spec["tables"] = {}
	for name, selection in tables.items():
		child, names = child_metadata[name]
		exact = {
			row["name"]: row
			for row in stored_numbers(
				child, names, {"parent": doc.name, "parenttype": doctype, "parentfield": name}
			)
		}
		rows = [
			{
				field: normalize(
					child.get_field(field).fieldtype,
					exact.get(row.name, {}).get(field, row.get(field)),
					stored=True,
				)
				for field in names
			}
			for row in (doc.get(name) or [])
		]
		index_rows(
			rows, selection["key"], {field: child.get_field(field).fieldtype for field in names}, stored=True
		)
		spec["tables"][name] = {
			"strategy": selection["strategy"],
			"key": list(selection["key"]),
			"rows": rows,
		}
	return ExportedSpec(spec, (doctype, doc.name))

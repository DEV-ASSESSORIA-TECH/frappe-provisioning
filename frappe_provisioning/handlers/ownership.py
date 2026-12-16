"""Native ownership identities; values and selectors are never persisted in clear text."""

import frappe

from frappe_provisioning.handlers.schema_reads import check_read
from frappe_provisioning.state import OwnershipIdentity, digest


def native_identity(handler, spec):
	kind = handler.resource_type
	if kind == "custom_field":
		doctype = "Custom Field"
		check_read(doctype)
		name = frappe.db.get_value(doctype, {"dt": spec["dt"], "fieldname": spec["fieldname"]})
		selector = {"dt": spec["dt"], "fieldname": spec["fieldname"]}
	elif kind == "property_setter":
		doctype = "Property Setter"
		check_read(doctype)
		name = handler.existing_name(spec)
		selector = {
			"doc_type": spec["doc_type"],
			"field_name": spec.get("field_name") or "",
			"property": spec["property"],
		}
	else:
		doctype = spec["doctype"]
		frappe.has_permission(doctype, "read", throw=True)
		doc = handler.existing(spec)
		name = doc.name if doc else None
		selector = {"doctype": doctype}
		if not handler.single:
			selector["identity"] = spec["identity"]
	logical = digest("logical", kind, selector)
	if not name:
		predicted = (
			handler.key(spec)
			if kind in {"custom_field", "property_setter"}
			else spec.get("identity", {}).get("name")
		)
		return OwnershipIdentity(
			logical, candidate=digest("physical", doctype, predicted) if predicted else None
		)
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	token = "single" if kind == "singleton" else str(doc.creation)
	return OwnershipIdentity(logical, digest("physical", doctype, name), token)


def check_schema_adoption(handler, spec, doctype):
	native_identity(handler, spec)
	name = (
		frappe.db.get_value(doctype, {"dt": spec["dt"], "fieldname": spec["fieldname"]})
		if doctype == "Custom Field"
		else handler.existing_name(spec)
	)
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("write")
	from frappe.model import get_permitted_fields

	permitted = get_permitted_fields(doctype, permission_type="write")
	for field in handler.compared_fields(spec):
		if field not in permitted:
			frappe.throw("Not permitted to adopt selected schema fields", frappe.PermissionError)

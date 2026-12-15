"""Native read checks for schema records before values enter a plan."""

import frappe
from frappe.model import get_permitted_fields


def check_read(doctype):
	frappe.has_permission(doctype, "read", throw=True)


def read_record(doctype, name, fields):
	check_read(doctype)
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	permitted = get_permitted_fields(doctype, permission_type="read")
	for field in fields:
		if field not in permitted:
			raise frappe.PermissionError(f"no read permission for field '{doctype}.{field}'")
	return {field: doc.get(field) for field in fields}

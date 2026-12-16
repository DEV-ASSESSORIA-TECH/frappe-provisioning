from typing import Any, ClassVar

import frappe

from frappe_provisioning.engine.handler import Handler, non_scalar_errors
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.schema_reads import check_read, read_record

# Attributes set by Frappe or by this handler. A spec cannot declare them.
RESERVED_ATTRIBUTES = {"doctype", "name", "is_system_generated"}


class CustomFieldHandler(Handler):
	"""Custom Field. The spec uses Custom Field attributes; `dt` and `fieldname` identify the field."""

	resource_type: ClassVar[str] = "custom_field"
	order: ClassVar[int] = 10
	changes_schema: ClassVar[bool] = True
	identity_fields: ClassVar[tuple[str, ...]] = ("dt", "fieldname")

	def validate(self, spec: dict[str, Any]) -> list[str]:
		errors = super().validate(spec) + non_scalar_errors(spec)
		if errors:
			return errors

		if not frappe.db.exists("DocType", spec["dt"]):
			errors.append(f"DocType '{spec['dt']}' does not exist")
		if spec["fieldname"] != spec["fieldname"].lower():
			errors.append(f"fieldname '{spec['fieldname']}' must be lowercase")

		known = {df.fieldname for df in frappe.get_meta("Custom Field").fields}
		errors.extend(
			f"unknown attribute '{name}'"
			for name in spec
			if name in RESERVED_ATTRIBUTES or name not in known | set(self.identity_fields)
		)
		return errors

	def key(self, spec: dict[str, Any]) -> str:
		return f"{spec['dt']}-{spec['fieldname']}"

	def read(self, spec: dict[str, Any]) -> dict[str, Any] | None:
		check_read("Custom Field")
		name = frappe.db.get_value("Custom Field", {"dt": spec["dt"], "fieldname": spec["fieldname"]})
		if not name:
			df = frappe.get_meta(spec["dt"]).get_field(spec["fieldname"])
			if df and not df.get("is_custom_field"):
				raise ProvisioningError(
					f"'{spec['fieldname']}' is a standard field of '{spec['dt']}' and cannot be a custom field"
				)
			return None

		return read_record("Custom Field", name, self.compared_fields(spec))

	def planning_effect(self, change):
		from frappe_provisioning.engine.policies import CREATE, UPDATE
		from frappe_provisioning.handlers.schema import FieldEffect

		if change.action not in (CREATE, UPDATE):
			return None
		spec = change.resource.spec
		attributes = (
			{key: value for key, value in spec.items() if key not in self.identity_fields}
			if change.action == CREATE
			else {key: desired for key, (_, desired) in change.differences.items()}
		)
		if change.action == CREATE:
			attributes.setdefault("fieldtype", frappe.get_meta("Custom Field").get_field("fieldtype").default)
		return FieldEffect(spec["dt"], spec["fieldname"], attributes)

	def check_recovery(self, spec):
		check_read("Custom Field")
		frappe.has_permission("Custom Field", "create", throw=True)

	def check_adoption(self, spec):
		from frappe_provisioning.handlers.ownership import check_schema_adoption

		check_schema_adoption(self, spec, "Custom Field")

	def ownership_identity(self, spec):
		from frappe_provisioning.handlers.ownership import native_identity

		return native_identity(self, spec)

	def export(self, selector, *, fields, tables=None):
		from frappe_provisioning.handlers.exporting import schema_export

		return schema_export(self, selector, fields=fields, tables=tables or {})

	def create(self, spec: dict[str, Any]) -> None:
		frappe.get_doc({"doctype": "Custom Field", "is_system_generated": 1, **spec}).insert()

	def apply_changes(self, changes: list) -> None:
		"""Write all custom fields, then alter each DocType's table once, as `create_custom_fields` does.

		Without this, every field triggers its own table alteration and cache clear.
		"""
		previous = frappe.flags.in_create_custom_fields
		frappe.flags.in_create_custom_fields = True
		try:
			super().apply_changes(changes)
		finally:
			frappe.flags.in_create_custom_fields = previous

		for doctype in dict.fromkeys(change.resource.spec["dt"] for change in changes):
			frappe.clear_cache(doctype=doctype)
			frappe.db.updatedb(doctype)

	def update(self, spec: dict[str, Any], changes: dict[str, Any]) -> None:
		name = frappe.db.get_value("Custom Field", {"dt": spec["dt"], "fieldname": spec["fieldname"]})
		doc = frappe.get_doc("Custom Field", name)
		doc.update(changes)
		doc.save()

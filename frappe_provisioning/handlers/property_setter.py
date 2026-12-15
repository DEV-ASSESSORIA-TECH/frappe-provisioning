from copy import copy
from typing import Any, ClassVar

import frappe

from frappe_provisioning.engine.handler import Handler, non_scalar_errors
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.schema import FieldEffect, planning_meta
from frappe_provisioning.handlers.schema_reads import check_read, read_record

ATTRIBUTES = {"doc_type", "field_name", "property", "value", "property_type"}


def doctype_or_field(spec: dict[str, Any]) -> str:
	return "DocField" if spec.get("field_name") else "DocType"


class PropertySetterHandler(Handler):
	"""Property Setter on a DocType (no `field_name`) or on one of its fields.

	`property_type` defaults to the type of the property in the DocField or DocType definition.
	"""

	resource_type: ClassVar[str] = "property_setter"
	order: ClassVar[int] = 20
	changes_schema: ClassVar[bool] = True
	identity_fields: ClassVar[tuple[str, ...]] = ("doc_type", "field_name", "property")
	optional_identity_fields: ClassVar[tuple[str, ...]] = ("field_name",)
	planning_effects: tuple = ()

	def for_plan(self, effects, *, cache=None):
		effects = tuple(effect for effect in effects if isinstance(effect, FieldEffect))
		if not effects:
			return self
		reader = copy(self)
		reader.planning_effects = effects
		reader.planning_metadata = {}
		reader.planning_cache = {} if cache is None else cache
		return reader

	def check_target(self, spec):
		if errors := self.validate(spec):
			raise ProvisioningError("; ".join(errors))
		meta = (
			planning_meta(
				spec["doc_type"],
				self.planning_effects,
				self.planning_cache,
				metadata_cache=self.planning_metadata,
			)
			if self.planning_effects
			else frappe.get_meta(spec["doc_type"])
		)
		if spec.get("field_name") and not meta.get_field(spec["field_name"]):
			raise ProvisioningError(f"field '{spec['doc_type']}.{spec['field_name']}' does not exist")

	def validate(self, spec: dict[str, Any]) -> list[str]:
		errors = super().validate(spec) + non_scalar_errors(spec)
		if "value" not in spec:
			errors.append("missing required attribute 'value'")
		errors.extend(f"unknown attribute '{name}'" for name in spec if name not in ATTRIBUTES)
		property_type = spec.get("property_type")
		if property_type not in (None, "") and (
			not isinstance(property_type, str) or not property_type.strip()
		):
			errors.append("'property_type' must be a non-empty string, null or empty")
		if errors:
			return errors

		if not frappe.db.exists("DocType", spec["doc_type"]):
			errors.append(f"DocType '{spec['doc_type']}' does not exist")
		if not self.property_type(spec):
			errors.append(f"'{spec['property']}' is not a property of {doctype_or_field(spec)}")
		return errors

	def key(self, spec: dict[str, Any]) -> str:
		return f"{spec['doc_type']}-{spec.get('field_name') or 'main'}-{spec['property']}"

	def read(self, spec: dict[str, Any]) -> dict[str, Any] | None:
		check_read("Property Setter")
		self.check_target(spec)
		name = self.existing_name(spec)
		if not name:
			return None
		values = read_record("Property Setter", name, [*self.compared_fields(spec), "property_type"])
		return {field: values[field] for field in self.compared_fields(spec)}

	def planning_effect(self, change):
		from frappe.utils import cast

		from frappe_provisioning.engine.policies import CREATE, UPDATE
		from frappe_provisioning.handlers.schema import FieldEffect

		if change.action not in (CREATE, UPDATE):
			return None
		spec = change.resource.spec
		property_type = spec.get("property_type") or (
			read_record("Property Setter", self.existing_name(spec), ["property_type"])["property_type"]
			if change.action == UPDATE
			else self.property_type(spec)
		)
		return FieldEffect(
			spec["doc_type"],
			spec.get("field_name") or None,
			{spec["property"]: cast(property_type, spec["value"])},
			property_setter=True,
		)

	def create(self, spec: dict[str, Any]) -> None:
		self.check_target(spec)
		doc = frappe.get_doc(
			{
				"doctype": "Property Setter",
				"doctype_or_field": doctype_or_field(spec),
				"doc_type": spec["doc_type"],
				"field_name": spec.get("field_name"),
				"property": spec["property"],
				"value": spec["value"],
				"property_type": spec.get("property_type") or self.property_type(spec),
				"is_system_generated": 1,
			}
		)
		doc.flags.validate_fields_for_doctype = True
		doc.insert()

	def update(self, spec: dict[str, Any], changes: dict[str, Any]) -> None:
		self.check_target(spec)
		doc = frappe.get_doc("Property Setter", self.existing_name(spec))
		doc.update(changes)
		doc.flags.validate_fields_for_doctype = True
		doc.save()

	def compared_fields(self, spec: dict[str, Any]) -> list[str]:
		return ["value", *(["property_type"] if spec.get("property_type") else [])]

	def existing_name(self, spec: dict[str, Any]) -> str | None:
		filters = {
			"doc_type": spec["doc_type"],
			"property": spec["property"],
			"doctype_or_field": doctype_or_field(spec),
		}
		if spec.get("field_name"):
			filters["field_name"] = spec["field_name"]
		# Property setters created without `doctype_or_field` are found by their name.
		return frappe.db.get_value("Property Setter", filters) or frappe.db.exists(
			"Property Setter", self.key(spec)
		)

	def property_type(self, spec: dict[str, Any]) -> str | None:
		df = frappe.get_meta(doctype_or_field(spec)).get_field(spec["property"])
		return df.fieldtype if df else None

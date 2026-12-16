import inspect
from copy import copy
from functools import cache
from typing import Any, ClassVar

import frappe

from frappe_provisioning.engine.handler import Handler, non_scalar_errors
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.schema import FieldEffect, planning_meta
from frappe_provisioning.handlers.schema_reads import check_read, read_record

ATTRIBUTES = {"doc_type", "field_name", "property", "value", "property_type"}

# DocField properties that define the database column or its indexes.
STORAGE_PROPERTIES = frozenset({"fieldtype", "length", "precision", "default", "unique", "search_index"})

# Rows listed when stored values do not fit a narrower column.
REPORTED_ROWS = 5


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

	def target_meta(self, spec):
		if not self.planning_effects:
			return frappe.get_meta(spec["doc_type"])
		return planning_meta(
			spec["doc_type"],
			self.planning_effects,
			self.planning_cache,
			metadata_cache=self.planning_metadata,
		)

	def check_target(self, spec):
		if errors := self.validate(spec):
			raise ProvisioningError("; ".join(errors))
		if spec.get("field_name") and not self.target_meta(spec).get_field(spec["field_name"]):
			raise ProvisioningError(f"field '{spec['doc_type']}.{spec['field_name']}' does not exist")

	def check_write(self, change):
		"""Reject writes that Customize Form rejects for the column, or that Frappe would turn into deletions."""
		from frappe_provisioning.engine.policies import CREATE

		spec = change.resource.spec
		self.check_target(spec)
		if spec.get("field_name"):
			if spec["property"] in STORAGE_PROPERTIES:
				check_storage_change(spec, self.target_meta(spec), self.declared_value(spec))
		elif change.action == CREATE:
			check_native_deletions(spec)

	def declared_value(self, spec):
		from frappe.utils import cast

		return cast(spec.get("property_type") or self.property_type(spec), spec["value"])

	def apply_changes(self, changes: list) -> None:
		"""Write the batch, then alter each table whose column definition the batch changed.

		The table is altered once per DocType after all writes, as Customize Form does. Batches that
		change no column definition alter nothing, because the alteration commits on MariaDB.
		"""
		altered = []
		for change in changes:
			spec = change.resource.spec
			if spec.get("field_name") and spec["property"] in STORAGE_PROPERTIES:
				df = frappe.get_meta(spec["doc_type"]).get_field(spec["field_name"])
				if df and df.get(spec["property"]) != self.declared_value(spec):
					altered.append(spec["doc_type"])
		super().apply_changes(changes)
		for doctype in dict.fromkeys(altered):
			frappe.clear_cache(doctype=doctype)
			frappe.db.updatedb(doctype)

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

	def check_recovery(self, spec):
		check_read("Property Setter")
		frappe.has_permission("Property Setter", "create", throw=True)

	def check_adoption(self, spec):
		from frappe_provisioning.handlers.ownership import check_schema_adoption

		check_schema_adoption(self, spec, "Property Setter")

	def ownership_identity(self, spec):
		from frappe_provisioning.handlers.ownership import native_identity

		return native_identity(self, spec)

	def export(self, selector, *, fields, tables=None):
		from frappe_provisioning.handlers.exporting import schema_export

		return schema_export(self, selector, fields=fields, tables=tables or {})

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


def check_storage_change(spec, meta, declared):
	"""Apply the Customize Form checks for a field type change or a narrower column."""
	from frappe.custom.doctype.customize_form.customize_form import ALLOWED_FIELDTYPE_CHANGE

	df = meta.get_field(spec["field_name"])
	if df.get("is_virtual"):
		return
	label = f"'{meta.name}.{spec['field_name']}'"
	if spec["property"] == "fieldtype":
		if declared == df.fieldtype:
			return
		if not any(df.fieldtype in group and declared in group for group in ALLOWED_FIELDTYPE_CHANGE):
			raise ProvisioningError(
				f"field type of {label} cannot be changed from {df.fieldtype} to {declared}"
			)
		before = column_length(df.fieldtype, df.get("length"))
		after = column_length(declared, df.get("length"))
	elif spec["property"] == "length":
		before = column_length(df.fieldtype, df.get("length"))
		after = column_length(df.fieldtype, declared)
	else:
		return
	if after and (not before or after < before):
		check_stored_lengths(meta, spec["field_name"], after)


def column_length(fieldtype, length):
	"""Effective column length: the declared length, else the type's default; 0 means not length-bound."""
	from frappe.utils import cint

	size = (frappe.db.type_map.get(fieldtype) or (None, None))[1]
	if not cint(size):
		return 0
	return cint(length) or cint(size)


def check_stored_lengths(meta, fieldname, length):
	"""Fail while stored values are longer than `length` characters, before any table alteration."""
	from pypika.terms import Function

	native = frappe.get_meta(meta.name)
	if native.issingle or native.is_virtual or not native.get_field(fieldname):
		return
	table = frappe.qb.DocType(meta.name)
	rows = (
		frappe.qb.from_(table)
		.select(table.name)
		.where(Function("CHAR_LENGTH", table[fieldname]) > length)
		.limit(REPORTED_ROWS)
		.run(pluck=True)
	)
	if rows:
		raise ProvisioningError(
			f"values of '{meta.name}.{fieldname}' are longer than {length} characters: " + ", ".join(rows)
		)


@cache
def native_deletion_is_scoped() -> bool:
	"""Whether Frappe limits the deletion on Property Setter creation to the same `doctype_or_field`."""
	from frappe.custom.doctype.property_setter.property_setter import delete_property_setter

	return "doctype_or_field" in inspect.signature(delete_property_setter).parameters


def check_native_deletions(spec):
	"""Refuse a DocType Property Setter whose native creation would delete other Property Setters.

	Without the scoped deletion, Frappe deletes every Property Setter of the DocType with the same
	property when it creates one without a field, including field and row setters created elsewhere.
	"""
	if native_deletion_is_scoped():
		return
	names = [
		setter.name
		for setter in frappe.get_all(
			"Property Setter",
			filters={"doc_type": spec["doc_type"], "property": spec["property"]},
			fields=["name", "doctype_or_field"],
			order_by="name",
		)
		if setter.doctype_or_field != "DocType"
	]
	if names:
		raise ProvisioningError(
			f"creating the DocType Property Setter '{spec['doc_type']}.{spec['property']}' would make Frappe "
			"delete these Property Setters: " + ", ".join(names)
		)

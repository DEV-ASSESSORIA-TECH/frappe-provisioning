"""Read-only metadata overlays for explicitly dependent resources."""

from dataclasses import dataclass
from typing import Any

import frappe

from frappe_provisioning.engine.resource import ProvisioningError


@dataclass(frozen=True)
class FieldEffect:
	doctype: str
	fieldname: str | None
	attributes: dict[str, Any]
	property_setter: bool = False


class PlanningMeta:
	"""Delegate to native metadata, replacing only declared field definitions."""

	def __init__(self, native, effects):
		self.native = native
		self.fields = {}
		self.attributes = {}
		effects = [
			effect for effect in effects if isinstance(effect, FieldEffect) and effect.doctype == native.name
		]
		for effect in effects:
			if not effect.property_setter:
				self.overlay(effect)
		if self.fields:
			from frappe.utils import cast

			setters = frappe.db.get_values(
				"Property Setter",
				filters={"doc_type": native.name, "doctype_or_field": "DocField"},
				fieldname=["field_name", "property", "property_type", "value"],
				as_dict=True,
			)
			for setter in setters:
				if setter.field_name in self.fields:
					self.fields[setter.field_name].set(
						setter.property, cast(setter.property_type, setter.value)
					)
		for effect in effects:
			if effect.property_setter:
				self.overlay(effect)

	def overlay(self, effect):
		if effect.fieldname is None:
			self.attributes.update(effect.attributes)
			return
		current = self.get_field(effect.fieldname)
		values = current.as_dict() if current else {"fieldname": effect.fieldname}
		field = frappe.get_doc({"doctype": "DocField", **values, **effect.attributes})
		if not effect.property_setter:
			field.update(field.get_valid_dict())
		self.fields[effect.fieldname] = field

	def __getattr__(self, name):
		return self.attributes[name] if name in self.attributes else getattr(self.native, name)

	def get_field(self, name):
		return self.fields.get(name) or self.native.get_field(name)

	def permitted(self, native_fields, *, parenttype=None):
		levels = self.native.get_permlevel_access(permission_type="read", parenttype=parenttype)
		return [
			*(name for name in native_fields if name not in self.fields),
			*(
				name
				for name, df in self.fields.items()
				if frappe.session.user == "Administrator"
				or (
					(df.permlevel or 0) in levels
					and (not self.native.get_field(name) or name in native_fields)
				)
			),
		]

	def table_readable(self, name):
		before, after = self.native.get_field(name), self.get_field(name)
		levels = self.native.get_permlevel_access(permission_type="read")
		return (
			after and (after.permlevel or 0) in levels and (not before or (before.permlevel or 0) in levels)
		)

	def check_storage(self, names):
		for attribute in ("issingle", "istable", "is_virtual"):
			if bool(getattr(self, attribute)) != bool(getattr(self.native, attribute)):
				raise ProvisioningError(
					f"DocType '{self.name}' changes its storage kind; apply its schema separately"
				)
		for name in names:
			before, after = self.native.get_field(name), self.get_field(name)
			if (
				before
				and after
				and (
					before.fieldtype != after.fieldtype
					or (
						before.fieldtype in {"Table", "Table MultiSelect"} and before.options != after.options
					)
				)
			):
				raise ProvisioningError(
					f"field '{self.name}.{name}' changes its storage type; apply its schema separately"
				)

	def check_identity(self, names):
		for name in names:
			if name in self.fields:
				before = self.native.get_field(name)
				if not before or before.fieldtype != self.fields[name].fieldtype:
					raise ProvisioningError(
						f"identity field '{self.name}.{name}' requires an existing field with the same type; "
						"apply its schema separately before using it as an identity"
					)

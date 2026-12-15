"""Read-only metadata overlays for explicitly dependent resources."""

from dataclasses import dataclass
from typing import Any

import frappe

from frappe_provisioning.engine.resource import ProvisioningError

# Native Meta members that list fields. An overlay exposes only `get_field`, so these would silently
# ignore planned fields; they fail instead.
FIELD_COLLECTIONS = frozenset(
	{
		"fields",
		"_fields",
		"_table_fields",
		"get",
		"as_dict",
		"get_valid_columns",
		"get_fieldnames_with_value",
		"get_link_fields",
		"get_dynamic_link_fields",
		"get_select_fields",
		"get_table_fields",
		"get_data_fields",
	}
)


@dataclass(frozen=True)
class FieldEffect:
	doctype: str
	fieldname: str | None
	attributes: dict[str, Any]
	property_setter: bool = False


class PlanningMeta:
	"""Delegate to native metadata, replacing only declared field definitions.

	Only `get_field` reflects planned fields. Members that list fields raise AttributeError.
	"""

	def __init__(self, native, effects, *, cache=None):
		self.native = native
		self.overlays = {}
		self.attributes = {}
		effects = [
			effect for effect in effects if isinstance(effect, FieldEffect) and effect.doctype == native.name
		]
		for effect in effects:
			if not effect.property_setter:
				self.overlay(effect)
		if self.overlays:
			from frappe.utils import cast

			for setter in stored_property_setters(native.name, {} if cache is None else cache):
				if setter.field_name in self.overlays:
					self.overlays[setter.field_name].set(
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
		self.overlays[effect.fieldname] = field

	def __getattr__(self, name):
		if name.startswith("__") or name in {"native", "overlays", "attributes"}:
			raise AttributeError(name)
		if name in FIELD_COLLECTIONS:
			raise AttributeError(f"planning metadata for '{self.native.name}' does not provide '{name}'")
		return self.attributes[name] if name in self.attributes else getattr(self.native, name)

	def get_field(self, name):
		return self.overlays.get(name) or self.native.get_field(name)

	def permitted(self, native_fields, *, parenttype=None):
		levels = self.native.get_permlevel_access(permission_type="read", parenttype=parenttype)
		return [
			*(name for name in native_fields if name not in self.overlays),
			*(
				name
				for name, df in self.overlays.items()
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
			if name in self.overlays:
				before = self.native.get_field(name)
				if not before or before.fieldtype != self.overlays[name].fieldtype:
					raise ProvisioningError(
						f"identity field '{self.name}.{name}' requires an existing field with the same type; "
						"apply its schema separately before using it as an identity"
					)


def stored_property_setters(doctype, cache):
	"""Field Property Setters of a DocType, read once per plan."""
	key = ("property_setters", doctype)
	if key not in cache:
		cache[key] = frappe.db.get_values(
			"Property Setter",
			filters={"doc_type": doctype, "doctype_or_field": "DocField"},
			fieldname=["field_name", "property", "property_type", "value"],
			as_dict=True,
		)
	return cache[key]


def planning_meta(doctype, effects, cache, *, metadata_cache=None):
	"""Build at most one relevant overlay per DocType within the current reader."""
	relevant = tuple(
		effect for effect in effects if isinstance(effect, FieldEffect) and effect.doctype == doctype
	)
	if not relevant:
		return frappe.get_meta(doctype)
	metadata_cache = {} if metadata_cache is None else metadata_cache
	if doctype not in metadata_cache:
		metadata_cache[doctype] = PlanningMeta(frappe.get_meta(doctype), relevant, cache=cache)
	return metadata_cache[doctype]


def permitted_fields(meta, native_fields, *, parenttype=None):
	"""Readable field names: the native ones, adjusted for planned fields the user may read."""
	if isinstance(meta, PlanningMeta):
		return meta.permitted(native_fields, parenttype=parenttype)
	return native_fields


def table_readable(meta, name):
	"""Whether the session user may read a parent table field, as it is and as planned."""
	if frappe.session.user == "Administrator":
		return bool(meta.get_field(name))
	if isinstance(meta, PlanningMeta):
		return bool(meta.table_readable(name))
	df = meta.get_field(name)
	return bool(df) and (df.permlevel or 0) in meta.get_permlevel_access(permission_type="read")


def check_planned(meta, names, *, identifiers=()):
	"""Reject planned storage changes of the used fields, and planned identifier fields."""
	if isinstance(meta, PlanningMeta):
		meta.check_storage([*identifiers, *names])
		meta.check_identity(identifiers)

import json
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from math import isfinite
from typing import Any, ClassVar

import frappe
from frappe.model import get_permitted_fields

from frappe_provisioning.engine.comparison import MISSING, structured_diff
from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.resource import ProvisioningError

TEXT_TYPES = {
	"Data",
	"Small Text",
	"Text",
	"Long Text",
	"Text Editor",
	"Markdown Editor",
	"HTML Editor",
	"Code",
	"Select",
	"Link",
	"Dynamic Link",
	"Attach",
	"Attach Image",
	"Signature",
	"Color",
	"Barcode",
	"Autocomplete",
	"Phone",
	"Icon",
}
INTEGER_TYPES = {"Int", "Long Int"}
NUMBER_TYPES = {"Float", "Currency", "Percent", "Duration", "Rating"}
FIELD_TYPES = TEXT_TYPES | INTEGER_TYPES | NUMBER_TYPES | {"Check", "Date", "Datetime", "Time", "JSON"}
ATTRIBUTES = {"doctype", "identity", "fields"}


class DocumentHandler(Handler):
	resource_type = "document"
	order = 100
	identity_fields: ClassVar[tuple[str, ...]] = ("doctype", "identity")

	def validate(self, spec: dict[str, Any]) -> list[str]:
		errors = [f"unknown attribute '{name}'" for name in spec if name not in ATTRIBUTES]
		if not isinstance(spec.get("doctype"), str) or not spec["doctype"].strip():
			errors.append("'doctype' must be a non-empty string")
		identity = spec.get("identity")
		if not isinstance(identity, dict) or set(identity) not in ({"name"}, {"fields"}):
			errors.append("'identity' must contain exactly 'name' or 'fields'")
		elif "name" in identity:
			if not isinstance(identity["name"], str) or not identity["name"].strip():
				errors.append("'identity.name' must be a non-empty string")
		else:
			errors.extend(field_errors(identity["fields"], "identity.fields", identifiers=True))
		errors.extend(field_errors(spec.get("fields"), "fields"))
		if not errors:
			for name, value in identity.get("fields", {}).items():
				if name in spec["fields"] and structured_diff({name: value}, spec["fields"], [name]):
					errors.append(f"identity field '{name}' conflicts with fields")
		return errors

	def key(self, spec: dict[str, Any]) -> str:
		return json.dumps([spec["doctype"], spec["identity"]], sort_keys=True, separators=(",", ":"))

	def schema(self, spec):
		errors = self.validate(spec)
		if errors:
			raise ProvisioningError("; ".join(errors))
		allowed = frappe.get_hooks("provisioning_document_doctypes") or []
		if not isinstance(allowed, (list, tuple)) or any(
			not isinstance(name, str) or not name.strip() for name in allowed
		):
			raise ProvisioningError("'provisioning_document_doctypes' must be a list of DocType names")
		doctype = spec["doctype"]
		if doctype not in allowed:
			raise ProvisioningError(f"DocType '{doctype}' is not admitted by provisioning_document_doctypes")
		meta = frappe.get_meta(doctype)
		if meta.issingle or meta.istable or meta.is_virtual:
			raise ProvisioningError(f"DocType '{doctype}' must be a stored, non-Single parent DocType")
		frappe.has_permission(doctype, "read", throw=True)
		permitted = get_permitted_fields(doctype, permission_type="read")
		identifiers = spec["identity"].get("fields", {})
		for name, value in {**identifiers, **spec["fields"]}.items():
			df = meta.get_field(name)
			if (
				not df
				or name.startswith("_")
				or df.fieldtype not in FIELD_TYPES
				or df.read_only
				or df.is_virtual
			):
				raise ProvisioningError(f"field '{doctype}.{name}' is not a supported writable field")
			if name not in permitted:
				raise frappe.PermissionError(f"no read permission for field '{doctype}.{name}'")
			if name in identifiers and df.fieldtype in {"JSON", "Text Editor", "Code"}:
				raise ProvisioningError(f"field '{doctype}.{name}' cannot identify a document")
			normalize(df.fieldtype, value)
		return meta

	def existing(self, spec):
		doctype = spec["doctype"]
		identity = spec["identity"]
		meta = frappe.get_meta(doctype)
		filters = (
			{"name": identity["name"]}
			if "name" in identity
			else {
				name: normalize(meta.get_field(name).fieldtype, value)
				for name, value in identity["fields"].items()
			}
		)
		# Global matching after the schema permission check prevents hidden records from appearing missing.
		matches = frappe.get_all(
			doctype, filters=filters, fields=["name"], limit_page_length=2, order_by="name"
		)
		docs = []
		for match in matches:
			doc = frappe.get_doc(doctype, match.name)
			doc.check_permission("read")
			docs.append(doc)
		if len(docs) > 1:
			raise ProvisioningError(f"ambiguous identity for DocType '{doctype}'")
		return docs[0] if docs else None

	def read(self, spec):
		self.schema(spec)
		doc = self.existing(spec)
		if doc is None:
			return None
		return {name: doc.get(name) for name in self.compared_fields(spec)}

	def compared_fields(self, spec):
		return [name for name in spec["fields"] if name not in spec["identity"].get("fields", {})]

	def compare(self, spec, current):
		meta = frappe.get_meta(spec["doctype"])
		names = self.compared_fields(spec)
		desired = {name: normalize(meta.get_field(name).fieldtype, spec["fields"][name]) for name in names}
		actual = {
			name: normalize(meta.get_field(name).fieldtype, current[name], stored=True)
			for name in names
			if name in current
		}
		differences = structured_diff(desired, actual, names)
		return {name: (current.get(name, MISSING), spec["fields"][name]) for name in differences}

	def create(self, spec):
		meta = self.schema(spec)
		if self.existing(spec) is not None:
			raise ProvisioningError(f"document appeared after planning: {self.key(spec)}")
		values = {**deepcopy(spec["fields"]), **spec["identity"].get("fields", {})}
		doc = frappe.get_doc({"doctype": spec["doctype"], **write_values(meta, values)})
		doc.insert(set_name=spec["identity"].get("name"))

	def update(self, spec, changes):
		meta = self.schema(spec)
		doc = self.existing(spec)
		if doc is None:
			raise ProvisioningError(f"document disappeared after planning: {self.key(spec)}")
		if set(changes) - set(self.compared_fields(spec)):
			raise ProvisioningError("updates must contain only declared non-identity fields")
		doc.check_permission("write")
		doc.update(write_values(meta, changes))
		doc.save()


def field_errors(values, label, identifiers=False):
	if not isinstance(values, dict) or (identifiers and not values):
		return [f"'{label}' must be a {'non-empty ' if identifiers else ''}JSON object"]
	errors = []
	for name, value in values.items():
		if not isinstance(name, str) or not name or not name.isascii() or not name.replace("_", "").isalnum():
			errors.append(f"invalid field name in '{label}': {name!r}")
		elif name.startswith("_") or name in {
			"doctype",
			"name",
			"owner",
			"creation",
			"modified",
			"modified_by",
			"docstatus",
			"idx",
			"parent",
			"parenttype",
			"parentfield",
			"flags",
		}:
			errors.append(f"control field '{name}' is not allowed in '{label}'")
		elif identifiers and (value is None or isinstance(value, (dict, list)) or value == ""):
			errors.append(f"identifier '{name}' must be a non-null, non-empty scalar")
		try:
			structured_diff({name: value}, {}, [name])
		except (TypeError, ValueError) as error:
			errors.append(f"invalid value for '{label}.{name}': {error}")
	return errors


def normalize(fieldtype, value, *, stored=False):
	"""Normalize native storage types; JSON keeps its own typed comparison rules."""
	try:
		if fieldtype == "JSON":
			if stored and isinstance(value, str):
				value = json.loads(value)
			structured_diff({"value": value}, {}, ["value"])
			return value
		if fieldtype == "Check":
			if value is None:
				return 0
			if value not in (0, 1) or not isinstance(value, (bool, int)):
				raise ValueError("expected boolean or 0/1")
			return int(value)
		if fieldtype in INTEGER_TYPES | NUMBER_TYPES:
			if value is None:
				return 0
			if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
				raise ValueError("expected a number")
			number = Decimal(str(value))
			if not number.is_finite():
				raise ValueError("expected a finite number")
			if fieldtype in INTEGER_TYPES:
				if number != number.to_integral_value():
					raise ValueError("expected an integer")
				return int(number)
			if not isfinite(float(number)):
				raise ValueError("expected a finite number")
			return float(number)
		if value is None:
			return None
		if fieldtype in TEXT_TYPES:
			if not isinstance(value, str):
				raise ValueError("expected a string or null")
			return value
		if fieldtype == "Date":
			if isinstance(value, datetime):
				raise ValueError("expected an ISO date")
			return (value if isinstance(value, date) else date.fromisoformat(value)).isoformat()
		if fieldtype == "Datetime":
			result = value if isinstance(value, datetime) else datetime.fromisoformat(value)
			if result.tzinfo:
				raise ValueError("expected a timezone-free ISO datetime")
			return result.isoformat(sep=" ")
		if fieldtype == "Time":
			if isinstance(value, timedelta):
				if not timedelta(0) <= value < timedelta(days=1):
					raise ValueError("expected a time within one day")
				value = (datetime.min + value).time()
			result = value if isinstance(value, time) else time.fromisoformat(value)
			if result.tzinfo:
				raise ValueError("expected a timezone-free ISO time")
			return result.isoformat()
	except (TypeError, ValueError, OverflowError) as error:
		raise ProvisioningError(f"invalid {fieldtype} value: {error}") from error
	raise ProvisioningError(f"unsupported field type '{fieldtype}'")


def write_values(meta, values):
	return {
		name: json.dumps(value, allow_nan=False)
		if meta.get_field(name).fieldtype == "JSON"
		else deepcopy(value)
		for name, value in values.items()
	}

import json
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from math import isfinite

from frappe_provisioning.engine.comparison import structured_diff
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
			if isinstance(value, bool) or not (
				isinstance(value, (int, float, Decimal)) or (stored and isinstance(value, str))
			):
				raise ValueError("expected a number")
			number = Decimal(value.strip() or "0") if isinstance(value, str) else Decimal(str(value))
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
	except (TypeError, ValueError, OverflowError, InvalidOperation) as error:
		raise ProvisioningError(f"invalid {fieldtype} value: {error}") from error
	raise ProvisioningError(f"unsupported field type '{fieldtype}'")


def write_values(meta, values):
	return {
		name: json.dumps(value, allow_nan=False)
		if meta.get_field(name).fieldtype == "JSON"
		else deepcopy(value)
		for name, value in values.items()
	}

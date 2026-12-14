"""Scalar compatibility and structured JSON comparison for handlers."""

from decimal import Decimal
from enum import Enum
from math import isfinite
from typing import Any


class _Missing(Enum):
	VALUE = "missing"

	def __repr__(self):
		return "<missing>"


MISSING = _Missing.VALUE


def diff(spec: dict[str, Any], current: dict[str, Any], fields: list[str]) -> dict[str, tuple[Any, Any]]:
	"""Compare selected fields using the existing scalar normalization."""
	return {
		name: (current.get(name), spec[name])
		for name in fields
		if normalize(current.get(name)) != normalize(spec[name])
	}


def normalize(value: Any) -> str:
	"""Preserve scalar equivalences used by existing handlers."""
	if value is None:
		return ""
	if isinstance(value, bool):
		value = int(value)
	if isinstance(value, (float, Decimal)) and value == int(value):
		value = int(value)
	return str(value)


def structured_diff(
	spec: dict[str, Any], current: dict[str, Any], fields: list[str]
) -> dict[str, tuple[Any, Any]]:
	"""Compare complete JSON values of selected fields without changing either input."""
	differences = {}
	for name in fields:
		declared = _structured_value(spec[name])
		actual = current.get(name, MISSING)
		if actual is MISSING or _structured_value(actual) != declared:
			differences[name] = (actual, spec[name])
	return differences


def _structured_value(value: Any) -> tuple:
	if value is None:
		return ("null",)
	if isinstance(value, bool):
		return ("boolean", value)
	if isinstance(value, (int, float, Decimal)):
		if (isinstance(value, float) and not isfinite(value)) or (
			isinstance(value, Decimal) and not value.is_finite()
		):
			raise ValueError("structured numbers must be finite")
		return ("number", Decimal(str(value)) if isinstance(value, float) else value)
	if isinstance(value, str):
		return ("string", value)
	if isinstance(value, list):
		return ("array", tuple(_structured_value(item) for item in value))
	if isinstance(value, dict):
		if any(not isinstance(key, str) for key in value):
			raise TypeError("structured object keys must be strings")
		return ("object", tuple((key, _structured_value(value[key])) for key in sorted(value)))
	raise TypeError(f"unsupported structured value type: {type(value).__name__}")

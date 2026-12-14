"""Read and write finite JSON numbers without an intermediate binary float."""

import json
from decimal import Decimal


def invalid_number(value):
	raise ValueError(f"non-finite JSON number: {value}")


def loads(text):
	return json.loads(text, parse_float=Decimal, parse_constant=invalid_number)


def dumps(value):
	if isinstance(value, Decimal):
		if not value.is_finite():
			raise ValueError("JSON numbers must be finite")
		return str(value)
	if isinstance(value, dict):
		if any(not isinstance(key, str) for key in value):
			raise TypeError("JSON object keys must be strings")
		return "{" + ",".join(json.dumps(key) + ":" + dumps(item) for key, item in value.items()) + "}"
	if isinstance(value, list):
		return "[" + ",".join(dumps(item) for item in value) + "]"
	return json.dumps(value, allow_nan=False, separators=(",", ":"))

"""Offline, versioned schemas shipped in the Python package."""

import json
from importlib.resources import files


def get_schema(kind, *, version=1):
	"""Return an independent schema dictionary without remote resolution."""
	if kind not in (
		"manifest",
		"selection",
		"report",
		"adoption",
		"recovery",
		"history",
		"source",
		"sources",
	):
		raise ValueError("unknown provisioning schema")
	if type(version) is not int or version != 1:
		raise ValueError("unsupported schema version")
	return json.loads(
		files(__package__).joinpath(f"{kind}-v{version}.schema.json").read_text(encoding="utf-8")
	)

"""Policies decide what happens to a declared resource, given its current state on the site.

Each policy is a function `(exists, differences) -> action`:

- `exists`: whether the resource exists on the site.
- `differences`: compared attributes whose site value differs from the declared value.
"""

from collections.abc import Callable

CREATE = "create"
UPDATE = "update"
UNCHANGED = "unchanged"
VIOLATION = "violation"


def default(exists: bool, differences: dict) -> str:
	"""Create the resource if it does not exist. Never update it."""
	return UNCHANGED if exists else CREATE


def managed(exists: bool, differences: dict) -> str:
	"""Keep the declared attributes equal to the manifest."""
	if not exists:
		return CREATE
	return UPDATE if differences else UNCHANGED


def validate(exists: bool, differences: dict) -> str:
	"""Only check that the site matches the manifest. Never write."""
	return VIOLATION if not exists or differences else UNCHANGED


POLICIES: dict[str, Callable[[bool, dict], str]] = {
	"default": default,
	"managed": managed,
	"validate": validate,
}

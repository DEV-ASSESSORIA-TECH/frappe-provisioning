"""Pure child-table validation and reconciliation; no database access."""

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from frappe_provisioning.engine.comparison import structured_diff
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.document_fields import field_errors, normalize

STRATEGIES = {"replace", "merge", "append"}


def table_errors(tables):
	if not isinstance(tables, dict):
		return ["'tables' must be a JSON object"]
	errors = field_errors(dict.fromkeys(tables), "tables")
	for name, table in tables.items():
		label = f"tables.{name}"
		if not isinstance(table, dict):
			errors.append(f"'{label}' must be a JSON object")
			continue
		errors.extend(
			f"unknown attribute '{label}.{key}'" for key in table if key not in {"strategy", "key", "rows"}
		)
		if not isinstance(table.get("strategy"), str) or table["strategy"] not in STRATEGIES:
			errors.append(f"'{label}.strategy' must be replace, merge or append")
		keys = table.get("key")
		if not isinstance(keys, list) or not keys or any(not isinstance(key, str) for key in keys):
			errors.append(f"'{label}.key' must be a non-empty list of field names")
			keys = []
		elif len(set(keys)) != len(keys):
			errors.append(f"'{label}.key' contains repeated fields")
		errors.extend(field_errors(dict.fromkeys(keys), f"{label}.key"))
		rows = table.get("rows")
		if not isinstance(rows, list):
			errors.append(f"'{label}.rows' must be a list")
			continue
		for index, row in enumerate(rows):
			errors.extend(field_errors(row, f"{label}.rows[{index}]"))
			if isinstance(row, dict):
				errors.extend(
					field_errors(
						{key: row.get(key) for key in keys}, f"{label}.rows[{index}].key", identifiers=True
					)
				)
	return errors


@dataclass
class TableChanges:
	"""Selected row indices and declared values, plus a report of the managed differences."""

	rows: list[tuple[int | None, dict[str, Any]]] = field(default_factory=list)
	before_keys: list[dict[str, Any]] = field(default_factory=list)
	details: dict[str, Any] = field(default_factory=dict)

	@property
	def changed(self):
		return bool(self.details)

	def __repr__(self):
		return repr(self.details)


def row_key(row, keys, fieldtypes, *, stored):
	values = {}
	for key in keys:
		value = row.get(key)
		if value is None or isinstance(value, (list, dict)) or value == "":
			raise ProvisioningError(f"missing or empty child-row key '{key}'")
		values[key] = normalize(fieldtypes[key], value, stored=stored)
	return tuple(values.values()), values


def index_rows(rows, keys, fieldtypes, *, stored):
	index = {}
	identities = []
	for position, row in enumerate(rows):
		identity, values = row_key(row, keys, fieldtypes, stored=stored)
		if identity in index:
			raise ProvisioningError(f"duplicate child-row key {values!r}")
		index[identity] = position
		identities.append(values)
	return index, identities


def reconcile(table, current, fieldtypes):
	"""Compute row operations without mutating inputs or exposing undeclared row fields."""
	keys, strategy, declared = table["key"], table["strategy"], table["rows"]
	existing, current_keys = index_rows(current, keys, fieldtypes, stored=True)
	requested, declared_keys = index_rows(declared, keys, fieldtypes, stored=False)
	result = TableChanges(before_keys=current_keys)
	added, updated = [], []
	updates = {}
	for row, identity in zip(declared, declared_keys, strict=True):
		position = existing.get(tuple(identity.values()))
		if position is None:
			values = deepcopy(row)
			added.append({"key": identity, "fields": values})
			updates[tuple(identity.values())] = (None, values)
		else:
			differences = {}
			if strategy != "append":
				for name in row:
					if name in keys:
						continue
					desired = normalize(fieldtypes[name], row[name])
					actual = normalize(fieldtypes[name], current[position].get(name), stored=True)
					if structured_diff({name: desired}, {name: actual}, [name]):
						differences[name] = (actual, desired)
			values = {name: deepcopy(row[name]) for name in differences}
			updates[tuple(identity.values())] = (position, values)
			if differences:
				updated.append({"key": identity, "fields": differences})
	if strategy == "replace":
		result.rows = [updates[tuple(identity.values())] for identity in declared_keys]
	else:
		result.rows = [
			updates.get(tuple(identity.values()), (position, {}))
			for position, identity in enumerate(current_keys)
		]
		result.rows.extend(
			updates[tuple(identity.values())]
			for identity in declared_keys
			if tuple(identity.values()) not in existing
		)
	removed = (
		[identity for identity in current_keys if tuple(identity.values()) not in requested]
		if strategy == "replace"
		else []
	)
	reordered = strategy == "replace" and current_keys != declared_keys
	if added or updated or removed or reordered:
		result.details = {"strategy": strategy, "add": added, "update": updated, "remove": removed}
		if reordered:
			result.details["order"] = declared_keys
	return result

from copy import copy, deepcopy
from typing import Any, ClassVar

import frappe
from frappe.model import get_permitted_fields

from frappe_provisioning.engine.comparison import MISSING, structured_diff
from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.json_values import dumps
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.child_tables import index_rows, reconcile, table_errors
from frappe_provisioning.handlers.document_fields import FIELD_TYPES, NUMBER_TYPES, field_errors, write_values
from frappe_provisioning.handlers.document_fields import normalize as normalize
from frappe_provisioning.handlers.schema import (
	FieldEffect,
	check_planned,
	permitted_fields,
	planning_meta,
	table_readable,
)

ATTRIBUTES = {"doctype", "identity", "fields", "tables"}


class DocumentState(dict):
	def __init__(self, values, doctype, name):
		super().__init__(values)
		self.target = (doctype, name)


class DocumentHandler(Handler):
	resource_type = "document"
	order = 100
	single: ClassVar[bool] = False
	admitted_doctypes: tuple[str, ...] | None = None
	identity_fields: ClassVar[tuple[str, ...]] = ("doctype", "identity")
	# Schema effects of dependency ancestors; set only on planning readers returned by `for_plan`.
	planning_effects: tuple = ()

	def __init__(self, *, admitted_doctypes=None):
		self.set_admitted_doctypes(admitted_doctypes)

	def for_plan(self, effects, *, cache=None):
		effects = tuple(effect for effect in effects if isinstance(effect, FieldEffect))
		if not effects:
			return self
		reader = copy(self)
		reader.planning_effects = effects
		reader.planning_metadata = {}
		reader.planning_cache = {} if cache is None else cache
		return reader

	def metadata(self, doctype):
		if not self.planning_effects:
			return frappe.get_meta(doctype)
		return planning_meta(
			doctype, self.planning_effects, self.planning_cache, metadata_cache=self.planning_metadata
		)

	def set_admitted_doctypes(self, admitted_doctypes):
		if admitted_doctypes is not None:
			validate_admission(admitted_doctypes)
		self.admitted_doctypes = None if admitted_doctypes is None else tuple(admitted_doctypes)

	def validate(self, spec: dict[str, Any]) -> list[str]:
		attributes = ATTRIBUTES if not self.single else ATTRIBUTES - {"identity"}
		errors = [f"unknown attribute '{name}'" for name in spec if name not in attributes]
		if not isinstance(spec.get("doctype"), str) or not spec["doctype"].strip():
			errors.append("'doctype' must be a non-empty string")
		identity = spec.get("identity", {})
		if not self.single:
			if not isinstance(identity, dict) or set(identity) not in ({"name"}, {"fields"}):
				errors.append("'identity' must contain exactly 'name' or 'fields'")
			elif "name" in identity:
				if not isinstance(identity["name"], str) or not identity["name"].strip():
					errors.append("'identity.name' must be a non-empty string")
			else:
				errors.extend(field_errors(identity["fields"], "identity.fields", identifiers=True))
		errors.extend(field_errors(spec.get("fields"), "fields"))
		errors.extend(table_errors(spec.get("tables", {})))
		if isinstance(spec.get("fields"), dict) and isinstance(spec.get("tables", {}), dict):
			errors.extend(
				f"field '{name}' cannot appear in both fields and tables"
				for name in spec["fields"].keys() & spec.get("tables", {}).keys()
			)
		if not errors:
			for name, value in identity.get("fields", {}).items():
				if name in spec["fields"] and structured_diff({name: value}, spec["fields"], [name]):
					errors.append(f"identity field '{name}' conflicts with fields")
		return errors

	def key(self, spec: dict[str, Any]) -> str:
		return dumps(
			[
				spec["doctype"],
				{
					key: dict(sorted(value.items())) if isinstance(value, dict) else value
					for key, value in sorted(spec["identity"].items())
				},
			]
		)

	def schema(self, spec):
		errors = self.validate(spec)
		if errors:
			raise ProvisioningError("; ".join(errors))
		allowed = self.admitted_doctypes
		if allowed is None:
			allowed = frappe.get_hooks("provisioning_document_doctypes") or []
		validate_admission(allowed)

		doctype = spec["doctype"]
		if doctype not in allowed:
			raise ProvisioningError(f"DocType '{doctype}' is not admitted by provisioning_document_doctypes")
		meta = self.metadata(doctype)
		if bool(meta.issingle) != self.single or meta.istable or meta.is_virtual:
			raise ProvisioningError(
				f"DocType '{doctype}' must be a stored {'Single' if self.single else 'non-Single parent'} DocType"
			)
		frappe.has_permission(doctype, "read", throw=True)
		permitted = permitted_fields(meta, get_permitted_fields(doctype, permission_type="read"))
		identifiers = spec.get("identity", {}).get("fields", {})
		check_planned(meta, [*spec["fields"], *spec.get("tables", {})], identifiers=identifiers)
		for name, value in {**identifiers, **spec["fields"]}.items():
			check_field(meta, name, permitted, identifiers=name in identifiers)
			if meta.get_field(name).fieldtype != "JSON":
				normalize(meta.get_field(name).fieldtype, value)
		for name, table in spec.get("tables", {}).items():
			df = check_field(
				meta, name, [name] if table_readable(meta, name) else [], types={"Table", "Table MultiSelect"}
			)
			child = self.metadata(df.options)
			if not child.istable or child.issingle or child.is_virtual:
				raise ProvisioningError(f"table '{doctype}.{name}' must reference a stored child DocType")
			readable = permitted_fields(
				child,
				get_permitted_fields(child.name, parenttype=doctype, permission_type="read"),
				parenttype=doctype,
			)
			check_planned(child, [field for row in table["rows"] for field in row], identifiers=table["key"])
			for key in table["key"]:
				check_field(child, key, readable, identifiers=True)
			for row in table["rows"]:
				for field, value in row.items():
					check_field(child, field, readable)
					if child.get_field(field).fieldtype != "JSON":
						normalize(child.get_field(field).fieldtype, value)
			self.check_table_keys(meta, name, table, table["rows"], stored=False)

		return meta

	def existing(self, spec):
		doctype = spec["doctype"]
		identity = spec["identity"]
		meta = self.metadata(doctype)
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
		meta = self.schema(spec)
		doc = self.existing(spec)
		if doc is None:
			return None
		stored_meta = frappe.get_meta(spec["doctype"])
		current = {name: doc.get(name) for name in self.scalar_fields(spec) if stored_meta.get_field(name)}
		if exact := stored_numbers(
			stored_meta,
			[name for name in self.scalar_fields(spec) if stored_meta.get_field(name)],
			{"name": doc.name},
		):
			current.update({name: value for name, value in exact[0].items() if name != "name"})
		for name, table in spec.get("tables", {}).items():
			current[name] = table_values(doc, name, table)
			self.check_table_keys(meta, name, table, current[name], stored=True)
		return DocumentState(current, spec["doctype"], doc.name)

	def resolved_identity(self, spec, current):
		return current.target if isinstance(current, DocumentState) else None

	def scalar_fields(self, spec):
		return [name for name in spec["fields"] if name not in spec.get("identity", {}).get("fields", {})]

	def compared_fields(self, spec):
		return [*self.scalar_fields(spec), *spec.get("tables", {})]

	def table_types(self, meta, name, table):
		child = self.metadata(meta.get_field(name).options)
		names = set(table["key"]) | {field for row in table["rows"] for field in row}
		return {field: child.get_field(field).fieldtype for field in names}

	def check_table_keys(self, meta, name, table, rows, *, stored):
		types = self.table_types(meta, name, table)
		try:
			index_rows(rows, table["key"], types, stored=stored)
		except ProvisioningError as error:
			raise ProvisioningError(f"table '{meta.name}.{name}': {error}") from error

	def table_changes(self, meta, name, table, current):
		try:
			return reconcile(table, current, self.table_types(meta, name, table))
		except ProvisioningError as error:
			raise ProvisioningError(f"table '{meta.name}.{name}': {error}") from error

	def compare(self, spec, current):
		meta = self.metadata(spec["doctype"])
		names = self.scalar_fields(spec)
		desired = {name: normalize(meta.get_field(name).fieldtype, spec["fields"][name]) for name in names}
		actual = {
			name: normalize(meta.get_field(name).fieldtype, current[name], stored=True)
			for name in names
			if name in current
		}
		differences = {
			name: (current.get(name, MISSING), spec["fields"][name])
			for name in structured_diff(desired, actual, names)
		}
		for name, table in spec.get("tables", {}).items():
			change = self.table_changes(meta, name, table, current.get(name, []))
			if change.changed:
				differences[name] = ({"keys": change.before_keys}, change)
		return differences

	def compare_missing(self, spec):
		meta = self.metadata(spec["doctype"])
		differences = {}
		for name, table in spec.get("tables", {}).items():
			change = self.table_changes(meta, name, table, [])
			if change.changed:
				differences[name] = (MISSING, change)
		return differences

	def apply_tables(self, doc, meta, spec, names):
		for name in names:
			table = spec["tables"][name]
			change = self.table_changes(meta, name, table, table_values(doc, name, table))
			existing = list(doc.get(name) or [])
			child = self.metadata(meta.get_field(name).options)
			rows = []
			for position, values in change.rows:
				if position is None:
					row = doc.append(name, write_values(child, values))
				else:
					row = existing[position]
					row.update(write_values(child, values))
				rows.append(row)
			doc.set(name, rows)
			for index, row in enumerate(rows, 1):
				row.idx = index

	def check_recovery(self, spec):
		self.schema({**spec, "fields": {}, "tables": {}})
		frappe.has_permission(spec["doctype"], "create", throw=True)

	def check_adoption(self, spec):
		meta = self.schema(spec)
		doc = self.existing(spec)
		if doc is None:
			raise ProvisioningError("cannot adopt a missing document")
		doc.check_permission("write")
		permitted = set(get_permitted_fields(spec["doctype"], permission_type="write"))
		if set(spec["fields"]) - permitted:
			raise frappe.PermissionError("no write permission for adopted fields")
		levels = meta.get_permlevel_access(permission_type="write")
		for name, table in spec.get("tables", {}).items():
			df = meta.get_field(name)
			if (df.permlevel or 0) not in levels:
				raise frappe.PermissionError("no write permission for adopted child table")
			fields = set(table["key"]) | {key for row in table["rows"] for key in row}
			allowed = set(
				get_permitted_fields(df.options, parenttype=spec["doctype"], permission_type="write")
			)
			if fields - allowed:
				raise frappe.PermissionError("no write permission for adopted child fields")

	def ownership_identity(self, spec):
		from frappe_provisioning.handlers.ownership import native_identity

		return native_identity(self, spec)

	def export(self, selector, *, fields, tables=None):
		from frappe_provisioning.handlers.exporting import document_export

		return document_export(self, selector, fields=fields, tables=tables or {})

	def create(self, spec):
		meta = self.schema(spec)
		if self.existing(spec) is not None:
			raise ProvisioningError(f"document appeared after planning: {self.key(spec)}")
		values = {**deepcopy(spec["fields"]), **spec.get("identity", {}).get("fields", {})}
		doc = frappe.get_doc({"doctype": spec["doctype"], **write_values(meta, values)})
		self.apply_tables(doc, meta, spec, spec.get("tables", {}))
		doc.insert(set_name=spec["identity"].get("name"))

	def update(self, spec, changes):
		meta = self.schema(spec)
		doc = self.existing(spec)
		if doc is None:
			raise ProvisioningError(f"document disappeared after planning: {self.key(spec)}")
		if set(changes) - set(self.compared_fields(spec)):
			raise ProvisioningError("updates must contain only declared non-identity fields")
		doc.check_permission("write")
		doc.update(
			write_values(meta, {name: value for name, value in changes.items() if name in spec["fields"]})
		)
		self.apply_tables(doc, meta, spec, [name for name in changes if name in spec.get("tables", {})])
		doc.save()


def check_field(meta, name, permitted, *, identifiers=False, types=FIELD_TYPES):
	df = meta.get_field(name)
	if not df or name.startswith("_") or df.fieldtype not in types or df.read_only or df.is_virtual:
		raise ProvisioningError(f"field '{meta.name}.{name}' is not a supported writable field")
	if name not in permitted:
		raise frappe.PermissionError(f"no read permission for field '{meta.name}.{name}'")
	if identifiers and df.fieldtype in {"JSON", "Text Editor", "Code"}:
		raise ProvisioningError(f"field '{meta.name}.{name}' cannot identify a document or child row")
	return df


def stored_numbers(meta, names, filters):
	"""Read already-authorized numeric values as text before driver float conversion."""
	names = [
		name for name in names if meta.get_field(name) and meta.get_field(name).fieldtype in NUMBER_TYPES
	]
	if not names:
		return []
	if meta.issingle:
		table = frappe.qb.DocType("Singles")
		query = (
			frappe.qb.from_(table)
			.select(table.field, table.value)
			.where((table.doctype == meta.name) & table.field.isin(names))
		)
		return [dict(query.run())]
	from frappe.query_builder.functions import Cast_

	table = frappe.qb.DocType(meta.name)
	query = frappe.qb.from_(table).select(
		table.name, *(Cast_(table[name], "varchar").as_(name) for name in names)
	)
	for name, value in filters.items():
		query = query.where(table[name] == value)
	return query.run(as_dict=True)


def table_values(doc, name, table):
	rows = doc.get(name) or []
	if not rows:
		return []
	fields = list(dict.fromkeys([*table["key"], *(field for row in table["rows"] for field in row)]))
	child = frappe.get_meta(doc.meta.get_field(name).options)
	exact = {
		row["name"]: row
		for row in stored_numbers(
			child,
			fields,
			{
				"parent": doc.name,
				"parenttype": doc.doctype,
				"parentfield": name,
			},
		)
	}
	return [{field: exact.get(row.name, {}).get(field, row.get(field)) for field in fields} for row in rows]


def validate_admission(allowed):
	if not isinstance(allowed, (list, tuple)) or any(
		not isinstance(name, str) or not name.strip() for name in allowed
	):
		raise ProvisioningError("'provisioning_document_doctypes' must be a list of DocType names")

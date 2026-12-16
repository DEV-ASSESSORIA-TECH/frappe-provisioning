"""Export round trips confined to disposable fixture DocTypes."""

from decimal import Decimal

import frappe

from frappe_provisioning.api import default_handlers, export_resources
from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.json_values import dumps, loads
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.planner import build_plan
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.tests.document_fixtures import create_schema, delete_schema

PARENT = "Provisioning Export Parent"
CHILD = "Provisioning Export Row"
SINGLE = "Provisioning Export Single"
SINGLE_CHILD = "Provisioning Export Single Row"
FIELD = "custom_export_note"


def selection():
	table = {
		"rows": {"strategy": "merge", "key": ["group_key", "code"], "fields": ["amount", "value", "payload"]}
	}
	return {
		"resources": [
			{
				"id": "field",
				"type": "custom_field",
				"selector": {"dt": PARENT, "fieldname": FIELD},
				"fields": ["fieldtype", "label"],
			},
			{
				"type": "property_setter",
				"depends_on": ["field"],
				"selector": {"doc_type": PARENT, "field_name": FIELD, "property": "bold"},
				"fields": ["value", "property_type"],
			},
			{
				"type": "document",
				"depends_on": ["field"],
				"selector": {"doctype": PARENT, "identity": {"fields": {"external_key": "portable"}}},
				"fields": ["note", FIELD],
				"tables": table,
			},
			{"type": "singleton", "selector": {"doctype": SINGLE}, "fields": ["note"], "tables": table},
		]
	}


def cleanup():
	frappe.set_user("Administrator")
	for kind, name in (("Property Setter", f"{PARENT}-{FIELD}-bold"), ("Custom Field", f"{PARENT}-{FIELD}")):
		if frappe.db.exists(kind, name):
			frappe.delete_doc(kind, name)
	frappe.db.commit()
	for parent, child in ((PARENT, CHILD), (SINGLE, SINGLE_CHILD)):
		if frappe.db.exists("DocType", parent):
			if frappe.get_meta(parent).issingle:
				frappe.db.delete("Singles", {"doctype": parent})
			else:
				for row in frappe.get_all(parent, fields=["name"]):
					frappe.delete_doc(parent, row.name)
			frappe.db.delete(child, {"parenttype": parent})
			delete_schema(parent, child)


def schema():
	for parent, child in ((PARENT, CHILD), (SINGLE, SINGLE_CHILD)):
		if frappe.db.table_exists(parent):
			frappe.db.delete(parent)
		if frappe.db.table_exists(child):
			frappe.db.delete(child)
		frappe.db.delete("Singles", {"doctype": parent})
	for parent, child, single in ((PARENT, CHILD, False), (SINGLE, SINGLE_CHILD, True)):
		create_schema(parent, child, single=single, module="Core")
		model = frappe.get_doc("DocType", parent)
		model.append(
			"fields", {"fieldname": "protected_value", "fieldtype": "Password", "label": "Protected value"}
		)
		model.append(
			"fields",
			{
				"fieldname": "restricted_value",
				"fieldtype": "Data",
				"permlevel": 1,
				"label": "Restricted value",
			},
		)
		model.save()
		frappe.db.commit()


def plan(manifest):
	handlers = default_handlers(admitted_doctypes=[PARENT, SINGLE])
	resources, errors = parse_manifest(manifest, "export", "export.json", handlers)
	if errors:
		raise AssertionError(errors)
	return build_plan(resources, handlers), handlers


def check_export(*, verify=None):
	"""Run in an already connected disposable site, including wheel-only installation."""
	try:
		schema()
		handlers = default_handlers()
		handlers["custom_field"].create(
			{"dt": PARENT, "fieldname": FIELD, "fieldtype": "Data", "label": "Export Note"}
		)
		handlers["property_setter"].create(
			{
				"doc_type": PARENT,
				"field_name": FIELD,
				"property": "bold",
				"value": 1,
				"property_type": "Check",
			}
		)
		row = {
			"group_key": "group",
			"code": "one",
			"value": 7,
			"amount": Decimal("1.23456789"),
			"payload": '{"nested":[1,true,null]}',
		}
		frappe.get_doc(
			{"doctype": PARENT, "external_key": "portable", "note": "source", FIELD: "custom", "rows": [row]}
		).insert()
		single = frappe.get_doc(SINGLE)
		single.note = "single source"
		single.append("rows", row)
		single.save()
		frappe.db.commit()
		requested = selection()
		exported = export_resources(requested, policy="managed")
		if exported != export_resources(requested, policy="managed"):
			raise AssertionError("export is not deterministic")
		if frappe.db.transaction_writes:
			raise AssertionError("export wrote site data")
		if loads(dumps(exported)) != exported:
			raise AssertionError("export lost decimal precision")
		values = exported["resources"][2]["spec"]["tables"]["rows"]["rows"][0]
		if values["payload"] != {"nested": [1, True, None]} or not isinstance(values["amount"], Decimal):
			raise AssertionError("export lost native JSON or exact numeric types")
		# Recreate the destination schema without the exported records or customization.
		cleanup()
		schema()
		target, handlers = plan(exported)
		if target.violations or len(target.writes) != 4:
			raise AssertionError("exported manifest did not plan against a clean destination")
		if verify is None:
			execute(target, handlers)
			frappe.db.commit()
		else:
			target = verify(exported, target, handlers)
		if target.unstable or plan(exported)[0].writes:
			raise AssertionError("export/apply/plan did not converge")
		doc = frappe.get_doc(PARENT, {"external_key": "portable"})
		doc.note = "user edit"
		doc.save()
		frappe.db.commit()
		default = {**exported, "policy": "default"}
		if plan(default)[0].writes:
			raise AssertionError("default did not preserve existing resources")
		validation = {**exported, "policy": "validate"}
		if not plan(validation)[0].violations:
			raise AssertionError("validate did not identify drift")
		frappe.set_user("Guest")
		for item in requested["resources"]:
			try:
				export_resources(
					{"resources": [{k: v for k, v in item.items() if k not in {"id", "depends_on"}}]},
					policy="managed",
				)
			except frappe.PermissionError:
				pass
			else:
				raise AssertionError("export bypassed native read permission")
		frappe.set_user("Administrator")
		for fields in (["owner"], ["api_secret"], ["locked"], ["protected_value"]):
			try:
				export_resources(
					{
						"resources": [
							{
								"type": "document",
								"selector": {
									"doctype": PARENT,
									"identity": {"fields": {"external_key": "portable"}},
								},
								"fields": fields,
							}
						]
					},
					policy="managed",
				)
			except ProvisioningError:
				pass
			else:
				raise AssertionError("export accepted a protected field")

		try:
			export_resources(
				{
					"resources": [
						{
							"type": "document",
							"selector": {"doctype": PARENT, "identity": {"name": "missing-export-record"}},
							"fields": [],
						}
					]
				},
				policy="managed",
			)
		except ProvisioningError:
			pass
		else:
			raise AssertionError("missing export record was accepted")
		record = frappe.get_doc(PARENT, {"external_key": "portable"})
		duplicate = {
			"resources": [
				{
					"type": "document",
					"selector": {"doctype": PARENT, "identity": {"fields": {"external_key": "portable"}}},
					"fields": [],
				},
				{
					"type": "document",
					"selector": {"doctype": PARENT, "identity": {"name": record.name}},
					"fields": [],
				},
			]
		}
		try:
			export_resources(duplicate, policy="managed")
		except ProvisioningError:
			pass
		else:
			raise AssertionError("duplicate physical target was exported")
		record.set("rows", [])
		record.save()
		empty_table = {
			"resources": [
				{
					"type": "document",
					"selector": {"doctype": PARENT, "identity": {"name": record.name}},
					"fields": [],
					"tables": {"rows": {"strategy": "merge", "key": ["code"], "fields": ["locked"]}},
				}
			]
		}
		try:
			export_resources(empty_table, policy="managed")
		except ProvisioningError:
			pass
		else:
			raise AssertionError("empty table bypassed field validation")
		reader = "provisioning-export-reader@example.com"
		created_user = not frappe.db.exists("User", reader)
		try:
			if created_user:
				frappe.get_doc(
					{
						"doctype": "User",
						"email": reader,
						"first_name": "Export reader",
						"send_welcome_email": 0,
						"roles": [{"role": "System Manager"}],
					}
				).insert()
			frappe.set_user(reader)
			try:
				export_resources(
					{
						"resources": [
							{
								"type": "document",
								"selector": {"doctype": PARENT, "identity": {"name": record.name}},
								"fields": ["restricted_value"],
							}
						]
					},
					policy="managed",
				)
			except frappe.PermissionError:
				pass
			else:
				raise AssertionError("export bypassed field permission")
			frappe.set_user("Administrator")
			model = frappe.get_doc("DocType", PARENT)
			model.permissions[0].if_owner = 1
			model.save()
			frappe.clear_cache(doctype=PARENT)
			frappe.set_user(reader)
			try:
				export_resources(
					{
						"resources": [
							{
								"type": "document",
								"selector": {"doctype": PARENT, "identity": {"name": record.name}},
								"fields": [],
							}
						]
					},
					policy="managed",
				)
			except frappe.PermissionError:
				pass
			else:
				raise AssertionError("inaccessible existing record appeared missing or readable")
		finally:
			frappe.set_user("Administrator")
			if created_user:
				frappe.delete_doc("User", reader)
		return exported
	finally:
		cleanup()

from unittest.mock import patch

import frappe

from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.planner import build_plan
from frappe_provisioning.tests.test_child_tables import table


def create_schema(parent, child, *, single=False, module="Provisioning"):
	row = frappe.get_doc(
		{
			"doctype": "DocType",
			"name": child,
			"module": module,
			"custom": 1,
			"istable": 1,
			"fields": [
				{"fieldname": "code", "fieldtype": "Data", "reqd": 1},
				{"fieldname": "group_key", "fieldtype": "Data"},
				{"fieldname": "value", "fieldtype": "Int"},
				{"fieldname": "amount", "fieldtype": "Currency"},
				{"fieldname": "payload", "fieldtype": "JSON"},
				{"fieldname": "preserved", "fieldtype": "Data"},
				{"fieldname": "user", "fieldtype": "Link", "options": "User"},
				{"fieldname": "status", "fieldtype": "Select", "options": "Open\nClosed"},
				{"fieldname": "locked", "fieldtype": "Data", "read_only": 1},
				{"fieldname": "restricted", "fieldtype": "Data", "permlevel": 1},
			],
		}
	)
	doc = frappe.get_doc(
		{
			"doctype": "DocType",
			"name": parent,
			"module": module,
			"custom": 1,
			"issingle": int(single),
			"fields": [
				{"fieldname": "external_key", "fieldtype": "Data", "unique": int(not single)},
				{"fieldname": "note", "fieldtype": "Data"},
				{"fieldname": "enabled", "fieldtype": "Check", "default": "1"},
				{"fieldname": "rows", "fieldtype": "Table", "options": child},
				{"fieldname": "other_rows", "fieldtype": "Table", "options": child},
				{"fieldname": "choices", "fieldtype": "Table MultiSelect", "options": "Has Role"},
				{"fieldname": "locked_rows", "fieldtype": "Table", "options": child, "read_only": 1},
				{"fieldname": "restricted_rows", "fieldtype": "Table", "options": child, "permlevel": 1},
			],
			"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1}],
		}
	)
	if single:
		for fieldname, fieldtype in (
			("large_number", "Int"),
			("duration", "Duration"),
			("rating", "Rating"),
		):
			doc.append(
				"fields",
				{
					"fieldname": fieldname,
					"fieldtype": fieldtype,
					"length": 20 if fieldname == "large_number" else 0,
				},
			)
	for model in (row, doc):
		for df in model.fields:
			df.label = df.fieldname.replace("_", " ").title()
		model.insert()
	frappe.db.commit()


def delete_schema(parent, child):
	frappe.set_user("Administrator")
	for name in (parent, child):
		frappe.delete_doc("DocType", name, force=True)
	frappe.db.commit()


class ResourceTests:
	def setup_resource(self, parent, child, handler):
		self.parent, self.child, self.handler = parent, child, handler
		self.handlers = {handler.resource_type: handler}
		self.addCleanup(frappe.db.rollback)
		original = frappe.get_hooks
		self.enterContext(
			patch(
				"frappe.get_hooks",
				side_effect=lambda hook=None, *args, **kwargs: [parent, "Role", "System Settings"]
				if hook == "provisioning_document_doctypes"
				else original(hook, *args, **kwargs),
			)
		)

	def spec(self, rows=None, strategy="merge", *, fields=None, key=None, table_name="rows"):
		spec = {"doctype": self.parent, "fields": fields or {}}
		if not self.handler.single:
			spec["identity"] = {"fields": {"external_key": "test"}}
		if rows is not None:
			spec["tables"] = {table_name: table(strategy, rows, key)}
		return spec

	def plan_spec(self, spec, policy="managed"):
		resources, errors = parse_manifest(
			{"policy": policy, "resources": [{"type": self.handler.resource_type, "spec": spec}]},
			"app",
			"test.json",
			self.handlers,
		)
		self.assertEqual(errors, [])
		return build_plan(resources, self.handlers)

	def apply_spec(self, spec, policy="managed"):
		plan = self.plan_spec(spec, policy)
		execute(plan, self.handlers)
		return plan

	def doc(self):
		return (
			frappe.get_doc(self.parent)
			if self.handler.single
			else frappe.get_doc(self.parent, {"external_key": "test"})
		)

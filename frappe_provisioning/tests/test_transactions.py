from types import SimpleNamespace
from unittest.mock import patch

import frappe
from click.testing import CliRunner

from frappe_provisioning.commands import provisioning
from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.planner import build_plan
from frappe_provisioning.engine.resource import Resource, Source
from frappe_provisioning.handlers.custom_field import CustomFieldHandler
from frappe_provisioning.tests.integration import IntegrationTestCase
from frappe_provisioning.tests.utils import MemoryHandler


class TestTransactions(IntegrationTestCase):
	def test_cli_rolls_back_orm_insert_after_handler_failure(self):
		doc = frappe.get_doc({"doctype": "ToDo", "description": "Provisioning rollback test"})

		class FailingHandler(MemoryHandler):
			def create(self, spec):
				doc.insert()
				raise RuntimeError("save failed")

		handler = FailingHandler()
		resource = Resource("memory", "managed", {"name": "test"}, Source("app", "test.json", 0), "test")
		plan = build_plan([resource], {"memory": handler})
		with (
			patch("frappe_provisioning.commands.frappe.init"),
			patch("frappe_provisioning.commands.frappe.connect"),
			patch("frappe_provisioning.commands.frappe.destroy"),
			patch(
				"frappe_provisioning.commands.Provisioner.from_apps",
				return_value=SimpleNamespace(
					last_plan=plan, apply=lambda: execute(plan, {"memory": handler})
				),
			),
		):
			result = CliRunner().invoke(
				provisioning, ["apply"], obj=frappe._dict(sites=["disposable_test"], profile=False)
			)
		self.assertNotEqual(result.exit_code, 0)
		self.assertIsInstance(result.exception, RuntimeError)
		self.assertIsNotNone(doc.name)
		self.assertFalse(frappe.db.exists("ToDo", doc.name))

	def test_schema_change_survives_failed_apply(self):
		spec = {
			"dt": "ToDo",
			"fieldname": "provisioning_test_ddl",
			"fieldtype": "Data",
			"label": "DDL test",
		}
		handler = CustomFieldHandler()
		resource = Resource("custom_field", "managed", spec, Source("app", "test.json", 0), handler.key(spec))
		name = handler.key(spec)
		try:
			plan = build_plan([resource], {"custom_field": handler})
			with patch(
				"frappe_provisioning.engine.executor.plan_resource", side_effect=RuntimeError("check failed")
			):
				with self.assertRaisesRegex(RuntimeError, "check failed"):
					execute(plan, {"custom_field": handler})
			frappe.db.rollback()
			self.assertTrue(frappe.db.has_column("ToDo", spec["fieldname"]))
			self.assertTrue(frappe.db.exists("Custom Field", name))
		finally:
			frappe.delete_doc("Custom Field", name, force=True, ignore_missing=True)
			frappe.db.commit()

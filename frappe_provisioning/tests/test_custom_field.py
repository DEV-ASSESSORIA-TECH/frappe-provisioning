import frappe

from frappe_provisioning.engine import policies
from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.planner import build_plan
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.custom_field import CustomFieldHandler
from frappe_provisioning.tests.integration import IntegrationTestCase

FIELDNAME = "provisioning_test_note"
SECOND_FIELDNAME = "provisioning_test_second"


def field_spec(**attributes):
	return {"dt": "ToDo", "fieldname": FIELDNAME, "fieldtype": "Data", "label": "Note", **attributes}


class TestCustomFieldHandler(IntegrationTestCase):
	def setUp(self):
		self.handler = CustomFieldHandler()
		self.handlers = {"custom_field": self.handler}

	def tearDown(self):
		# Creating a custom field alters the table, which commits on MariaDB: the deletion must commit too.
		for fieldname in (FIELDNAME, SECOND_FIELDNAME):
			frappe.delete_doc("Custom Field", f"ToDo-{fieldname}", force=True, ignore_missing=True)
		frappe.db.commit()

	def parse(self, spec, policy="managed"):
		resources, errors = parse_manifest(
			{"resources": [{"type": "custom_field", "policy": policy, "spec": spec}]},
			"app",
			"manifests/test.json",
			self.handlers,
		)
		return resources, errors

	def apply(self, spec, policy="managed"):
		return self.apply_all([spec], policy)

	def apply_all(self, specs, policy="managed"):
		resources, errors = parse_manifest(
			{"resources": [{"type": "custom_field", "policy": policy, "spec": spec} for spec in specs]},
			"app",
			"manifests/test.json",
			self.handlers,
		)
		self.assertEqual(errors, [])
		plan = build_plan(resources, self.handlers)
		execute(plan, self.handlers)
		return plan

	def test_create_update_and_idempotence(self):
		plan = self.apply(field_spec())
		self.assertEqual(plan.changes[0].action, policies.CREATE)
		field = frappe.get_doc("Custom Field", f"ToDo-{FIELDNAME}")
		self.assertEqual(field.label, "Note")
		self.assertEqual(field.is_system_generated, 1)
		self.assertTrue(frappe.get_meta("ToDo").has_field(FIELDNAME))

		plan = self.apply(field_spec(label="Internal Note", hidden=1))
		self.assertEqual(plan.changes[0].action, policies.UPDATE)
		self.assertEqual(set(plan.changes[0].differences), {"label", "hidden"})
		field.reload()
		self.assertEqual((field.label, field.hidden), ("Internal Note", 1))

		plan = self.apply(field_spec(label="Internal Note", hidden=1))
		self.assertEqual(plan.changes[0].action, policies.UNCHANGED)

	def test_undeclared_attributes_survive_update(self):
		self.apply(field_spec(hidden=1))
		self.apply(field_spec(label="Updated"))
		field = frappe.get_doc("Custom Field", f"ToDo-{FIELDNAME}")
		self.assertEqual(field.label, "Updated")
		self.assertEqual(field.hidden, 1)

	def test_several_fields_on_one_doctype(self):
		plan = self.apply_all(
			[field_spec(), field_spec(fieldname=SECOND_FIELDNAME, label="Second", insert_after=FIELDNAME)]
		)
		self.assertEqual(plan.unstable, [])
		for fieldname in (FIELDNAME, SECOND_FIELDNAME):
			self.assertTrue(frappe.db.has_column("ToDo", fieldname))
			self.assertTrue(frappe.get_meta("ToDo").has_field(fieldname))

	def test_value_changed_on_save_is_unstable(self):
		# Frappe turns `translatable` off for field types that cannot be translated.
		plan = self.apply(field_spec(fieldtype="Int", translatable=1))
		self.assertEqual([change.resource.key for change in plan.unstable], [f"ToDo-{FIELDNAME}"])

	def test_default_policy_keeps_site_changes(self):
		self.apply(field_spec(), "default")
		frappe.db.set_value("Custom Field", f"ToDo-{FIELDNAME}", "label", "Changed on site")
		plan = self.apply(field_spec(), "default")
		self.assertEqual(plan.changes[0].action, policies.UNCHANGED)
		self.assertEqual(frappe.db.get_value("Custom Field", f"ToDo-{FIELDNAME}", "label"), "Changed on site")

	def test_validate_policy_reports_missing_field(self):
		resources, _ = self.parse(field_spec(), "validate")
		plan = build_plan(resources, self.handlers)
		self.assertEqual(plan.changes[0].action, policies.VIOLATION)

	def test_standard_field_cannot_be_managed(self):
		resources, errors = self.parse({"dt": "ToDo", "fieldname": "description", "label": "X"})
		self.assertEqual(errors, [])
		with self.assertRaises(ProvisioningError):
			build_plan(resources, self.handlers)

	def test_invalid_specs(self):
		_, errors = self.parse({"dt": "No Such DocType", "fieldname": "x"})
		self.assertIn("app:manifests/test.json#0: DocType 'No Such DocType' does not exist", errors)

		_, errors = self.parse(field_spec(fieldname="Upper"))
		self.assertIn("app:manifests/test.json#0: fieldname 'Upper' must be lowercase", errors)

		_, errors = self.parse(field_spec(colour="red", name="x"))
		self.assertIn("app:manifests/test.json#0: unknown attribute 'colour'", errors)
		self.assertIn("app:manifests/test.json#0: unknown attribute 'name'", errors)

		_, errors = self.parse(field_spec(options=["a", "b"]))
		self.assertIn(
			"app:manifests/test.json#0: attribute 'options' must be a string, number, boolean or null", errors
		)

		_, errors = self.parse({"dt": "ToDo"})
		self.assertEqual(errors, ["app:manifests/test.json#0: missing required attribute 'fieldname'"])

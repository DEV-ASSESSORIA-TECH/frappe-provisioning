import frappe

from frappe_provisioning.engine import policies
from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.planner import build_plan
from frappe_provisioning.handlers.property_setter import PropertySetterHandler
from frappe_provisioning.tests.integration import IntegrationTestCase

FIELD_SETTER = {"doc_type": "ToDo", "field_name": "description", "property": "bold", "value": 1}
DOCTYPE_SETTER = {"doc_type": "ToDo", "property": "max_attachments", "value": 7}


class TestPropertySetterHandler(IntegrationTestCase):
	def setUp(self):
		self.handlers = {"property_setter": PropertySetterHandler()}

	def tearDown(self):
		for name in ("ToDo-description-bold", "ToDo-main-max_attachments"):
			frappe.delete_doc("Property Setter", name, force=True, ignore_missing=True)
		frappe.clear_cache(doctype="ToDo")

	def parse(self, spec, policy="managed"):
		return parse_manifest(
			{"resources": [{"type": "property_setter", "policy": policy, "spec": spec}]},
			"app",
			"manifests/test.json",
			self.handlers,
		)

	def apply(self, spec, policy="managed"):
		resources, errors = self.parse(spec, policy)
		self.assertEqual(errors, [])
		plan = build_plan(resources, self.handlers)
		execute(plan, self.handlers)
		return plan

	def test_field_property(self):
		plan = self.apply(FIELD_SETTER)
		self.assertEqual(plan.changes[0].action, policies.CREATE)
		self.assertEqual(plan.changes[0].resource.key, "ToDo-description-bold")
		setter = frappe.get_doc("Property Setter", "ToDo-description-bold")
		self.assertEqual((setter.doctype_or_field, setter.property_type), ("DocField", "Check"))
		self.assertEqual(frappe.get_meta("ToDo", cached=False).get_field("description").bold, 1)

		plan = self.apply(FIELD_SETTER)
		self.assertEqual(plan.changes[0].action, policies.UNCHANGED)

		plan = self.apply({**FIELD_SETTER, "value": 0})
		self.assertEqual(plan.changes[0].differences, {"value": ("1", 0)})
		self.assertEqual(frappe.db.get_value("Property Setter", "ToDo-description-bold", "value"), "0")

	def test_doctype_property(self):
		plan = self.apply(DOCTYPE_SETTER)
		self.assertEqual(plan.changes[0].resource.key, "ToDo-main-max_attachments")
		setter = frappe.get_doc("Property Setter", "ToDo-main-max_attachments")
		self.assertEqual((setter.doctype_or_field, setter.property_type), ("DocType", "Int"))
		self.assertEqual(frappe.get_meta("ToDo", cached=False).max_attachments, 7)
		self.assertEqual(self.apply(DOCTYPE_SETTER).changes[0].action, policies.UNCHANGED)

	def test_existing_setter_without_doctype_or_field(self):
		self.apply(FIELD_SETTER)
		frappe.db.set_value("Property Setter", "ToDo-description-bold", "doctype_or_field", "")
		plan = self.apply(FIELD_SETTER)
		self.assertEqual(plan.changes[0].action, policies.UNCHANGED)

	def test_invalid_specs(self):
		_, errors = self.parse({"doc_type": "ToDo", "property": "bold"})
		self.assertEqual(errors, ["app:manifests/test.json#0: missing required attribute 'value'"])

		_, errors = self.parse({**FIELD_SETTER, "property": "no_such_property"})
		self.assertEqual(
			errors, ["app:manifests/test.json#0: 'no_such_property' is not a property of DocField"]
		)

		_, errors = self.parse({**DOCTYPE_SETTER, "row_name": "x"})
		self.assertEqual(errors, ["app:manifests/test.json#0: unknown attribute 'row_name'"])

		_, errors = self.parse({**DOCTYPE_SETTER, "doc_type": "No Such DocType"})
		self.assertEqual(errors, ["app:manifests/test.json#0: DocType 'No Such DocType' does not exist"])

	def test_null_and_empty_property_types_are_unspecified_and_idempotent(self):
		for value in (None, ""):
			with self.subTest(value=value):
				spec = {**FIELD_SETTER, "property_type": value}
				self.assertEqual(self.apply(spec).unstable, [])
				self.assertEqual(self.apply(spec).writes, [])
				setter = frappe.get_doc("Property Setter", "ToDo-description-bold")
				self.assertEqual(setter.property_type, "Check")
				self.assertEqual(self.apply(spec, "validate").violations, [])
				frappe.delete_doc("Property Setter", setter.name)

	def test_non_string_property_type_is_rejected(self):
		for value in (0, 1, False, " "):
			with self.subTest(value=value):
				_, errors = self.parse({**FIELD_SETTER, "property_type": value})
				self.assertTrue(errors)

	def test_explicit_type_cannot_bypass_property_validation(self):
		_, errors = self.parse({**FIELD_SETTER, "property": "property_typo", "property_type": "Check"})
		self.assertTrue(errors)
		self.assertIn("not a property", errors[0])

	def test_missing_target_is_rejected_before_plan_or_write(self):
		from frappe_provisioning.engine.resource import ProvisioningError

		spec = {**FIELD_SETTER, "field_name": "field_typo"}
		resources, errors = self.parse(spec)
		self.assertEqual(errors, [])
		with self.assertRaisesRegex(ProvisioningError, "field_typo.*does not exist"):
			build_plan(resources, self.handlers)
		for operation in (
			lambda: self.handlers["property_setter"].create(spec),
			lambda: self.handlers["property_setter"].update(spec, {"value": 0}),
		):
			with self.assertRaisesRegex(ProvisioningError, "field_typo.*does not exist"):
				operation()
		self.assertFalse(frappe.db.exists("Property Setter", "ToDo-field_typo-bold"))

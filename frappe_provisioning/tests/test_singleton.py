from unittest import TestCase
from unittest.mock import patch

import frappe

from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import find_duplicates, parse_manifest
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.document import DocumentHandler
from frappe_provisioning.handlers.singleton import SingletonHandler
from frappe_provisioning.tests.document_fixtures import ResourceTests, create_schema, delete_schema
from frappe_provisioning.tests.integration import IntegrationTestCase

SINGLE = "Provisioning Table Test Settings"
SINGLE_CHILD = "Provisioning Single Test Row"


class TestSingletonContract(TestCase):
	def test_identity_is_implicit_and_manifests_are_validated_without_a_site(self):
		handler = SingletonHandler()
		spec = {"doctype": "System Settings", "fields": {"language": "en"}}
		self.assertEqual(handler.validate(spec), [])
		self.assertEqual(handler.key(spec), "System Settings")
		for invalid in ({**spec, "identity": {"name": "x"}}, {**spec, "name": "x"}, {"fields": {}}):
			with self.subTest(invalid=invalid):
				self.assertTrue(handler.validate(invalid))
		with self.assertRaises(ProvisioningError):
			handler.create(spec)
		resources, errors = parse_manifest(
			{"policy": "managed", "resources": [{"type": "singleton", "spec": spec}] * 2},
			"app",
			"test.json",
			{"singleton": handler},
		)
		self.assertEqual(errors, [])
		self.assertEqual(len(find_duplicates(resources)), 1)


class TestSingleton(ResourceTests, IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		create_schema(SINGLE, SINGLE_CHILD, single=True)

	@classmethod
	def tearDownClass(cls):
		try:
			delete_schema(SINGLE, SINGLE_CHILD)
		finally:
			super().tearDownClass()

	def setUp(self):
		self.setup_resource(SINGLE, SINGLE_CHILD, SingletonHandler())

	def test_empty_storage_is_logically_existing_and_plan_is_read_only(self):
		self.assertFalse(frappe.db.get_singles_dict(SINGLE))
		spec = self.spec(fields={"note": "configured"})
		plan = self.plan_spec(spec)
		self.assertEqual(plan.changes[0].action, "update")
		self.assertFalse(frappe.db.get_singles_dict(SINGLE))
		self.assertEqual(self.apply_spec(spec).unstable, [])
		self.assertEqual(self.doc().note, "configured")
		self.assertEqual(self.apply_spec(spec).writes, [])

	def test_default_preserves_and_validate_checks_without_initializing_storage(self):
		spec = self.spec(fields={"note": "configured"})
		self.assertEqual(self.apply_spec(spec, "default").writes, [])
		self.assertFalse(frappe.db.get_singles_dict(SINGLE))
		plan = self.plan_spec(spec, "validate")
		self.assertEqual(len(plan.violations), 1)
		self.assertTrue(plan.changes[0].exists)
		with self.assertRaises(ProvisioningError):
			execute(plan, self.handlers)
		self.assertFalse(frappe.db.get_singles_dict(SINGLE))

	def test_partial_fields_and_all_child_strategies_are_shared(self):
		self.apply_spec(
			self.spec(
				[{"code": "b", "value": 1, "preserved": "keep"}, {"code": "a"}], fields={"note": "keep"}
			)
		)
		names = {row.code: row.name for row in self.doc().rows}
		self.apply_spec(self.spec([{"code": "a", "value": 2}, {"code": "c"}]))
		self.assertEqual([r.code for r in self.doc().rows], ["b", "a", "c"])
		self.apply_spec(self.spec([{"code": "a", "value": 9}, {"code": "d"}], "append"))
		self.assertEqual(self.doc().rows[1].value, 2)
		spec = self.spec([{"code": "a"}, {"code": "b"}], "replace")
		self.assertEqual(self.apply_spec(spec).unstable, [])
		doc = self.doc()
		self.assertEqual(doc.note, "keep")
		self.assertEqual([r.name for r in doc.rows], [names["a"], names["b"]])
		self.assertEqual(doc.rows[1].preserved, "keep")
		self.assertEqual(self.apply_spec(spec).writes, [])

	def test_wrong_type_and_admission_fail(self):
		for doctype in ("Role", "ToDo"):
			with self.subTest(doctype=doctype), self.assertRaises(ProvisioningError):
				self.plan_spec({**self.spec(), "doctype": doctype})
		with self.assertRaises(ProvisioningError):
			DocumentHandler().read({"doctype": SINGLE, "identity": {"name": SINGLE}, "fields": {}})

	def test_read_and_write_permissions_are_native(self):
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				self.plan_spec(self.spec(fields={"note": "secret"}))
		finally:
			frappe.set_user("Administrator")
		original = frappe.permissions.has_permission
		with patch(
			"frappe.permissions.has_permission",
			side_effect=lambda dt, ptype="read", *a, **kw: False
			if dt == SINGLE and ptype == "write"
			else original(dt, ptype, *a, **kw),
		):
			with self.assertRaises(frappe.PermissionError):
				self.apply_spec(self.spec(fields={"note": "write"}))

	def test_single_and_child_writes_roll_back_together(self):
		self.apply_spec(self.spec([{"code": "a", "value": 1}], fields={"note": "original"}))
		frappe.db.savepoint("single_rollback")
		self.apply_spec(self.spec([{"code": "b"}], "replace", fields={"note": "changed"}))
		frappe.db.rollback(save_point="single_rollback")
		doc = self.doc()
		self.assertEqual(doc.note, "original")
		self.assertEqual([(r.code, r.value) for r in doc.rows], [("a", 1)])

	def test_numeric_storage_strings_round_trip_without_loosening_manifest_types(self):
		spec = self.spec(fields={"large_number": 7, "duration": 3.5, "rating": 0.4})
		self.assertEqual(self.apply_spec(spec).unstable, [])
		self.assertEqual(self.apply_spec(spec).writes, [])
		self.assertEqual(self.plan_spec(spec, "validate").violations, [])

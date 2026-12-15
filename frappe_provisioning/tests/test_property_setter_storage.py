"""Storage Property Setters alter real tables; each test uses a disposable DocType it commits and drops."""

from unittest.mock import patch

import frappe

from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.planner import build_plan
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers import property_setter
from frappe_provisioning.handlers.property_setter import PropertySetterHandler
from frappe_provisioning.tests.integration import IntegrationTestCase

DOCTYPE = "Provisioning Storage Test"
TABLE = f"tab{DOCTYPE}"


class TestPropertySetterStorage(IntegrationTestCase):
	def setUp(self):
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": DOCTYPE,
				"module": "Provisioning",
				"custom": 1,
				"fields": [
					{"fieldname": fieldname, "fieldtype": fieldtype, "label": fieldname.title()}
					for fieldname, fieldtype in (("code", "Data"), ("note", "Data"), ("body", "Small Text"))
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1}],
			}
		).insert()
		frappe.db.commit()
		self.handlers = {"property_setter": PropertySetterHandler()}

	def tearDown(self):
		frappe.db.rollback()
		for name in frappe.get_all("Property Setter", filters={"doc_type": DOCTYPE}, pluck="name"):
			frappe.delete_doc("Property Setter", name, force=True)
		frappe.delete_doc("DocType", DOCTYPE, force=True)
		frappe.db.commit()

	def plan(self, *specs):
		resources, errors = parse_manifest(
			{
				"policy": "managed",
				"resources": [{"type": "property_setter", "spec": spec} for spec in specs],
			},
			"app",
			"storage.json",
			self.handlers,
		)
		self.assertEqual(errors, [])
		return build_plan(resources, self.handlers)

	def apply(self, *specs):
		plan = self.plan(*specs)
		execute(plan, self.handlers)
		self.assertEqual(plan.unstable, [])
		self.assertEqual(self.plan(*specs).writes, [])
		return plan

	def setter(self, field_name, property, value):
		return {"doc_type": DOCTYPE, "field_name": field_name, "property": property, "value": value}

	def test_length_alters_the_column(self):
		self.assertEqual(frappe.db.get_column_type(DOCTYPE, "note"), "varchar(140)")
		# Frappe widens varchar columns shorter than 64 characters; 80 is stored as declared.
		self.apply(self.setter("note", "length", 80))
		self.assertEqual(frappe.db.get_column_type(DOCTYPE, "note"), "varchar(80)")

	def test_unique_and_search_index_create_indexes(self):
		self.assertIsNone(frappe.db.get_column_index(TABLE, "code", unique=True))
		self.assertIsNone(frappe.db.get_column_index(TABLE, "note", unique=False))
		self.apply(self.setter("code", "unique", 1), self.setter("note", "search_index", 1))
		self.assertIsNotNone(frappe.db.get_column_index(TABLE, "code", unique=True))
		self.assertIsNotNone(frappe.db.get_column_index(TABLE, "note", unique=False))

	def test_allowed_field_type_change_alters_the_column(self):
		self.apply(self.setter("note", "fieldtype", "Small Text"))
		self.assertEqual(frappe.db.get_column_type(DOCTYPE, "note"), "text")

	def test_forbidden_field_type_change_fails_while_planning(self):
		with self.assertRaisesRegex(ProvisioningError, "cannot be changed from Data to Int"):
			self.plan(self.setter("note", "fieldtype", "Int"))
		self.assertEqual(frappe.db.get_column_type(DOCTYPE, "note"), "varchar(140)")

	def test_narrower_column_with_longer_values_fails_before_any_write(self):
		doc = frappe.get_doc({"doctype": DOCTYPE, "note": "x" * 60}).insert()
		for spec in (self.setter("note", "length", 50), self.setter("body", "fieldtype", "Data")):
			with self.subTest(spec=spec):
				if spec["property"] == "fieldtype":
					frappe.db.set_value(DOCTYPE, doc.name, "body", "y" * 200)
				with self.assertRaisesRegex(ProvisioningError, f"longer than .* characters: {doc.name}"):
					self.plan(spec)
		self.assertFalse(frappe.db.exists("Property Setter", {"doc_type": DOCTYPE}))
		self.assertEqual(frappe.db.get_column_type(DOCTYPE, "note"), "varchar(140)")

	def test_narrower_column_is_checked_again_before_the_batch(self):
		plan = self.plan(self.setter("note", "length", 50))
		doc = frappe.get_doc({"doctype": DOCTYPE, "note": "x" * 60}).insert()
		with (
			patch.object(frappe.db, "updatedb") as alteration,
			self.assertRaisesRegex(ProvisioningError, f"longer than 50 characters: {doc.name}"),
		):
			execute(plan, self.handlers)
		alteration.assert_not_called()
		self.assertFalse(frappe.db.exists("Property Setter", {"doc_type": DOCTYPE}))

	def test_properties_outside_storage_do_not_alter_tables(self):
		with patch.object(frappe.db, "updatedb") as alteration:
			self.apply(
				self.setter("note", "bold", 1),
				{"doc_type": DOCTYPE, "property": "max_attachments", "value": 3},
			)
		alteration.assert_not_called()

	def test_unchanged_effective_storage_does_not_alter_tables(self):
		with patch.object(frappe.db, "updatedb") as alteration:
			self.apply(self.setter("note", "fieldtype", "Data"))
		alteration.assert_not_called()

	def test_doctype_setter_that_frappe_would_use_to_delete_others_is_refused(self):
		self.apply(self.setter("note", "description", "field help"))
		doctype_setter = {"doc_type": DOCTYPE, "property": "description", "value": "doctype help"}
		with patch.object(property_setter, "native_deletion_is_scoped", return_value=False):
			with self.assertRaisesRegex(
				ProvisioningError, f"would make Frappe delete.*{DOCTYPE}-note-description"
			):
				self.plan(doctype_setter)
		with patch.object(property_setter, "native_deletion_is_scoped", return_value=True):
			self.assertEqual([change.action for change in self.plan(doctype_setter).changes], ["create"])
		self.assertTrue(frappe.db.exists("Property Setter", f"{DOCTYPE}-note-description"))

	def test_native_property_setter_deletion_matches_detection(self):
		self.apply(self.setter("note", "description", "field help"))
		doctype_setter = {"doc_type": DOCTYPE, "property": "description", "value": "doctype help"}
		if not property_setter.native_deletion_is_scoped():
			with self.assertRaisesRegex(ProvisioningError, "would make Frappe delete"):
				self.plan(doctype_setter)
			return
		self.apply(doctype_setter)
		self.assertTrue(frappe.db.exists("Property Setter", f"{DOCTYPE}-note-description"))
		self.assertTrue(frappe.db.exists("Property Setter", f"{DOCTYPE}-main-description"))

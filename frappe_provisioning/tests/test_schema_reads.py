from unittest import TestCase
from unittest.mock import Mock, patch

import frappe

from frappe_provisioning.handlers.custom_field import CustomFieldHandler
from frappe_provisioning.handlers.property_setter import PropertySetterHandler
from frappe_provisioning.handlers.schema_reads import read_record


class TestSchemaReadPermissions(TestCase):
	def test_doctype_denial_precedes_lookup_even_for_missing_records(self):
		cases = [
			(CustomFieldHandler(), {"dt": "ToDo", "fieldname": "test_note"}),
			(PropertySetterHandler(), {"doc_type": "ToDo", "property": "max_attachments", "value": 2}),
		]
		for handler, spec in cases:
			with (
				self.subTest(kind=handler.resource_type),
				patch("frappe.has_permission", side_effect=frappe.PermissionError),
				patch("frappe.db.get_value") as lookup,
			):
				with self.assertRaises(frappe.PermissionError):
					handler.read(spec)
				lookup.assert_not_called()

	def test_record_denial_precedes_values(self):
		doc = Mock()
		doc.check_permission.side_effect = frappe.PermissionError
		with patch("frappe.has_permission"), patch("frappe.get_doc", return_value=doc):
			with self.assertRaises(frappe.PermissionError):
				read_record("Custom Field", "test", ["label"])
		doc.get.assert_not_called()

	def test_field_denial_precedes_values(self):
		doc = Mock()
		with (
			patch("frappe.has_permission"),
			patch("frappe.get_doc", return_value=doc),
			patch("frappe_provisioning.handlers.schema_reads.get_permitted_fields", return_value=[]),
		):
			with self.assertRaises(frappe.PermissionError):
				read_record("Property Setter", "test", ["property_type"])
		doc.get.assert_not_called()

	def test_authorized_values_are_read_without_permission_bypass(self):
		doc = Mock()
		doc.get.side_effect = {"label": "allowed"}.get
		with (
			patch("frappe.has_permission") as permission,
			patch("frappe.get_doc", return_value=doc),
			patch("frappe_provisioning.handlers.schema_reads.get_permitted_fields", return_value=["label"]),
		):
			self.assertEqual(read_record("Custom Field", "test", ["label"]), {"label": "allowed"})
		permission.assert_called_once_with("Custom Field", "read", throw=True)
		doc.check_permission.assert_called_once_with("read")

	def test_internal_property_type_is_authorized_too(self):
		spec = {"doc_type": "ToDo", "property": "max_attachments", "value": 2}
		doc = Mock()
		with (
			patch("frappe.has_permission"),
			patch.object(PropertySetterHandler, "existing_name", return_value="test"),
			patch("frappe.get_doc", return_value=doc),
			patch("frappe_provisioning.handlers.schema_reads.get_permitted_fields", return_value=["value"]),
		):
			with self.assertRaises(frappe.PermissionError):
				PropertySetterHandler().read(spec)
		doc.get.assert_not_called()


from frappe_provisioning.tests.integration import IntegrationTestCase


class TestNativeSchemaReadPermissions(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.delete_doc("Custom Field", "ToDo-provisioning_safety_read", force=True, ignore_missing=True)
		frappe.delete_doc("Property Setter", "ToDo-main-max_attachments", force=True, ignore_missing=True)
		frappe.db.commit()

	def test_guest_cannot_read_existing_or_missing_schema_resources(self):
		field = {
			"dt": "ToDo",
			"fieldname": "provisioning_safety_read",
			"fieldtype": "Data",
			"label": "Read test",
		}
		setter = {"doc_type": "ToDo", "property": "max_attachments", "value": 2}
		custom, properties = CustomFieldHandler(), PropertySetterHandler()
		custom.create(field)
		properties.create(setter)
		self.assertEqual(custom.read(field)["label"], "Read test")
		self.assertEqual(properties.read(setter)["value"], "2")
		frappe.set_user("Guest")
		for handler, spec in [
			(custom, field),
			(properties, setter),
			(custom, {**field, "fieldname": "missing_safety_field"}),
			(properties, {**setter, "property": "description"}),
		]:
			with (
				self.subTest(kind=handler.resource_type, spec=spec),
				self.assertRaises(frappe.PermissionError),
			):
				handler.read(spec)

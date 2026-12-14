from copy import deepcopy
from decimal import Decimal
from unittest.mock import patch

import frappe

from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.planner import build_plan
from frappe_provisioning.engine.report import format_plan
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.document import DocumentHandler
from frappe_provisioning.tests.document_fixtures import ResourceTests, create_schema, delete_schema
from frappe_provisioning.tests.integration import IntegrationTestCase
from frappe_provisioning.tests.test_child_tables import table

PARENT = "Provisioning Table Test Parent"
CHILD = "Provisioning Table Test Row"


class TestDocumentTables(ResourceTests, IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		create_schema(PARENT, CHILD)

	@classmethod
	def tearDownClass(cls):
		try:
			delete_schema(PARENT, CHILD)
		finally:
			super().tearDownClass()

	def setUp(self):
		self.setup_resource(PARENT, CHILD, DocumentHandler())

	def test_create_and_merge_preserve_rows_fields_names_and_inputs(self):
		self.apply_spec(
			self.spec([{"code": "b", "value": 1, "preserved": "keep"}, {"code": "a", "value": 2}])
		)
		before = self.doc()
		names = {row.code: row.name for row in before.rows}
		spec = self.spec([{"code": "a", "value": 3}, {"code": "c", "value": 4}])
		original = deepcopy(spec)
		plan = self.apply_spec(spec)
		doc = self.doc()
		self.assertEqual([(r.code, r.value) for r in doc.rows], [("b", 1), ("a", 3), ("c", 4)])
		self.assertEqual(doc.rows[0].preserved, "keep")
		self.assertEqual([r.name for r in doc.rows[:2]], [names["b"], names["a"]])
		self.assertEqual(plan.unstable, [])
		self.assertEqual(self.apply_spec(spec).writes, [])
		self.assertEqual(spec, original)

	def test_replace_removes_and_reorders_without_resetting_matched_rows(self):
		self.apply_spec(
			self.spec([{"code": "b", "value": 1}, {"code": "a", "preserved": "keep"}, {"code": "remove"}])
		)
		names = {row.code: row.name for row in self.doc().rows}
		spec = self.spec([{"code": "a"}, {"code": "b", "value": 2}], "replace")
		plan = self.apply_spec(spec)
		doc = self.doc()
		self.assertEqual([r.code for r in doc.rows], ["a", "b"])
		self.assertEqual([r.idx for r in doc.rows], [1, 2])
		self.assertEqual([r.name for r in doc.rows], [names["a"], names["b"]])
		self.assertEqual(doc.rows[0].preserved, "keep")
		self.assertFalse(frappe.db.exists(CHILD, names["remove"]))
		self.assertIn("'remove': [{'code': 'remove'}]", format_plan(plan))
		self.assertEqual(self.apply_spec(spec).writes, [])

	def test_append_preserves_existing_rows_even_when_values_differ(self):
		self.apply_spec(self.spec([{"code": "a", "value": 1}]))
		spec = self.spec([{"code": "a", "value": 9}, {"code": "b", "value": 2}], "append")
		self.assertEqual(self.apply_spec(spec).unstable, [])
		self.assertEqual([(r.code, r.value) for r in self.doc().rows], [("a", 1), ("b", 2)])
		self.assertEqual(self.apply_spec(spec).writes, [])
		self.assertEqual(self.plan_spec(spec, "validate").violations, [])

	def test_empty_and_omitted_tables_have_explicit_semantics(self):
		self.apply_spec(self.spec([{"code": "a"}]))
		self.assertEqual(self.apply_spec(self.spec([], "merge")).writes, [])
		self.assertEqual(self.apply_spec(self.spec([], "append")).writes, [])
		self.apply_spec(self.spec(fields={"note": "changed"}))
		self.assertEqual(len(self.doc().rows), 1)
		self.assertEqual(self.apply_spec(self.spec([], "replace")).unstable, [])
		self.assertEqual(self.doc().rows, [])

	def test_composite_keys_and_typed_child_values(self):
		self.apply_spec(
			self.spec(
				[
					{"code": "a", "group_key": "x", "payload": {"v": True}},
					{"code": "a", "group_key": "y", "value": 1},
				],
				key=["code", "group_key"],
			)
		)
		spec = self.spec([{"code": "a", "group_key": "y", "value": 2}], key=["code", "group_key"])
		self.assertEqual(self.apply_spec(spec).unstable, [])
		self.assertEqual([r.value for r in self.doc().rows], [0, 2])
		self.assertEqual(self.apply_spec(spec).writes, [])

	def test_table_multiselect_uses_the_native_child_doctype(self):
		spec = self.spec([{"role": "System Manager"}, {"role": "Guest"}], key=["role"], table_name="choices")
		self.assertEqual(self.apply_spec(spec).unstable, [])
		self.assertEqual([r.role for r in self.doc().choices], ["System Manager", "Guest"])
		self.assertEqual(self.apply_spec(spec).writes, [])

	def test_duplicates_missing_keys_and_invalid_metadata_fail_before_writes(self):
		invalid = [
			self.spec([{"code": "same"}, {"code": "same"}]),
			self.spec([{"code": "a", "locked": "x"}]),
			self.spec([{"code": "a"}], table_name="locked_rows"),
			self.spec([{"code": "a", "missing": "x"}]),
			self.spec([{"code": "a"}], table_name="note"),
			self.spec([{"code": "a", "payload": "json-key"}], key=["payload"]),
		]
		for spec in invalid:
			with self.subTest(spec=spec), self.assertRaises(ProvisioningError):
				self.plan_spec(spec)
		self.apply_spec(
			self.spec(
				[{"code": "a", "group_key": "x"}, {"code": "a", "group_key": "y"}], key=["code", "group_key"]
			)
		)
		with self.assertRaisesRegex(ProvisioningError, "duplicate"):
			self.plan_spec(self.spec([{"code": "a"}]))
		with self.assertRaisesRegex(ProvisioningError, "empty"):
			self.plan_spec(self.spec([], key=["preserved"]))

	def test_read_only_plan_policies_and_violation_block(self):
		spec = self.spec([{"code": "a"}])
		plan = self.plan_spec(spec)
		self.assertIn("'add':", format_plan(plan))
		self.assertFalse(frappe.db.exists(PARENT, {"external_key": "test"}))
		execute(plan, self.handlers)
		self.assertEqual(self.apply_spec(self.spec([{"code": "b"}]), "default").writes, [])
		plan = self.plan_spec(self.spec([{"code": "b"}]), "validate")
		with self.assertRaises(ProvisioningError):
			execute(plan, self.handlers)
		self.assertEqual([r.code for r in self.doc().rows], ["a"])

	def test_native_child_validations_and_transaction_rollback(self):
		for row, key in [
			({"group_key": "x"}, ["group_key"]),
			({"code": "a", "user": "missing-provisioning@example.invalid"}, ["code"]),
			({"code": "a", "status": "Invalid"}, ["code"]),
		]:
			with self.subTest(row=row), self.assertRaises(frappe.ValidationError):
				self.apply_spec(self.spec([row], key=key))
			frappe.db.rollback()
		self.apply_spec(self.spec([{"code": "a", "value": 1}, {"code": "b"}]))
		before = [(r.name, r.value) for r in self.doc().rows]
		frappe.db.savepoint("table_rollback")
		self.apply_spec(self.spec([{"code": "a", "value": 9}, {"code": "c"}], "replace"))
		frappe.db.rollback(save_point="table_rollback")
		self.assertEqual([(r.name, r.value) for r in self.doc().rows], before)

	def test_child_permissions_are_checked_before_values_are_reported(self):
		self.apply_spec(self.spec([{"code": "a", "value": 1}]))
		from frappe_provisioning.handlers import document

		original = document.get_permitted_fields
		with patch.object(
			document,
			"get_permitted_fields",
			side_effect=lambda dt, **kw: ["code"] if dt == CHILD else original(dt, **kw),
		):
			with self.assertRaises(frappe.PermissionError):
				self.plan_spec(self.spec([{"code": "a", "value": 2}]))

	def test_parent_write_permission_is_required_for_child_changes(self):
		self.apply_spec(self.spec([{"code": "a"}]))
		original = frappe.permissions.has_permission
		with patch(
			"frappe.permissions.has_permission",
			side_effect=lambda dt, ptype="read", *args, **kw: False
			if dt == PARENT and ptype == "write"
			else original(dt, ptype, *args, **kw),
		):
			with self.assertRaises(frappe.PermissionError):
				self.apply_spec(self.spec([{"code": "b"}]))
		self.assertEqual([r.code for r in self.doc().rows], ["a"])

	def test_controller_child_changes_are_detected_after_save(self):
		from frappe.model.document import Document

		original = Document.run_before_save_methods

		def change_rows(doc):
			original(doc)
			if doc.doctype == PARENT:
				for row in doc.rows:
					row.value = 9

		with patch.object(Document, "run_before_save_methods", change_rows):
			plan = self.apply_spec(self.spec([{"code": "a", "value": 1}]))
		self.assertEqual(len(plan.unstable), 1)
		self.assertIn("'value': (9, 1)", format_plan(plan))

	def test_table_field_permission_level_is_checked_before_loading_the_parent(self):
		self.apply_spec(self.spec([{"code": "a"}]))
		spec = self.spec([{"code": "a"}], table_name="restricted_rows")
		spec["identity"] = {"name": self.doc().name}
		frappe.set_user("Guest")
		try:
			with (
				patch("frappe.has_permission", return_value=True),
				patch.object(self.handler, "existing") as lookup,
			):
				with self.assertRaises(frappe.PermissionError):
					self.plan_spec(spec)
				lookup.assert_not_called()
		finally:
			frappe.set_user("Administrator")

	def test_row_identity_is_scoped_to_each_table_and_one_parent_save(self):
		self.apply_spec(self.spec([{"code": "a", "value": 1}]))
		spec = self.spec([{"code": "a", "value": 2}], fields={"note": "changed"})
		spec["tables"]["other_rows"] = table(rows=[{"code": "a", "value": 3}])
		from frappe.model.document import Document

		original = Document.save
		saved = []

		def save(doc, *args, **kwargs):
			if doc.doctype == PARENT:
				saved.append(doc.name)
			return original(doc, *args, **kwargs)

		with patch.object(Document, "save", save):
			self.assertEqual(self.apply_spec(spec).unstable, [])
		self.assertEqual(len(saved), 1)
		doc = self.doc()
		self.assertEqual(doc.rows[0].value, 2)
		self.assertEqual(doc.other_rows[0].value, 3)

	def test_update_reconciliation_budget_keeps_apply_time_reread(self):
		from frappe_provisioning.handlers import document

		self.apply_spec(self.spec([{"code": "a", "payload": {"values": list(range(128))}}]))
		spec = self.spec([{"code": "a", "payload": {"values": list(range(128)), "updated": True}}])
		with patch.object(document, "reconcile", wraps=document.reconcile) as reconcile_calls:
			plan = self.apply_spec(spec)
		self.assertEqual(plan.unstable, [])
		self.assertLessEqual(reconcile_calls.call_count, 3)
		self.assertEqual(self.apply_spec(spec).writes, [])

	def test_apply_reconciles_against_the_current_parent_not_a_cached_row_order(self):
		self.apply_spec(self.spec([{"code": "a", "value": 1}, {"code": "b", "value": 2}]))
		plan = self.plan_spec(self.spec([{"code": "a", "value": 3}]))
		doc = self.doc()
		doc.set("rows", list(reversed(doc.rows)))
		for index, row in enumerate(doc.rows, 1):
			row.idx = index
		doc.save()
		execute(plan, self.handlers)
		self.assertEqual([(row.code, row.value) for row in self.doc().rows], [("b", 2), ("a", 3)])
		self.assertEqual(plan.unstable, [])

	def test_distinct_decimal_row_keys_remain_distinct_after_driver_reads(self):
		self.apply_spec(self.spec([{"code": "a"}, {"code": "b"}]))
		for row, value in zip(self.doc().rows, ("100000000000.000001", "100000000000.000002"), strict=True):
			frappe.db.set_value(CHILD, row.name, "amount", Decimal(value))
		spec = self.spec([], key=["amount"])
		self.assertEqual(self.apply_spec(spec).writes, [])
		keys = [row["amount"] for row in self.handler.read(spec)["rows"]]
		self.assertNotEqual(keys[0], keys[1])

"""Schema tests use disposable sites: native DDL may commit independently of rollback."""

from decimal import Decimal
from unittest.mock import patch

import frappe

from frappe_provisioning.api import default_handlers
from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.planner import build_plan
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.schema import FieldEffect, PlanningMeta
from frappe_provisioning.tests.integration import IntegrationTestCase

DOCTYPE = "Provisioning Schema Test"
FIELD = "provisioning_schema_value"
CHILD = "Provisioning Schema Row"
SINGLE = "Provisioning Schema Settings"


class TestSchemaPlanning(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for name, fields, extra in [
			(CHILD, [{"fieldname": "code", "fieldtype": "Data"}], {"istable": 1}),
			(SINGLE, [{"fieldname": "title", "fieldtype": "Data"}], {"issingle": 1}),
			(
				DOCTYPE,
				[
					{"fieldname": "title", "fieldtype": "Data"},
					{"fieldname": "rows", "fieldtype": "Table", "options": CHILD},
				],
				{},
			),
		]:
			frappe.get_doc(
				{
					"doctype": "DocType",
					"name": name,
					"module": "Provisioning",
					"custom": 1,
					"fields": [{**field, "label": field["fieldname"]} for field in fields],
					"permissions": [
						{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1}
					],
					**extra,
				}
			).insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		try:
			for name in (DOCTYPE, CHILD, SINGLE):
				frappe.delete_doc("DocType", name, force=True)
			frappe.db.commit()
		finally:
			super().tearDownClass()

	def setUp(self):
		self.handlers = default_handlers(admitted_doctypes=[DOCTYPE, SINGLE])

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		for doctype in (DOCTYPE, CHILD, SINGLE):
			frappe.delete_doc("Custom Field", f"{doctype}-{FIELD}", force=True, ignore_missing=True)
		from frappe.model import delete_fields

		delete_fields({doctype: [FIELD] for doctype in (DOCTYPE, CHILD, SINGLE)}, delete=1)
		for name in frappe.get_all("Property Setter", filters={"doc_type": DOCTYPE}, pluck="name"):
			frappe.delete_doc("Property Setter", name, force=True)
		for name in frappe.get_all(DOCTYPE, pluck="name"):
			frappe.delete_doc(DOCTYPE, name, force=True)
		frappe.db.commit()

	def schema(self, *, doctype=DOCTYPE, **attributes):
		return {
			"id": "schema",
			"type": "custom_field",
			"policy": "managed",
			"spec": {
				"dt": doctype,
				"fieldname": FIELD,
				"fieldtype": "Data",
				"label": "Schema value",
				**attributes,
			},
		}

	def document(self, *, depends=("schema",), identity=None, fields=None, **extra):
		return {
			"id": "record",
			"type": "document",
			"policy": "managed",
			"depends_on": list(depends),
			"spec": {
				"doctype": DOCTYPE,
				"identity": identity or {"name": "schema-record"},
				"fields": fields if fields is not None else {FIELD: "declared"},
				**extra,
			},
		}

	def plan(self, *entries):
		resources, errors = parse_manifest({"resources": list(entries)}, "app", "schema.json", self.handlers)
		self.assertEqual(errors, [])
		return build_plan(resources, self.handlers)

	def test_plan_is_read_only_and_apply_is_idempotent(self):
		original = frappe.get_meta(DOCTYPE)
		entries = [self.schema(fieldtype="Float"), self.document(fields={FIELD: Decimal("1.234567891")})]
		with patch.object(frappe.db, "commit", side_effect=AssertionError("plan must not commit")):
			plan = self.plan(*entries)
		self.assertFalse(frappe.db.exists("Custom Field", f"{DOCTYPE}-{FIELD}"))
		self.assertIsNone(original.get_field(FIELD))
		self.assertEqual([change.action for change in plan.changes], ["create", "create"])
		execute(plan, self.handlers)
		self.assertEqual(plan.unstable, [])
		self.assertEqual(self.plan(*entries).writes, [])

	def test_existing_record_gets_new_numeric_field(self):
		frappe.get_doc({"doctype": DOCTYPE, "title": "existing"}).insert(set_name="schema-record")
		entries = [self.schema(fieldtype="Int", default="7"), self.document(fields={FIELD: 12})]
		plan = self.plan(*entries)
		self.assertEqual(plan.changes[-1].action, "update")
		execute(plan, self.handlers)
		self.assertEqual(frappe.db.get_value(DOCTYPE, "schema-record", FIELD), 12)
		self.assertEqual(self.plan(*entries).writes, [])

	def test_missing_dependency_and_independent_plan_fail_without_schema_writes(self):
		with self.assertRaisesRegex(ProvisioningError, "not a supported"):
			self.plan(self.schema(), self.document(depends=()))
		self.plan(self.schema(), self.document())
		with self.assertRaisesRegex(ProvisioningError, "not a supported"):
			self.plan(self.document(depends=()))
		self.assertFalse(frappe.db.exists("Custom Field", f"{DOCTYPE}-{FIELD}"))

	def test_transitive_dependency_and_child_column(self):
		parent = frappe.get_doc({"doctype": DOCTYPE})
		parent.append("rows", {"code": "first"})
		parent.insert(set_name="schema-record")
		# A Property Setter bridges the dependency without declaring the same Custom Field twice.
		middle = {
			"id": "middle",
			"type": "property_setter",
			"policy": "default",
			"depends_on": ["schema"],
			"spec": {"doc_type": DOCTYPE, "property": "description", "value": "schema test"},
		}
		entries = [
			self.schema(doctype=CHILD, fieldtype="Int"),
			middle,
			self.document(
				depends=("middle",),
				fields={},
				tables={
					"rows": {"key": ["code"], "strategy": "merge", "rows": [{"code": "first", FIELD: 9}]}
				},
			),
		]
		plan = self.plan(*entries)
		execute(plan, self.handlers)
		self.assertEqual(plan.unstable, [])
		self.assertEqual(self.plan(*entries).writes, [])

	def test_singleton_uses_same_projection(self):
		entry = {
			"type": "singleton",
			"policy": "managed",
			"depends_on": ["schema"],
			"spec": {
				"doctype": SINGLE,
				"fields": {FIELD: "singleton value"},
			},
		}
		entries = [self.schema(doctype=SINGLE), entry]
		plan = self.plan(*entries)
		execute(plan, self.handlers)
		self.assertEqual(plan.unstable, [])
		self.assertEqual(self.plan(*entries).writes, [])

	def test_validate_policy_blocks_all_writes(self):
		entry = self.document()
		entry["policy"] = "validate"
		plan = self.plan(self.schema(), entry)
		self.assertTrue(plan.violations)
		with self.assertRaisesRegex(ProvisioningError, "nothing was applied"):
			execute(plan, self.handlers)
		self.assertFalse(frappe.db.exists("Custom Field", f"{DOCTYPE}-{FIELD}"))

	def test_new_identity_and_read_only_fields_are_rejected(self):
		with self.assertRaisesRegex(ProvisioningError, "identity field"):
			self.plan(self.schema(), self.document(identity={"fields": {FIELD: "key"}}, fields={}))
		with self.assertRaisesRegex(ProvisioningError, "not a supported"):
			self.plan(self.schema(read_only=1), self.document())

	def test_property_setter_can_restrict_projected_field(self):
		setter = {
			"id": "setter",
			"type": "property_setter",
			"policy": "managed",
			"depends_on": ["schema"],
			"spec": {"doc_type": DOCTYPE, "field_name": FIELD, "property": "read_only", "value": "1"},
		}
		with self.assertRaisesRegex(ProvisioningError, "not a supported"):
			self.plan(self.schema(), setter, self.document(depends=("setter",)))

	def test_native_write_permission_remains_required(self):
		plan = self.plan(self.schema(), self.document())
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			execute(plan, self.handlers)
		self.assertFalse(frappe.db.exists("Custom Field", f"{DOCTYPE}-{FIELD}"))

	def test_default_policy_does_not_project_an_update(self):
		first = self.plan(self.schema(read_only=1))
		execute(first, self.handlers)
		schema = self.schema(read_only=0)
		schema["policy"] = "default"
		with self.assertRaisesRegex(ProvisioningError, "not a supported"):
			self.plan(schema, self.document())

	def test_existing_storage_type_change_requires_separate_schema_apply(self):
		execute(self.plan(self.schema()), self.handlers)
		with self.assertRaisesRegex(ProvisioningError, "changes its storage type"):
			self.plan(self.schema(fieldtype="Int"), self.document(fields={FIELD: 5}))

	def test_revalidation_detects_schema_defaults_before_document_write(self):
		frappe.get_doc({"doctype": DOCTYPE}).insert(set_name="schema-record")
		entries = [self.schema(fieldtype="Check", default="1"), self.document(fields={FIELD: False})]
		plan = self.plan(*entries)
		execute(plan, self.handlers)
		self.assertEqual(frappe.db.get_value(DOCTYPE, "schema-record", FIELD), 0)
		self.assertEqual(self.plan(*entries).writes, [])

	def test_new_parent_table_field_uses_existing_child_keys(self):
		entries = [
			self.schema(fieldtype="Table", options=CHILD),
			self.document(
				fields={}, tables={FIELD: {"strategy": "merge", "key": ["code"], "rows": [{"code": "new"}]}}
			),
		]
		plan = self.plan(*entries)
		execute(plan, self.handlers)
		self.assertEqual(plan.unstable, [])
		self.assertEqual(self.plan(*entries).writes, [])

	def test_property_setter_unlocks_a_field_before_apply(self):
		execute(self.plan(self.schema(read_only=1)), self.handlers)
		setter = {
			"id": "setter",
			"type": "property_setter",
			"policy": "managed",
			"spec": {"doc_type": DOCTYPE, "field_name": FIELD, "property": "read_only", "value": "0"},
		}
		entries = [setter, self.document(depends=("setter",))]
		plan = self.plan(*entries)
		execute(plan, self.handlers)
		self.assertEqual(plan.unstable, [])
		self.assertEqual(self.plan(*entries).writes, [])

	def test_projected_permlevel_is_checked_before_document_lookup(self):
		frappe.set_user("Guest")
		with (
			patch("frappe.has_permission", return_value=True),
			patch("frappe.model.meta.Meta.get_permlevel_access", return_value=[0]),
			patch("frappe.get_all", wraps=frappe.get_all) as lookup,
		):
			with self.assertRaises(frappe.PermissionError):
				self.plan(self.schema(permlevel=1), self.document())
		self.assertFalse([call for call in lookup.call_args_list if call.args[0] == DOCTYPE])

	def test_persisted_property_setter_overrides_planned_custom_field(self):
		execute(self.plan(self.schema(read_only=1)), self.handlers)
		setter = {
			"id": "setter",
			"type": "property_setter",
			"policy": "managed",
			"spec": {"doc_type": DOCTYPE, "field_name": FIELD, "property": "read_only", "value": "1"},
		}
		execute(self.plan(setter), self.handlers)
		with self.assertRaisesRegex(ProvisioningError, "not a supported"):
			self.plan(self.schema(read_only=0), self.document())

	def test_planned_property_setter_wins_even_when_custom_field_runs_later(self):
		execute(self.plan(self.schema(read_only=1)), self.handlers)
		setter = {
			"id": "setter",
			"type": "property_setter",
			"policy": "managed",
			"spec": {"doc_type": DOCTYPE, "field_name": FIELD, "property": "read_only", "value": "1"},
		}
		schema = self.schema(read_only=0)
		schema["depends_on"] = ["setter"]
		with self.assertRaisesRegex(ProvisioningError, "not a supported"):
			self.plan(setter, schema, self.document())

	def test_custom_field_default_type_comes_from_native_metadata(self):
		schema = self.schema()
		del schema["spec"]["fieldtype"]
		plan = self.plan(schema, self.document())
		execute(plan, self.handlers)
		self.assertEqual(plan.unstable, [])

	def check_future_permission(self, *, table):
		attributes = {"fieldtype": "Table", "options": CHILD} if table else {}
		execute(self.plan(self.schema(permlevel=1, **attributes)), self.handlers)
		entry = (
			self.document(
				fields={}, tables={FIELD: {"strategy": "merge", "key": ["code"], "rows": [{"code": "new"}]}}
			)
			if table
			else self.document()
		)
		frappe.set_user("Guest")
		with (
			patch("frappe.has_permission", return_value=True),
			patch("frappe.model.meta.Meta.get_permlevel_access", return_value=[0]),
			patch("frappe.get_all", wraps=frappe.get_all) as lookup,
		):
			with self.assertRaises(frappe.PermissionError):
				self.plan(self.schema(permlevel=0, **attributes), entry)
		self.assertFalse([call for call in lookup.call_args_list if call.args[0] == DOCTYPE])

	def test_future_permission_change_does_not_authorize_current_scalar_values(self):
		self.check_future_permission(table=False)

	def test_future_permission_change_does_not_authorize_current_table_rows(self):
		self.check_future_permission(table=True)

	def test_custom_field_numeric_flags_use_native_storage_coercion(self):
		entries = [self.schema(read_only="0", permlevel="0"), self.document()]
		plan = self.plan(*entries)
		execute(plan, self.handlers)
		self.assertEqual(plan.unstable, [])
		self.assertEqual(self.plan(*entries).writes, [])

	def test_property_setters_are_read_once_per_plan(self):
		documents = [
			{**self.document(identity={"name": name}), "id": name}
			for name in ("schema-record", "schema-record-2", "schema-record-3")
		]
		with patch.object(frappe.db, "get_values", wraps=frappe.db.get_values) as reads:
			self.plan(self.schema(), *documents)
		setters = [call for call in reads.call_args_list if call.args[:1] == ("Property Setter",)]
		self.assertEqual(len(setters), 1)

	def test_planning_metadata_refuses_field_lists(self):
		meta = PlanningMeta(frappe.get_meta(DOCTYPE), [FieldEffect(DOCTYPE, FIELD, {"fieldtype": "Data"})])
		self.assertEqual(meta.get_field(FIELD).fieldtype, "Data")
		for name in ("fields", "get_valid_columns", "get"):
			with self.subTest(name=name), self.assertRaisesRegex(AttributeError, "does not provide"):
				getattr(meta, name)

	def test_property_setter_uses_only_explicit_future_field_dependencies(self):
		setter = {
			"id": "setter",
			"type": "property_setter",
			"policy": "managed",
			"spec": {"doc_type": DOCTYPE, "field_name": FIELD, "property": "bold", "value": 1},
		}
		with self.assertRaisesRegex(ProvisioningError, "does not exist"):
			self.plan(self.schema(), setter)
		setter["depends_on"] = ["schema"]
		entries = [self.schema(), setter, self.document(depends=("setter",))]
		plan = self.plan(*entries)
		execute(plan, self.handlers)
		self.assertEqual(plan.unstable, [])
		self.assertEqual(frappe.get_meta(DOCTYPE).get_field(FIELD).bold, 1)
		self.assertEqual(self.plan(*entries).writes, [])

	def test_overlays_are_reader_local_but_setter_reads_are_shared(self):
		from frappe_provisioning.handlers.schema import planning_meta

		effects = [FieldEffect(DOCTYPE, FIELD, {"fieldtype": "Data"})]
		shared, first, second = {}, {}, {}
		one = planning_meta(DOCTYPE, effects, shared, metadata_cache=first)
		self.assertIs(one, planning_meta(DOCTYPE, effects, shared, metadata_cache=first))
		two = planning_meta(DOCTYPE, effects, shared, metadata_cache=second)
		self.assertIsNot(one, two)
		self.assertEqual(list(shared), [("property_setters", DOCTYPE)])
		self.assertIs(planning_meta(CHILD, effects, shared, metadata_cache=first), frappe.get_meta(CHILD))
		self.assertNotIn(CHILD, first)

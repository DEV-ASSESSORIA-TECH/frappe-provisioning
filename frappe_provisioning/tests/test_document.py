from copy import deepcopy
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import frappe

from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.planner import build_plan
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.document import DocumentHandler, normalize
from frappe_provisioning.tests.integration import IntegrationTestCase

DOCTYPE = "Provisioning Test Document"


def document_spec(identity=None, **fields):
	return {
		"doctype": DOCTYPE,
		"identity": identity or {"fields": {"external_key": "review"}},
		"fields": fields,
	}


class TestDocumentContract(TestCase):
	def setUp(self):
		self.handler = DocumentHandler()

	def test_structural_validation_requires_no_site(self):
		with patch("frappe_provisioning.handlers.document.frappe.get_meta") as meta:
			self.assertEqual(self.handler.validate(document_spec(enabled=True)), [])
			self.assertEqual(self.handler.validate(document_spec({"name": "explicit"})), [])
		meta.assert_not_called()

	def test_invalid_shapes_and_control_fields(self):
		cases = [
			{},
			{"doctype": " "},
			document_spec({"name": "a", "fields": {"external_key": "a"}}),
			document_spec({"fields": {}}),
			document_spec({"fields": {"external_key": None}}),
			document_spec({"fields": {"external_key": ["in", ["a"]]}}),
			document_spec({"name": ""}),
			{**document_spec(), "extra": 1},
			{**document_spec(), "fields": []},
			document_spec(name="override"),
			document_spec(docstatus=1),
			document_spec(flags={}),
			document_spec(_assign="x"),
			document_spec(**{"field or 1=1": "x"}),
			document_spec(amount=float("nan")),
			document_spec(payload={1: "value"}),
			document_spec(external_key="conflict"),
		]
		for spec in cases:
			with self.subTest(spec=spec):
				self.assertTrue(self.handler.validate(spec))

	def test_key_is_order_independent_and_unambiguous(self):
		first = document_spec({"fields": {"external_key": "a", "category": "b"}})
		second = document_spec({"fields": {"category": "b", "external_key": "a"}})
		self.assertEqual(self.handler.key(first), self.handler.key(second))
		self.assertNotEqual(self.handler.key(first), self.handler.key(document_spec({"name": "a"})))

	def test_native_values_normalize_without_scalar_stringification(self):
		for kind, declared, current in [
			("Check", True, 1),
			("Int", 2, 2.0),
			("Float", 1.25, Decimal("1.25")),
			("Date", "2026-01-01", date(2026, 1, 1)),
			("Datetime", "2026-01-01T12:30:00", datetime(2026, 1, 1, 12, 30)),
			("Time", "12:30:00", timedelta(hours=12, minutes=30)),
			("JSON", {"enabled": True}, '{"enabled":true}'),
			("JSON", "1", '"1"'),
			("JSON", None, "null"),
		]:
			with self.subTest(kind=kind, declared=declared):
				self.assertEqual(normalize(kind, declared), normalize(kind, current, stored=True))
		self.assertNotEqual(normalize("Data", None), normalize("Data", ""))

	def test_invalid_native_values_are_not_silently_coerced(self):
		for kind, value in [
			("Check", "1"),
			("Check", 2),
			("Int", "2"),
			("Int", 1.5),
			("Float", True),
			("Float", float("inf")),
			("Data", 1),
			("Date", "bad"),
			("Datetime", "2026-01-01T12:00:00+03:00"),
			("Time", "bad"),
			("Table", []),
		]:
			with self.subTest(kind=kind, value=value), self.assertRaises(ProvisioningError):
				normalize(kind, value)
		with self.assertRaises(ProvisioningError):
			normalize("JSON", "invalid", stored=True)

	def test_malformed_admission_configuration_fails_closed(self):
		with patch("frappe.get_hooks", return_value={"Role": True}), self.assertRaises(ProvisioningError):
			self.handler.schema(document_spec())

	def test_field_read_permission_is_checked_before_lookup(self):
		meta = SimpleNamespace(
			name=DOCTYPE,
			issingle=False,
			istable=False,
			is_virtual=False,
			get_field=lambda name: SimpleNamespace(fieldtype="Data", read_only=False, is_virtual=False),
		)
		with (
			patch("frappe.get_hooks", return_value=[DOCTYPE]),
			patch("frappe.get_meta", return_value=meta),
			patch("frappe.has_permission", return_value=True),
			patch("frappe_provisioning.handlers.document.get_permitted_fields", return_value=[]),
			patch("frappe.get_all") as query,
		):
			with self.assertRaises(frappe.PermissionError):
				self.handler.read(document_spec(category="private"))
		query.assert_not_called()

	def test_handlers_keep_native_permissions_and_no_commit(self):
		meta = Mock()
		meta.get_field.return_value.fieldtype = "Data"
		doc = Mock()
		with (
			patch.object(self.handler, "schema", return_value=meta),
			patch.object(self.handler, "existing", return_value=None),
			patch("frappe.get_doc", return_value=doc),
		):
			self.handler.create(document_spec({"name": "explicit"}, category="value"))
		doc.insert.assert_called_once_with(set_name="explicit")
		doc.save.assert_not_called()
		with (
			patch.object(self.handler, "schema", return_value=meta),
			patch.object(self.handler, "existing", return_value=doc),
		):
			self.handler.update(document_spec(category="value"), {"category": "value"})
		doc.check_permission.assert_called_once_with("write")
		doc.save.assert_called_once_with()

	def test_races_fail_instead_of_adopting_or_recreating(self):
		with (
			patch.object(self.handler, "schema"),
			patch.object(self.handler, "existing", return_value=Mock()),
		):
			with self.assertRaisesRegex(ProvisioningError, "appeared"):
				self.handler.create(document_spec())
		with patch.object(self.handler, "schema"), patch.object(self.handler, "existing", return_value=None):
			with self.assertRaisesRegex(ProvisioningError, "disappeared"):
				self.handler.update(document_spec(category="value"), {"category": "value"})


class TestDocumentHandler(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		doc = frappe.get_doc(
			{
				"doctype": "DocType",
				"name": DOCTYPE,
				"module": "Provisioning",
				"custom": 1,
				"fields": [
					{"fieldname": "external_key", "fieldtype": "Data", "unique": 1},
					{"fieldname": "category", "fieldtype": "Data"},
					{"fieldname": "related", "fieldtype": "Link", "options": DOCTYPE},
					{"fieldname": "enabled", "fieldtype": "Check"},
					{"fieldname": "amount", "fieldtype": "Float"},
					{"fieldname": "count", "fieldtype": "Int"},
					{"fieldname": "day", "fieldtype": "Date"},
					{"fieldname": "moment", "fieldtype": "Datetime"},
					{"fieldname": "clock", "fieldtype": "Time"},
					{"fieldname": "payload", "fieldtype": "JSON"},
					{"fieldname": "status", "fieldtype": "Select", "options": "Open\nClosed"},
					{"fieldname": "user", "fieldtype": "Link", "options": "User"},
					{"fieldname": "secret", "fieldtype": "Password"},
					{"fieldname": "locked", "fieldtype": "Data", "read_only": 1},
					{"fieldname": "roles", "fieldtype": "Table", "options": "Has Role"},
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1}],
			}
		)
		for field in doc.fields:
			field.label = field.fieldname.replace("_", " ").title()
		doc.insert()
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		try:
			frappe.set_user("Administrator")
			frappe.delete_doc("DocType", DOCTYPE, force=True)
			frappe.db.commit()
		finally:
			super().tearDownClass()

	def setUp(self):
		self.addCleanup(frappe.db.rollback)
		self.handler = DocumentHandler()
		self.handlers = {"document": self.handler}
		original_hooks = frappe.get_hooks
		self.enterContext(
			patch(
				"frappe.get_hooks",
				side_effect=lambda hook=None, *a, **kw: [
					DOCTYPE,
					"Role",
					"System Settings",
					"Has Role",
					"DocType",
				]
				if hook == "provisioning_document_doctypes"
				else original_hooks(hook, *a, **kw),
			)
		)

	def resources(self, specs, policy="managed"):
		resources, errors = parse_manifest(
			{"policy": policy, "resources": [{"type": "document", "spec": spec} for spec in specs]},
			"app",
			"manifests/test.json",
			self.handlers,
		)
		self.assertEqual(errors, [])
		return resources

	def apply_spec(self, spec, policy="managed"):
		resources = self.resources([spec], policy)
		plan = build_plan(resources, self.handlers)
		execute(plan, self.handlers)
		return plan

	def test_create_native_name_update_preservation_and_idempotence(self):
		spec = document_spec(category="initial", enabled=True, count=2, amount=1.25)
		original = deepcopy(spec)
		plan = self.apply_spec(spec)
		self.assertEqual(plan.changes[0].action, "create")
		self.assertEqual(plan.unstable, [])
		self.assertEqual(spec, original)
		doc = frappe.get_doc(DOCTYPE, {"external_key": "review"})
		self.assertTrue(doc.name)
		doc.append("roles", {"role": "System Manager"})
		doc.save()
		plan = self.apply_spec(document_spec(enabled=False))
		doc.reload()
		self.assertEqual(doc.category, "initial")
		self.assertEqual([row.role for row in doc.roles], ["System Manager"])
		self.assertEqual(doc.enabled, 0)
		self.assertEqual(plan.unstable, [])
		self.assertEqual(self.apply_spec(document_spec(enabled=False)).writes, [])

	def test_explicit_name_and_field_identity_role_example(self):
		self.apply_spec(document_spec({"name": "explicit-review"}, category="value"))
		self.assertTrue(frappe.db.exists(DOCTYPE, "explicit-review"))
		spec = {
			"doctype": "Role",
			"identity": {"fields": {"role_name": "Provisioning Test Reviewer"}},
			"fields": {"desk_access": 1},
		}
		self.apply_spec(spec)
		self.assertTrue(frappe.db.exists("Role", "Provisioning Test Reviewer"))
		self.assertEqual(self.apply_spec(spec).writes, [])

	def test_composite_lookup_and_ambiguity(self):
		for key in ("first", "second"):
			frappe.get_doc({"doctype": DOCTYPE, "external_key": key, "category": "same"}).insert()
		identity = {"fields": {"external_key": "first", "category": "same"}}
		self.assertEqual(self.apply_spec(document_spec(identity, enabled=True)).unstable, [])
		with self.assertRaisesRegex(ProvisioningError, "ambiguous"):
			build_plan(self.resources([document_spec({"fields": {"category": "same"}})]), self.handlers)

	def test_identity_fields_are_creation_only(self):
		self.apply_spec(document_spec(external_key="review", category="value"))
		self.assertEqual(self.apply_spec(document_spec(external_key="review")).writes, [])
		with self.assertRaises(ProvisioningError):
			self.handler.update(document_spec(category="value"), {"external_key": "other"})

	def test_normalized_dates_numbers_and_structured_json(self):
		spec = document_spec(
			day="2026-01-01",
			moment="2026-01-01T12:30:00",
			clock="12:30:00",
			payload={"flags": [True, None], "amount": 1},
		)
		self.assertEqual(self.apply_spec(spec).unstable, [])
		spec["fields"]["payload"] = {"amount": 1.0, "flags": [True, None]}
		self.assertEqual(self.apply_spec(spec).writes, [])
		spec["fields"]["payload"]["flags"] = [1, None]
		self.assertEqual(self.apply_spec(spec).changes[0].action, "update")
		self.assertEqual(self.apply_spec(spec).writes, [])

	def test_json_scalar_string_null_and_empty_are_distinct(self):
		for value in ("1", 1, True, None, "", [], {}):
			with self.subTest(value=value):
				spec = document_spec(payload=value)
				self.assertEqual(self.apply_spec(spec).unstable, [])
				self.assertEqual(self.apply_spec(spec).writes, [])

	def test_native_select_link_and_mandatory_validation(self):
		for fields in ({"status": "Invalid"}, {"user": "provisioning-missing@example.invalid"}):
			with self.subTest(fields=fields), self.assertRaises(frappe.ValidationError):
				self.apply_spec(document_spec(**fields))
		with self.assertRaises(frappe.MandatoryError):
			self.apply_spec(
				{"doctype": "Role", "identity": {"name": "Provisioning Missing Role"}, "fields": {}}
			)

	def test_plan_is_read_only_and_validate_blocks_all_writes(self):
		spec = document_spec(category="value")
		plan = build_plan(self.resources([spec]), self.handlers)
		self.assertFalse(frappe.db.exists(DOCTYPE, {"external_key": "review"}))
		self.assertEqual(plan.changes[0].action, "create")
		resources = self.resources([document_spec({"fields": {"external_key": "missing"}})], "validate")
		plan = build_plan([*self.resources([spec]), *resources], self.handlers)
		with self.assertRaises(ProvisioningError):
			execute(plan, self.handlers)
		self.assertFalse(frappe.db.exists(DOCTYPE, {"external_key": "review"}))

	def test_default_preserves_and_validate_detects_drift(self):
		self.apply_spec(document_spec(category="original"))
		plan = self.apply_spec(document_spec(category="changed"), "default")
		self.assertEqual(plan.writes, [])
		self.assertEqual(frappe.db.get_value(DOCTYPE, {"external_key": "review"}, "category"), "original")
		plan = build_plan(self.resources([document_spec(category="changed")], "validate"), self.handlers)
		self.assertEqual(len(plan.violations), 1)

	def test_admission_and_schema_rejections_before_writes(self):
		for spec in [
			{"doctype": "ToDo", "identity": {"name": "test"}, "fields": {}},
			{"doctype": "System Settings", "identity": {"name": "test"}, "fields": {}},
			{"doctype": "Has Role", "identity": {"name": "test"}, "fields": {}},
			document_spec(roles=[]),
			document_spec(secret="hidden"),
			document_spec(locked="x"),
			document_spec(missing_field="x"),
			{"doctype": "DocType", "identity": {"fields": {"name": "ToDo"}}, "fields": {}},
		]:
			with self.subTest(spec=spec):
				resources, errors = parse_manifest(
					{"policy": "managed", "resources": [{"type": "document", "spec": spec}]},
					"app",
					"test.json",
					self.handlers,
				)
				if not errors:
					with self.assertRaises(ProvisioningError):
						build_plan(resources, self.handlers)

	def test_permissions_are_not_elevated_even_for_explicit_names(self):
		self.apply_spec(document_spec({"name": "permission-test"}, category="private"))
		frappe.set_user("Guest")
		try:
			for identity in ({"name": "permission-test"}, {"fields": {"external_key": "missing"}}):
				with self.subTest(identity=identity), self.assertRaises(frappe.PermissionError):
					build_plan(self.resources([document_spec(identity)]), self.handlers)
		finally:
			frappe.set_user("Administrator")

	def test_native_write_and_create_permission_failures(self):
		original = frappe.permissions.has_permission
		for operation in ("create", "write"):
			if operation == "write":
				self.apply_spec(document_spec(category="initial"))

			def allowed(*args, **kwargs):
				ptype = args[1] if len(args) > 1 else kwargs.get("ptype", "read")
				return False if ptype == operation else original(*args, **kwargs)

			with patch("frappe.permissions.has_permission", side_effect=allowed):
				with self.assertRaises(frappe.PermissionError):
					self.apply_spec(document_spec(category="changed"))

	def test_rollback_restores_native_insert_and_update(self):
		savepoint = "document_rollback"
		frappe.db.savepoint(savepoint)
		self.apply_spec(document_spec(category="new"))
		frappe.db.rollback(save_point=savepoint)
		self.assertFalse(frappe.db.exists(DOCTYPE, {"external_key": "review"}))
		self.apply_spec(document_spec(category="original"))
		frappe.db.savepoint(savepoint)
		self.apply_spec(document_spec(category="updated"))
		frappe.db.rollback(save_point=savepoint)
		self.assertEqual(frappe.db.get_value(DOCTYPE, {"external_key": "review"}, "category"), "original")

	def test_document_dependencies_allow_native_links_and_unchanged_prerequisites(self):
		content = {
			"policy": "managed",
			"resources": [
				{
					"type": "document",
					"id": "child",
					"depends_on": ["base"],
					"spec": document_spec({"name": "linked-child"}, related="linked-base"),
				},
				{
					"type": "document",
					"id": "base",
					"spec": document_spec({"name": "linked-base"}, category="base"),
				},
			],
		}
		for changed in (False, True):
			if changed:
				content["resources"][0]["spec"]["fields"]["category"] = "updated"
			resources, errors = parse_manifest(content, "app", "test.json", self.handlers)
			self.assertEqual(errors, [])
			plan = build_plan(resources, self.handlers)
			self.assertEqual([change.resource.id for change in plan.changes], ["base", "child"])
			execute(plan, self.handlers)
			self.assertEqual(plan.unstable, [])
			if changed:
				self.assertEqual(plan.changes[0].action, "unchanged")

	def test_controller_changes_are_reported_as_unstable(self):
		from frappe.model.document import Document

		original = Document.run_before_save_methods

		def run_before_save(doc):
			original(doc)
			if doc.doctype == DOCTYPE:
				doc.category = "normalized"

		with patch.object(Document, "run_before_save_methods", run_before_save):
			plan = self.apply_spec(document_spec(category="declared"))
		self.assertEqual(len(plan.unstable), 1)
		self.assertEqual(plan.unstable[0].differences["category"], ("normalized", "declared"))

	def test_unreadable_match_is_not_treated_as_missing(self):
		self.apply_spec(document_spec(category="private"))
		original = frappe.permissions.has_permission

		def allowed(doctype, ptype="read", doc=None, **kwargs):
			if doctype == DOCTYPE and doc is not None:
				return False
			return original(doctype, ptype, doc=doc, **kwargs)

		with patch("frappe.permissions.has_permission", side_effect=allowed):
			with self.assertRaises(frappe.PermissionError):
				self.handler.read(document_spec())

	def test_aliases_cannot_bypass_validate_or_compete_for_one_document(self):
		self.apply_spec(document_spec(category="before"))
		name = frappe.db.get_value(DOCTYPE, {"external_key": "review"})
		for policy in ("validate", "managed", "default"):
			content = {
				"resources": [
					{
						"type": "document",
						"policy": "managed",
						"spec": document_spec({"name": name}, category="after"),
					},
					{"type": "document", "policy": policy, "spec": document_spec(category="before")},
				]
			}
			resources, errors = parse_manifest(content, "app", "aliases.json", self.handlers)
			self.assertEqual(errors, [])
			with (
				self.subTest(policy=policy),
				self.assertRaisesRegex(ProvisioningError, "duplicate resolved targets") as raised,
			):
				build_plan(resources, self.handlers)
			self.assertIn("app:aliases.json#0", str(raised.exception))
			self.assertIn("app:aliases.json#1", str(raised.exception))
			self.assertEqual(frappe.db.get_value(DOCTYPE, name, "category"), "before")

	def test_stored_decimal_fraction_is_not_hidden_by_float_rounding(self):
		self.apply_spec(document_spec(amount=100000000000))
		frappe.db.set_value(DOCTYPE, {"external_key": "review"}, "amount", Decimal("100000000000.000001"))
		resources, errors = parse_manifest(
			{
				"policy": "managed",
				"resources": [{"type": "document", "spec": document_spec(amount=100000000000)}],
			},
			"app",
			"decimal.json",
			self.handlers,
		)
		self.assertEqual(errors, [])
		plan = build_plan(resources, self.handlers)
		self.assertEqual(plan.changes[0].action, "update")
		self.assertIn("amount", plan.changes[0].differences)

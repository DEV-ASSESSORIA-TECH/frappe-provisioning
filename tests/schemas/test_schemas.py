import json
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jsonschema import Draft202012Validator, ValidationError

from frappe_provisioning.api import export_resources, format_json_report, get_schema
from frappe_provisioning.engine.export import validate_selection
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.planner import Plan
from frappe_provisioning.tests.utils import MemoryHandler


class TestSchemas(TestCase):
	def validate(self, kind, value):
		Draft202012Validator(get_schema(kind)).validate(value)

	def test_schemas_are_valid_independent_and_offline(self):
		with patch("socket.socket", side_effect=AssertionError("network forbidden")):
			for kind in ("manifest", "selection", "report"):
				schema = get_schema(kind)
				Draft202012Validator.check_schema(schema)
				schema.clear()
				self.assertIn("$schema", get_schema(kind))
				self.validate(
					kind,
					{"resources": []}
					if kind != "report"
					else json.loads(format_json_report(Plan([]), operation="plan")),
				)
		for kind, version in (("unknown", 1), ("manifest", True), ("report", 2)):
			with self.assertRaises(ValueError):
				get_schema(kind, version=version)

	def test_manifest_native_and_external_envelopes(self):
		specs = [
			("custom_field", {"dt": "ToDo", "fieldname": "custom_note", "label": "Partial update"}),
			("custom_field", {"dt": "ToDo", "fieldname": "custom_note", "fieldtype": "Data"}),
			("property_setter", {"doc_type": "ToDo", "property": "search_fields", "value": "description"}),
			(
				"document",
				{
					"doctype": "Setting",
					"identity": {"fields": {"key": "x"}},
					"fields": {"enabled": True},
					"tables": {"items": {"strategy": "merge", "key": ["code"], "rows": [{"code": "a"}]}},
				},
			),
			("singleton", {"doctype": "Settings", "fields": {}}),
			("external", {"arbitrary": [None, 1]}),
		]
		for kind, spec in specs:
			manifest = {"policy": "managed", "resources": [{"type": kind, "spec": spec}]}
			self.validate("manifest", manifest)
			broken = deepcopy(manifest)
			broken["resources"][0]["extra"] = True
			with self.assertRaises(ValidationError):
				self.validate("manifest", broken)
		for bad in (
			{"resources": [{"type": "external", "spec": {}}]},
			{"policy": "unknown", "resources": []},
			{
				"policy": "managed",
				"resources": [
					{
						"type": "document",
						"spec": {"doctype": "X", "identity": {"name": "a", "fields": {}}, "fields": {}},
					}
				],
			},
		):
			with self.assertRaises(ValidationError):
				self.validate("manifest", bad)

	def test_selection_native_requirements_and_custom_handlers(self):
		selection = {
			"resources": [
				{
					"type": "custom_field",
					"selector": {"dt": "ToDo", "fieldname": "custom_note"},
					"fields": ["fieldtype"],
				}
			]
		}
		self.validate("selection", selection)
		selection["resources"][0]["fields"] = []
		with self.assertRaises(ValidationError):
			self.validate("selection", selection)
		self.validate(
			"selection", {"resources": [{"type": "external", "selector": {"key": 1}, "fields": []}]}
		)
		with self.assertRaises(ValidationError):
			self.validate(
				"selection", {"resources": [{"type": "document", "selector": {"doctype": "X"}, "fields": []}]}
			)

	def test_annotation_is_accepted_without_remote_loading(self):
		handlers = {"memory": MemoryHandler()}
		manifest = {"$schema": "https://invalid.example/no-network", "policy": "managed", "resources": []}
		with patch("socket.socket", side_effect=AssertionError("network forbidden")):
			self.assertEqual(parse_manifest(manifest, "consumer", "test.json", handlers), ([], []))
			self.assertEqual(
				validate_selection({"$schema": manifest["$schema"], "resources": []}, handlers), []
			)
		for annotation in (None, False, {}, ""):
			self.assertTrue(parse_manifest({**manifest, "$schema": annotation}, "c", "x", handlers)[1])

	def test_reports_include_success_failure_and_value_wrappers(self):
		from frappe_provisioning.engine.comparison import MISSING
		from frappe_provisioning.engine.planner import Change, ExecutionState
		from frappe_provisioning.engine.resource import Resource, Source

		change = Change(
			Resource("memory", "managed", {}, Source("consumer", "x.json", 0)),
			"update",
			True,
			{"value": (MISSING, None)},
		)
		plan = Plan([change], applied=[], execution=ExecutionState(status="failed", schema_attempted=True))
		for values in (False, True):
			for p, error in (
				(Plan([]), None),
				(None, ValueError("private")),
				(plan, RuntimeError("private")),
			):
				self.validate(
					"report",
					json.loads(format_json_report(p, operation="apply", error=error, include_values=values)),
				)

	def test_adoption_schema_and_preview(self):
		from frappe_provisioning.state.adoption import AdoptionResult

		for applied in (False, True):
			value = json.loads(AdoptionResult(("consumer:setting",), applied).to_json())
			self.validate("adoption", value)
			value["references"] = ["missing-consumer"]
			with self.assertRaises(ValidationError):
				self.validate("adoption", value)

	def test_recovery_has_its_own_versioned_schema(self):
		from frappe_provisioning.state.adoption import AdoptionResult

		value = json.loads(AdoptionResult(("consumer:setting",), False, "recover").to_json())
		self.validate("recovery", value)
		with self.assertRaises(ValidationError):
			self.validate("adoption", value)


class TestHistorySchema(TestCase):
	def test_history_pages_and_embedded_reports_are_offline_and_value_free(self):
		from frappe_provisioning.state.history import new_record, summary

		record = new_record("apply", ["consumer"], "Administrator")
		report = json.loads(format_json_report(Plan([]), operation="apply"))
		record["result"] = report
		pages = [
			{
				"format_version": 1,
				"operation": "history_list",
				"runs": [summary(record)],
				"next_cursor": None,
			},
			{
				"format_version": 1,
				"operation": "history_show",
				"run": record,
				"events": [
					{
						"sequence": 1,
						"kind": "execution_completed",
						"recorded_at": record["started_at"],
						"data": {"report": report},
					}
				],
				"next_event_cursor": None,
			},
			{
				"format_version": 1,
				"operation": "history_show",
				"status": "error",
				"error": {"type": "PermissionError"},
			},
			{
				"format_version": 1,
				"operation": "history_prune",
				"before": "2026-01-01T00:00:00.000000Z",
				"runs": 2,
				"events": 7,
				"applied": False,
			},
		]
		schema = get_schema("history")
		Draft202012Validator.check_schema(schema)
		validator = Draft202012Validator(schema)
		with patch("socket.socket", side_effect=AssertionError("network forbidden")):
			for page in pages:
				validator.validate(page)
			bad = deepcopy(pages[1])
			bad["run"]["result"]["values_included"] = True
			with self.assertRaises(ValidationError):
				validator.validate(bad)
			bad = deepcopy(pages[1])
			bad["events"][0]["data"]["message"] = "private native message"
			with self.assertRaises(ValidationError):
				validator.validate(bad)


class TestSourceSchemas(TestCase):
	def setUp(self):
		from pathlib import Path
		from tempfile import TemporaryDirectory

		self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
		(self.root / "shared").mkdir()
		(self.root / "shared" / "roles.json").write_text('{"resources":[]}')
		self.descriptor = {
			"format_version": 1,
			"name": "production",
			"groups": [
				{"path": "shared"},
				{"path": "optional", "requires_apps": ["optional_app"], "when_missing": "skip"},
			],
			"document_doctypes": ["Role"],
			"require_clean_git": True,
		}

	def source(self):
		from frappe_provisioning.api import load_external_source

		(self.root / "provisioning.json").write_text(json.dumps(self.descriptor))
		(self.root / "optional").mkdir(exist_ok=True)
		return load_external_source(str(self.root), installed_apps=("frappe",))

	def test_descriptor_schema_matches_loader(self):
		Draft202012Validator.check_schema(get_schema("source"))
		validator = Draft202012Validator(get_schema("source"))
		self.source()
		validator.validate(self.descriptor)
		for broken in (
			{**self.descriptor, "name": "frappe"},
			{**self.descriptor, "groups": []},
			{**self.descriptor, "groups": [{"path": "shared", "when_missing": "skip"}]},
			{**self.descriptor, "extra": 1},
		):
			with self.subTest(broken=broken):
				self.assertTrue(list(validator.iter_errors(broken)))

	def test_reports_and_listings_describe_sources(self):
		source = self.source()
		revisions = (
			{"vcs": "git", "commit": "a" * 40, "tags": ["v1.0.0"], "dirty": False},
			{"vcs": "git", "commit": None, "tags": [], "dirty": True},
			{"vcs": None, "reason": "untrusted_repository"},
		)
		for revision in revisions:
			with self.subTest(revision=revision):
				plan = Plan([], sources=[source.describe(revision)])
				report = json.loads(format_json_report(plan, operation="plan"))
				self.validate("report", report)
				listing = {
					"format_version": 1,
					"operation": "sources",
					"status": "success",
					"sources": [source.describe(revision, files=True)],
					"error": None,
					"problems": [],
				}
				Draft202012Validator(get_schema("sources")).validate(listing)
		with self.assertRaises(ValidationError):
			self.validate("report", {**report, "sources": [{"name": "Bad"}]})

	def validate(self, kind, value):
		Draft202012Validator(get_schema(kind)).validate(value)

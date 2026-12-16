import json
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import frappe
from click.testing import CliRunner

from frappe_provisioning.commands import provisioning
from frappe_provisioning.engine.planner import Change, ExecutionState, Plan
from frappe_provisioning.engine.resource import ProvisioningError, Resource, Source


class TestCommands(TestCase):
	def setUp(self):
		self.enterContext(
			patch("frappe_provisioning.commands.execution_lock", side_effect=lambda **kw: nullcontext())
		)
		self.db = Mock()
		self.lifecycle = {}
		for name in ("init", "connect", "destroy"):
			self.lifecycle[name] = self.enterContext(patch(f"frappe_provisioning.commands.frappe.{name}"))
		self.enterContext(patch("frappe_provisioning.commands.frappe.db", self.db))
		self.provisioner = Mock(last_plan=None, settlement_error=None)
		self.enterContext(
			patch("frappe_provisioning.commands.Provisioner.from_apps", return_value=self.provisioner)
		)
		self.runner = CliRunner()
		self.context = frappe._dict(sites=["disposable_test"], profile=False)

	def invoke(self, command):
		return self.runner.invoke(provisioning, [command], obj=self.context)

	def test_plan_does_not_write_and_closes_connection(self):
		with patch("frappe_provisioning.commands.engine.plan", return_value=Plan([])):
			result = self.invoke("plan")
		self.assertEqual(result.exit_code, 0, f"{result.output} {result.exception!r}")
		self.db.commit.assert_not_called()
		self.db.rollback.assert_not_called()
		self.lifecycle["init"].assert_called_once_with("disposable_test")
		self.lifecycle["connect"].assert_called_once_with()
		self.lifecycle["destroy"].assert_called_once_with()

	def test_plan_violation_returns_one(self):
		resource = Resource("memory", "validate", {}, Source("app", "test.json", 0), "missing")
		with patch(
			"frappe_provisioning.commands.engine.plan",
			return_value=Plan([Change(resource, "violation", False)]),
		):
			result = self.invoke("plan")
		self.assertEqual(result.exit_code, 1)
		self.assertIn("missing on the site", result.output)
		self.db.commit.assert_not_called()
		self.lifecycle["destroy"].assert_called_once_with()

	def test_apply_commits(self):
		with patch.object(self.provisioner, "apply", return_value=Plan([])):
			result = self.invoke("apply")
		self.assertEqual(result.exit_code, 0, f"{result.output} {result.exception!r}")
		self.db.commit.assert_called_once_with()
		self.db.rollback.assert_not_called()
		self.lifecycle["destroy"].assert_called_once_with()

	def test_apply_rolls_back_errors(self):
		for error in (ProvisioningError("invalid plan"), RuntimeError("save failed")):
			with self.subTest(error=error):
				self.db.reset_mock()
				self.lifecycle["destroy"].reset_mock()
				with patch.object(self.provisioner, "apply", side_effect=error):
					result = self.invoke("apply")
				self.assertNotEqual(result.exit_code, 0)
				self.db.commit.assert_not_called()
				self.db.rollback.assert_called_once_with()
				self.lifecycle["destroy"].assert_called_once_with()

	def test_plan_error_closes_connection(self):
		with patch("frappe_provisioning.commands.engine.plan", side_effect=ProvisioningError("bad manifest")):
			result = self.invoke("plan")
		self.assertEqual(result.exit_code, 1)
		self.assertIn("bad manifest", result.output)
		self.db.commit.assert_not_called()
		self.lifecycle["destroy"].assert_called_once_with()

	def test_unstable_apply_commits_and_returns_one(self):
		resource = Resource("memory", "managed", {}, Source("app", "test.json", 0), "unstable")
		check = Change(resource, "update", True, {"label": ("ACTUAL", "actual")})
		with patch.object(self.provisioner, "apply", return_value=Plan([], unstable=[check])):
			result = self.invoke("apply")
		self.assertEqual(result.exit_code, 1)
		self.assertIn("unstable", result.output)
		self.db.commit.assert_called_once_with()
		self.db.rollback.assert_not_called()

	def test_connection_failure_closes_connection(self):
		self.lifecycle["connect"].side_effect = RuntimeError("connect failed")
		for command in ("plan", "apply"):
			with self.subTest(command=command):
				self.lifecycle["destroy"].reset_mock()
				result = self.invoke(command)
				self.assertNotEqual(result.exit_code, 0)
				self.db.rollback.assert_not_called()
				self.lifecycle["destroy"].assert_called_once_with()

	def test_native_failure_reports_partial_batch_without_claiming_commits(self):
		resource = Resource("memory", "managed", {}, Source("app", "test.json", 0), "partial")
		change = Change(resource, "create", False)
		self.provisioner.last_plan = Plan(
			[change],
			applied=[],
			execution=ExecutionState(
				status="failed", stage="apply", current_batch=[change], schema_attempted=True
			),
		)
		error = RuntimeError("DDL failed")
		self.provisioner.apply.side_effect = error
		result = self.invoke("apply")
		self.assertIs(result.exception, error)
		self.assertIn("possibly partial", result.output)
		self.assertIn("not confirmed commits", result.output)
		self.assertIn("may already be committed", result.output)
		self.assertIn("only the open transaction", result.output)
		self.db.commit.assert_not_called()
		self.db.rollback.assert_called_once_with()

	def test_final_validate_failure_rolls_back_without_final_commit(self):
		self.provisioner.last_plan = Plan(
			[], applied=[], execution=ExecutionState(status="failed", stage="verify")
		)
		self.provisioner.apply.side_effect = ProvisioningError("final validation failed")
		result = self.invoke("apply")
		self.assertEqual(result.exit_code, 1)
		self.assertIn("during verify", result.output)
		self.db.rollback.assert_called_once_with()
		self.db.commit.assert_not_called()

	def test_json_stdout_and_native_diagnostics_are_separate(self):
		def noisy_plan():
			print("native diagnostic")
			return Plan([])

		with patch("frappe_provisioning.commands.engine.plan", side_effect=noisy_plan):
			result = self.runner.invoke(provisioning, ["plan", "--format", "json"], obj=self.context)
		self.assertEqual(result.exit_code, 0, result.output)
		self.assertEqual(json.loads(result.stdout)["status"], "success")
		self.assertIn("native diagnostic", result.stderr)
		self.db.commit.assert_not_called()

	def test_json_failure_before_plan_and_cleanup_errors(self):
		self.lifecycle["connect"].side_effect = RuntimeError("private SQL password")
		self.lifecycle["destroy"].side_effect = ValueError("private cleanup")
		result = self.runner.invoke(provisioning, ["apply", "--format", "json"], obj=self.context)
		self.assertEqual(result.exit_code, 1)
		report = json.loads(result.stdout)
		self.assertEqual(report["error"], {"type": "RuntimeError"})
		self.assertIsNone(report["summary"])
		self.assertNotIn("private", result.stdout)
		self.db.rollback.assert_not_called()

	def test_json_apply_rolls_back_and_retains_last_plan(self):
		self.provisioner.last_plan = Plan([], applied=[], execution=ExecutionState(status="failed"))
		self.provisioner.apply.side_effect = RuntimeError("secret SQL")
		self.db.rollback.side_effect = ValueError("rollback failed")
		result = self.runner.invoke(provisioning, ["apply", "--format", "json"], obj=self.context)
		self.assertEqual(result.exit_code, 1)
		report = json.loads(result.stdout)
		self.assertEqual(report["execution"]["status"], "failed")
		self.assertEqual(report["error"], {"type": "RuntimeError"})
		self.db.commit.assert_not_called()

	def test_text_cleanup_does_not_replace_native_error(self):
		error = RuntimeError("original")
		self.provisioner.apply.side_effect = error
		self.db.rollback.side_effect = ValueError("cleanup")
		self.lifecycle["destroy"].side_effect = ValueError("cleanup")
		self.assertIs(self.invoke("apply").exception, error)

	def test_apply_lock_covers_discovery_and_transaction_cleanup(self):
		events = []

		@contextmanager
		def locked(**kwargs):
			events.append("acquire")
			try:
				yield
			finally:
				events.append("release")

		def discover():
			events.append("discover")
			return self.provisioner

		self.db.commit.side_effect = lambda: events.append("commit")
		self.db.rollback.side_effect = lambda: events.append("rollback")
		for fails in (False, True):
			events.clear()
			self.provisioner.apply.side_effect = RuntimeError("failed") if fails else None
			self.provisioner.apply.return_value = Plan([])
			with (
				patch("frappe_provisioning.commands.execution_lock", side_effect=locked),
				patch("frappe_provisioning.commands.Provisioner.from_apps", side_effect=discover),
			):
				self.runner.invoke(
					provisioning, ["apply", "--format", "json", "--lock-timeout", "0.5"], obj=self.context
				)
			self.assertEqual(events, ["acquire", "discover", "rollback" if fails else "commit", "release"])

	def test_json_report_failure_preserves_original_error_type(self):
		self.provisioner.apply.side_effect = PermissionError("private denied value")
		with patch(
			"frappe_provisioning.commands.format_json_report", side_effect=RuntimeError("report failure")
		):
			result = self.runner.invoke(provisioning, ["apply", "--format", "json"], obj=self.context)
		self.assertEqual(result.exit_code, 1)
		report = json.loads(result.stdout)
		self.assertEqual(report["error"], {"type": "PermissionError"})
		self.assertIn("execution", report)
		self.assertNotIn("private", result.stdout)

	def test_json_errors_explain_engine_failures_on_stderr_only(self):
		self.provisioner.apply.side_effect = ProvisioningError("manifest is invalid")
		result = self.runner.invoke(provisioning, ["apply", "--format", "json"], obj=self.context)
		self.assertEqual(result.exit_code, 1)
		self.assertEqual(json.loads(result.stdout)["error"], {"type": "ProvisioningError"})
		self.assertIn("manifest is invalid", result.stderr)
		self.provisioner.apply.side_effect = RuntimeError("private native value")
		result = self.runner.invoke(provisioning, ["apply", "--format", "json"], obj=self.context)
		self.assertIn("RuntimeError", result.stderr)
		self.assertNotIn("private", result.stdout + result.stderr)

	def test_invalid_lock_timeout_is_a_usage_error_before_connecting(self):
		for value in ("-1", "inf", "nan"):
			for options in ([], ["--format", "json"]):
				result = self.runner.invoke(
					provisioning, ["apply", "--lock-timeout", value, *options], obj=self.context
				)
				self.assertEqual(result.exit_code, 2, result.output)
				self.assertIn("lock timeout", result.output)
		self.lifecycle["connect"].assert_not_called()

	def test_settlement_failure_after_commit_is_reported_without_rollback(self):
		self.provisioner.apply.return_value = Plan([])
		self.provisioner.settlement_error = RuntimeError("private state detail")
		result = self.invoke("apply")
		self.assertEqual(result.exit_code, 1)
		self.assertIn("Changes were committed", result.stderr)
		self.assertNotIn("private", result.stderr)
		self.db.commit.assert_called_once_with()
		self.db.rollback.assert_not_called()
		result = self.runner.invoke(provisioning, ["apply", "--format", "json"], obj=self.context)
		self.assertEqual(result.exit_code, 1)
		self.assertEqual(json.loads(result.stdout)["error"], {"type": "RuntimeError"})
		self.assertIn("Changes were committed", result.stderr)
		self.db.rollback.assert_not_called()


class TestExportCommand(TestCase):
	def test_stdout_is_one_manifest_and_does_not_control_transactions(self):
		runner = CliRunner()
		with TemporaryDirectory() as directory:
			path = Path(directory) / "selection.json"
			path.write_text('{"resources": []}')
			with (
				patch("frappe_provisioning.commands.frappe.init"),
				patch("frappe_provisioning.commands.frappe.connect"),
				patch("frappe_provisioning.commands.frappe.destroy"),
				patch("frappe_provisioning.commands.frappe.db") as db,
				patch(
					"frappe_provisioning.commands.export_resources",
					return_value={"policy": "managed", "resources": []},
				),
			):
				result = runner.invoke(
					provisioning,
					["export", "--selection", str(path), "--policy", "managed"],
					obj=frappe._dict(sites=["disposable_test"], profile=False),
				)
				self.assertEqual(result.exit_code, 0, f"{result.output} {result.exception!r}")
				self.assertEqual(json.loads(result.stdout), {"policy": "managed", "resources": []})
				db.commit.assert_not_called()
				db.rollback.assert_not_called()

	def test_output_never_overwrites_selection_and_requires_force(self):
		from frappe_provisioning.commands import write_export

		with TemporaryDirectory() as directory:
			path = Path(directory) / "output.json"
			path.write_text("original")
			with self.assertRaises(FileExistsError):
				write_export(path, "new", force=False)
			self.assertEqual(path.read_text(), "original")
			write_export(path, "new", force=True)
			self.assertEqual(path.read_text(), "new")
			result = CliRunner().invoke(
				provisioning,
				["export", "--selection", str(path), "--policy", "managed", "--output", str(path), "--force"],
				obj=frappe._dict(sites=["disposable_test"], profile=False),
			)
			self.assertNotEqual(result.exit_code, 0)
			self.assertEqual(path.read_text(), "new")


class TestAdoptionCLI(TestCase):
	def test_preview_and_confirmation_have_separate_lock_boundaries(self):
		from contextlib import nullcontext

		from frappe_provisioning.state.adoption import AdoptionResult

		for confirm in (False, True):
			with (
				patch("frappe_provisioning.commands.frappe.init"),
				patch("frappe_provisioning.commands.frappe.connect"),
				patch("frappe_provisioning.commands.frappe.destroy"),
				patch("frappe_provisioning.commands.execution_lock", return_value=nullcontext()) as lock,
				patch("frappe_provisioning.commands.Provisioner.from_apps") as factory,
			):
				factory.return_value.adopt.return_value = AdoptionResult(("consumer:setting",), confirm)
				args = ["adopt", "--resource", "consumer:setting", "--format", "json"] + (
					["--apply"] if confirm else []
				)
				result = CliRunner().invoke(
					provisioning, args, obj=frappe._dict(sites=["disposable_test"], profile=False)
				)
				self.assertEqual(result.exit_code, 0, result.output)
				self.assertEqual(json.loads(result.stdout)["applied"], confirm)
				factory.return_value.adopt.assert_called_once_with(
					"consumer:setting", **({"dry_run": False} if confirm else {})
				)
				self.assertEqual(lock.call_count, int(confirm))

	def test_pending_selects_candidates_inside_the_confirmation_lock(self):
		from contextlib import contextmanager

		from frappe_provisioning.state.adoption import AdoptionResult

		events = []

		@contextmanager
		def locked(**kwargs):
			events.append("acquire")
			yield
			events.append("release")

		for candidates, expected in (
			(("consumer:a", "consumer:b"), "Adopted: consumer:a, consumer:b"),
			((), "Nothing to adopt"),
		):
			events.clear()
			with (
				patch("frappe_provisioning.commands.frappe.init"),
				patch("frappe_provisioning.commands.frappe.connect"),
				patch("frappe_provisioning.commands.frappe.destroy"),
				patch("frappe_provisioning.commands.execution_lock", side_effect=locked),
				patch("frappe_provisioning.commands.Provisioner.from_apps") as factory,
			):
				provisioner = factory.return_value
				provisioner.adoption_candidates.side_effect = lambda: events.append("select") or candidates
				provisioner.adopt.return_value = AdoptionResult(candidates, True)
				result = CliRunner().invoke(
					provisioning,
					["adopt", "--pending", "--app", "consumer", "--apply"],
					obj=frappe._dict(sites=["disposable_test"], profile=False),
				)
				self.assertEqual(result.exit_code, 0, result.output)
				self.assertIn(expected, result.stdout)
				self.assertEqual(events, ["acquire", "select", "release"])
				factory.assert_called_once_with("consumer")
				if candidates:
					provisioner.adopt.assert_called_once_with(*candidates, dry_run=False)
				else:
					provisioner.adopt.assert_not_called()

	def test_selection_options_are_exclusive(self):
		for args in (
			["adopt"],
			["adopt", "--pending", "--resource", "consumer:setting"],
			["adopt", "--resource", "consumer:setting", "--app", "consumer"],
		):
			result = CliRunner().invoke(
				provisioning, args, obj=frappe._dict(sites=["disposable_test"], profile=False)
			)
			self.assertEqual(result.exit_code, 2, result.output)


class TestRecoveryCLI(TestCase):
	def test_confirmation_is_explicit_and_consumer_scope_is_selected(self):
		from contextlib import nullcontext

		from frappe_provisioning.state.adoption import AdoptionResult

		with (
			patch("frappe_provisioning.commands.frappe.init"),
			patch("frappe_provisioning.commands.frappe.connect"),
			patch("frappe_provisioning.commands.frappe.destroy"),
			patch("frappe_provisioning.commands.execution_lock", return_value=nullcontext()) as lock,
			patch("frappe_provisioning.commands.Provisioner.from_apps") as factory,
		):
			factory.return_value.recover.return_value = AdoptionResult(("consumer:setting",), True, "recover")
			result = CliRunner().invoke(
				provisioning,
				["recover", "--resource", "consumer:setting", "--apply", "--format", "json"],
				obj=frappe._dict(sites=["disposable_test"], profile=False),
			)
			self.assertEqual(result.exit_code, 0, result.output)
			self.assertEqual(json.loads(result.stdout)["operation"], "recover")
			factory.assert_called_once_with("consumer")
			factory.return_value.recover.assert_called_once_with("consumer:setting", dry_run=False)
			lock.assert_called_once()


class TestHistoryCommands(TestCase):
	def test_history_does_not_discover_manifests_and_emits_one_json_document(self):
		from unittest.mock import create_autospec

		from frappe_provisioning.state.history import HistoryStore

		store = create_autospec(HistoryStore, instance=True)
		page = {"format_version": 1, "operation": "history_list", "runs": [], "next_cursor": None}
		store.list_runs.return_value = page
		with (
			patch("frappe_provisioning.state.frappe_store.configured_store", return_value=store),
			patch(
				"frappe_provisioning.commands.Provisioner.from_apps", side_effect=AssertionError("discovery")
			),
			patch("frappe_provisioning.commands.frappe.init"),
			patch("frappe_provisioning.commands.frappe.connect"),
			patch("frappe_provisioning.commands.frappe.destroy"),
		):
			runner = CliRunner()
			context = frappe._dict(sites=["disposable_test"], profile=False)
			result = runner.invoke(
				provisioning, ["history", "list", "--format", "json", "--limit", "1"], obj=context
			)
			self.assertEqual(result.exit_code, 0, result.output)
			self.assertEqual(json.loads(result.stdout), page)
			store.list_runs.assert_called_once_with(consumer=None, limit=1, before=None)
			store.get_run.side_effect = frappe.PermissionError("private native message")
			result = runner.invoke(
				provisioning, ["history", "show", "a" * 32, "--format", "json"], obj=context
			)
			self.assertEqual(result.exit_code, 1)
			self.assertEqual(json.loads(result.stdout)["error"], {"type": "PermissionError"})
			self.assertNotIn("private native message", result.output)

	def test_history_prune_previews_by_default_and_deletes_only_when_confirmed(self):
		from unittest.mock import create_autospec

		from frappe_provisioning.state.history import HistoryStore, prune_result

		store = create_autospec(HistoryStore, instance=True)
		store.prune_runs.side_effect = lambda *, before, dry_run: prune_result(before, 3, 9, not dry_run)
		with (
			patch("frappe_provisioning.state.frappe_store.configured_store", return_value=store),
			patch("frappe_provisioning.commands.frappe.init"),
			patch("frappe_provisioning.commands.frappe.connect"),
			patch("frappe_provisioning.commands.frappe.destroy"),
		):
			runner = CliRunner()
			context = frappe._dict(sites=["disposable_test"], profile=False)
			result = runner.invoke(provisioning, ["history", "prune", "--older-than-days", "30"], obj=context)
			self.assertEqual(result.exit_code, 0, result.output)
			self.assertIn("Would delete 3 runs and 9 events", result.stdout)
			self.assertTrue(store.prune_runs.call_args.kwargs["dry_run"])
			result = runner.invoke(
				provisioning,
				["history", "prune", "--older-than-days", "30", "--apply", "--format", "json"],
				obj=context,
			)
			self.assertEqual(result.exit_code, 0, result.output)
			self.assertTrue(json.loads(result.stdout)["applied"])
			self.assertFalse(store.prune_runs.call_args.kwargs["dry_run"])
			result = runner.invoke(provisioning, ["history", "prune", "--older-than-days", "0"], obj=context)
			self.assertEqual(result.exit_code, 2)


class TestSourcesCommand(TestCase):
	def setUp(self):
		for name in ("init", "connect", "destroy"):
			self.enterContext(patch(f"frappe_provisioning.commands.frappe.{name}"))
		self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
		(self.root / "access").mkdir()
		(self.root / "access" / "roles.json").write_text('{"resources":[]}')
		self.runner = CliRunner()
		self.context = frappe._dict(sites=["disposable_test"], profile=False)
		self.revision = {"vcs": "git", "commit": "a" * 40, "tags": ["v1.0.0"], "dirty": False}
		self.enterContext(
			patch(
				"frappe_provisioning.engine.provenance.git_revision", side_effect=lambda root: self.revision
			)
		)

	def source(self, require_clean_git=False):
		from frappe_provisioning.engine.external import ExternalSource, SourceGroup

		return ExternalSource(
			"production",
			self.root,
			(
				SourceGroup("access"),
				SourceGroup("optional_app", ("optional_app",), "skip", ("optional_app",)),
			),
			require_clean_git=require_clean_git,
		)

	def invoke(self, sources, *arguments):
		with patch("frappe_provisioning.engine.discovery.configured_sources", return_value=sources):
			return self.runner.invoke(provisioning, ["sources", *arguments], obj=self.context)

	def test_lists_groups_and_revision_without_reading_manifests(self):
		result = self.invoke([self.source()])
		self.assertEqual(result.exit_code, 0, result.output)
		self.assertEqual(
			result.stdout.splitlines(),
			[
				f"Source production: {self.root} at {'a' * 12} (v1.0.0)",
				"    access: 1 manifest(s)",
				"    optional_app: skipped, missing optional_app",
			],
		)
		self.assertIn("No external sources configured", self.invoke([]).stdout)

	def test_json_listing_and_unusable_sources(self):
		from jsonschema import Draft202012Validator

		from frappe_provisioning.api import get_schema

		self.revision = {**self.revision, "dirty": True}
		result = self.invoke([self.source(require_clean_git=True)], "--format", "json")
		self.assertEqual(result.exit_code, 1)
		report = json.loads(result.stdout)
		Draft202012Validator(get_schema("sources")).validate(report)
		self.assertEqual(report["status"], "error")
		self.assertEqual(report["sources"][0]["groups"][0]["files"], 1)
		self.assertIn("uncommitted changes", report["problems"][0])
		self.assertIn("Error: source 'production' requires a clean Git checkout", result.stderr)
		with patch(
			"frappe_provisioning.engine.discovery.configured_sources",
			side_effect=ProvisioningError("provisioning_sources must be a list"),
		):
			result = self.runner.invoke(provisioning, ["sources", "--format", "json"], obj=self.context)
		self.assertEqual(result.exit_code, 1)
		self.assertEqual(json.loads(result.stdout)["error"], {"type": "ProvisioningError"})

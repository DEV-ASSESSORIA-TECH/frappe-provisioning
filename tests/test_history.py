from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, create_autospec, patch

from frappe_provisioning.api import Provisioner
from frappe_provisioning.engine.json_report import format_json_report
from frappe_provisioning.engine.json_values import loads
from frappe_provisioning.engine.planner import Plan
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.state.history import check_event, check_page, check_start, new_record


class TestHistoryContract(TestCase):
	def test_history_capability_is_optional(self):
		p = Provisioner(manifests=[], handlers={})
		self.assertFalse(p.history_enabled)
		with self.assertRaises(ProvisioningError):
			_ = p.history

	def test_initial_record_has_no_values_and_explicit_unknown_transaction(self):
		record = new_record("apply", ["consumer", "consumer"], "Administrator")
		self.assertEqual(record["consumers"], ["consumer"])
		self.assertEqual(record["transaction_outcome"], "pending")
		self.assertEqual(len(record["run_id"]), 32)
		record["spec"] = {"password": "secret"}
		with self.assertRaises(ProvisioningError):
			check_start(record)

	def test_event_rejects_values_and_native_diagnostics(self):
		report = loads(format_json_report(Plan([]), operation="apply"))
		check_event("execution_completed", {"report": report}, {"status": "completed", "result": report})
		for data in (
			{"sql": "private"},
			{"message": "private"},
			{"report": {**report, "values_included": True}},
			{"report": {**report, "spec": {}}},
			{"error_type": "SELECT private FROM secret"},
		):
			with self.assertRaises(ProvisioningError):
				check_event("execution_failed", data, {})
		with self.assertRaises(ProvisioningError):
			check_event("unknown", {}, {})
		with self.assertRaises(ProvisioningError):
			check_event("started", {}, {"actor": "changed"})

	def test_limits_are_bounded_and_booleans_are_not_numbers(self):
		for limit, after in ((0, 0), (201, 0), (True, 0), (10, -1), (10, True)):
			with self.assertRaises(ProvisioningError):
				check_page(limit, after)
		check_page(200, 0)


class TestJournal(TestCase):
	def store(self):
		from frappe_provisioning.state.history import HistoryStore

		return create_autospec(HistoryStore, instance=True)

	def test_reports_are_value_free_and_transaction_is_separate(self):
		from frappe_provisioning.engine.planner import Change
		from frappe_provisioning.engine.resource import Resource, Source
		from frappe_provisioning.state.journal import RunJournal

		store = self.store()
		journal = RunJournal(store, "apply", ["consumer"], "Administrator")
		resource = Resource(
			"memory",
			"managed",
			{"secret": "private-value"},
			Source("consumer", "config.json", 0),
			"private-key",
		)
		change = Change(resource, "update", True, {"description": ("before-secret", "after-secret")})
		plan = Plan([change], applied=[change])
		journal.batch("batch_apply", [change], schema_attempted=True)
		journal.batch("batch_completed", [change], schema_attempted=True)
		journal.execution(plan)
		self.assertNotIn("transaction_outcome", store.append_event.call_args.kwargs["updates"])
		journal.transaction("rollback")
		text = str(store.append_event.call_args_list)
		for value in ("private-value", "private-key", "before-secret", "after-secret"):
			self.assertNotIn(value, text)
		self.assertEqual(
			store.append_event.call_args.kwargs["updates"]["transaction_outcome"],
			"rolled_back_open_transaction",
		)
		count = store.append_event.call_count
		journal.transaction("rollback")
		self.assertEqual(store.append_event.call_count, count)

	def test_interrupted_recovery_requires_progress_and_refuses_active_transaction(self):
		from frappe_provisioning.state.journal import begin_journal

		store = self.store()
		old = new_record("apply", ["consumer"], "Administrator")
		store.pending_runs.side_effect = [[old], []]
		runtime = SimpleNamespace(
			db=SimpleNamespace(_conn=object()),
			local=SimpleNamespace(),
			session=SimpleNamespace(user="Administrator"),
			conf={},
		)
		with patch.dict("sys.modules", {"frappe": runtime}):
			journal = begin_journal(store, "apply", ["consumer"])
			self.assertEqual(store.append_event.call_args.args[1], "interrupted")
			self.assertEqual(store.append_event.call_args.kwargs["updates"]["transaction_outcome"], "unknown")
			with self.assertRaisesRegex(ProvisioningError, "finish the current"):
				begin_journal(store, "apply", ["consumer"])
			journal.close()
			store.pending_runs.side_effect = None
			store.pending_runs.return_value = [old]
			with self.assertRaisesRegex(ProvisioningError, "did not confirm"):
				begin_journal(store, "apply", ["consumer"])

	def test_history_cleanup_preserves_only_the_active_original_exception(self):
		from frappe_provisioning.state.journal import RunJournal

		store = self.store()
		closed = Mock()
		journal = RunJournal(store, "apply", ["consumer"], "Administrator", on_close=closed)
		primary = RuntimeError("private native message")
		journal.primary_error = primary
		store.append_event.side_effect = ValueError("private backend failure")
		try:
			raise primary
		except RuntimeError:
			journal.settle_callback("rollback")
		self.assertTrue(primary.__notes__)
		closed.assert_called_once()
		with self.assertRaises(ValueError):
			journal.settle_callback("rollback")

	def test_retention_is_opt_in_and_prunes_before_recording_the_new_run(self):
		from frappe_provisioning.state.journal import begin_journal

		for conf, pruned in (({}, False), ({"provisioning_history_retention_days": 30}, True)):
			store = self.store()
			store.pending_runs.return_value = []
			calls = []
			store.prune_runs.side_effect = lambda **options: calls.append("prune")
			store.start_run.side_effect = lambda record: calls.append("start")
			runtime = SimpleNamespace(
				db=SimpleNamespace(_conn=object()),
				local=SimpleNamespace(),
				session=SimpleNamespace(user="Administrator"),
				conf=conf,
			)
			with patch.dict("sys.modules", {"frappe": runtime}):
				begin_journal(store, "apply", ["consumer"]).close()
			self.assertEqual(calls, ["prune", "start"] if pruned else ["start"])
			if pruned:
				self.assertFalse(store.prune_runs.call_args.kwargs["dry_run"])
		runtime.conf = {"provisioning_history_retention_days": 0}
		with patch.dict("sys.modules", {"frappe": runtime}), self.assertRaises(ProvisioningError):
			begin_journal(store, "apply", ["consumer"])

	def test_history_settlement_after_commit_is_kept_instead_of_raised(self):
		from frappe_provisioning.state.journal import RunJournal

		store = self.store()
		closed = Mock()
		journal = RunJournal(store, "apply", ["consumer"], "Administrator", on_close=closed)
		error = ValueError("private backend failure")
		store.append_event.side_effect = error
		journal.settle_callback("commit")
		self.assertIs(journal.settlement_error, error)
		closed.assert_called_once()


class TestRetentionContract(TestCase):
	def test_bounds_are_validated_and_pruning_is_optional_for_backends(self):
		from frappe_provisioning.state.history import HistoryStore, check_cutoff, retention_cutoff

		cutoff = retention_cutoff(30)
		self.assertEqual(check_cutoff(cutoff), cutoff)
		for days in (0, -1, 1.5, True, "30"):
			with self.assertRaises(ProvisioningError):
				retention_cutoff(days)
		for before in ("2026-01-01", "2026-01-01T00:00:00Z", "' OR 1=1 --", None):
			with self.assertRaises(ProvisioningError):
				check_cutoff(before)

		class Minimal(HistoryStore):
			start_run = append_event = pending_runs = list_runs = get_run = lambda self, *a, **k: None

		with self.assertRaisesRegex(ProvisioningError, "does not support pruning"):
			Minimal().prune_runs(before=cutoff)

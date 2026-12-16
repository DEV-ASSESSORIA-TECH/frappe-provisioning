from uuid import uuid4

import frappe

from frappe_provisioning.api import FrappeStateStore
from frappe_provisioning.engine.json_report import format_json_report
from frappe_provisioning.engine.json_values import loads
from frappe_provisioning.engine.planner import Plan
from frappe_provisioning.state.history import new_record, utc_now
from frappe_provisioning.tests.integration import IntegrationTestCase


class TestNativeHistory(IntegrationTestCase):
	def test_durable_events_pagination_and_native_permissions(self):
		store = FrappeStateStore()
		consumer = "history-" + uuid4().hex
		records = [new_record("apply", [consumer], "Administrator") for _ in range(2)]
		name = "history-resource-" + uuid4().hex
		try:
			frappe.get_doc({"doctype": "ToDo", "description": "uncommitted history fixture"}).insert(
				set_name=name
			)
			for record in records:
				store.start_run(record)
			frappe.db.rollback()
			self.assertFalse(frappe.db.exists("ToDo", name))
			report = loads(format_json_report(Plan([]), operation="apply"))
			store.append_event(
				records[0]["run_id"],
				"execution_completed",
				{"report": report},
				updates={"status": "completed", "completed_at": utc_now(), "result": report},
			)
			page = store.list_runs(consumer=consumer, limit=1)
			self.assertEqual(len(page["runs"]), 1)
			self.assertIsNotNone(page["next_cursor"])
			next_page = store.list_runs(consumer=consumer, limit=1, before=page["next_cursor"])
			self.assertEqual(len(next_page["runs"]), 1)
			self.assertNotEqual(page["runs"][0]["run_id"], next_page["runs"][0]["run_id"])
			detail = store.get_run(records[0]["run_id"], limit=1)
			self.assertEqual(detail["events"][0]["kind"], "started")
			self.assertEqual(detail["next_event_cursor"], 1)
			second = store.get_run(records[0]["run_id"], limit=1, after=1)
			self.assertEqual(second["events"][0]["kind"], "execution_completed")
			self.assertIsNone(second["next_event_cursor"])
			self.assertEqual(second["run"]["transaction_outcome"], "pending")
			frappe.set_user("Guest")
			try:
				with self.assertRaises(frappe.PermissionError):
					store.list_runs(consumer=consumer)
			finally:
				frappe.set_user("Administrator")
		finally:
			frappe.db.rollback()
			ids = [record["run_id"] for record in records]
			frappe.db.delete("Provisioning Run Event", {"run_id": ["in", ids]})
			frappe.db.delete("Provisioning Run", {"name": ["in", ids]})
			if frappe.db.exists("ToDo", name):
				frappe.delete_doc("ToDo", name)
			frappe.db.commit()

	def test_prune_removes_only_old_settled_runs_with_their_events(self):
		store = FrappeStateStore()
		consumer = "history-prune-" + uuid4().hex
		old_settled, old_pending, recent = (
			new_record("apply", [consumer], "Administrator") for _ in range(3)
		)
		old_settled["started_at"] = old_pending["started_at"] = "2000-01-01T00:00:00.000000Z"
		before = "2000-01-02T00:00:00.000000Z"
		records = (old_settled, old_pending, recent)
		try:
			for record in records:
				store.start_run(record)
			for record in (old_settled, recent):
				store.append_event(
					record["run_id"],
					"transaction_settled",
					{"transaction_outcome": "committed"},
					updates={"transaction_outcome": "committed"},
				)
			preview = store.prune_runs(before=before)
			self.assertEqual((preview["runs"], preview["events"], preview["applied"]), (1, 2, False))
			# The store commits on its own connection: start a new snapshot before reading here.
			frappe.db.rollback()
			self.assertTrue(frappe.db.exists("Provisioning Run", old_settled["run_id"]))
			result = store.prune_runs(before=before, dry_run=False)
			self.assertEqual((result["runs"], result["events"], result["applied"]), (1, 2, True))
			frappe.db.rollback()
			self.assertFalse(frappe.db.exists("Provisioning Run", old_settled["run_id"]))
			self.assertFalse(frappe.db.count("Provisioning Run Event", {"run_id": old_settled["run_id"]}))
			for record in (old_pending, recent):
				self.assertTrue(frappe.db.exists("Provisioning Run", record["run_id"]))
			frappe.set_user("Guest")
			try:
				with self.assertRaises(frappe.PermissionError):
					store.prune_runs(before=before, dry_run=False)
			finally:
				frappe.set_user("Administrator")
		finally:
			frappe.db.rollback()
			ids = [record["run_id"] for record in records]
			frappe.db.delete("Provisioning Run Event", {"run_id": ["in", ids]})
			frappe.db.delete("Provisioning Run", {"name": ["in", ids]})
			frappe.db.commit()

	def test_apply_failure_rollback_and_value_free_history(self):
		from frappe_provisioning.tests.state_fixtures import check_history_flow

		check_history_flow(FrappeStateStore())

	def test_process_interruption_is_durable_and_recovery_is_explicit(self):
		from frappe_provisioning.tests.state_fixtures import check_history_interruption

		check_history_interruption(FrappeStateStore())

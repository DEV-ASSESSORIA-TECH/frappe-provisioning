from unittest import TestCase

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

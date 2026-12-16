from decimal import Decimal
from unittest import TestCase

from frappe_provisioning.api import format_json_report
from frappe_provisioning.engine.comparison import MISSING
from frappe_provisioning.engine.json_report import safe_value
from frappe_provisioning.engine.json_values import loads
from frappe_provisioning.engine.planner import Change, ExecutionState, Plan
from frappe_provisioning.engine.resource import Resource, Source


class TestJSONReport(TestCase):
	def change(self):
		resource = Resource(
			"document",
			"managed",
			{"identity": {"name": "private-identity"}},
			Source("consumer", "config.json", 0),
			"private-identity",
			id="setting",
		)
		return Change(
			resource,
			"update",
			True,
			{
				"amount": (MISSING, Decimal("1.234567890123456789")),
				"nullable": (None, None),
				"api_secret": ("secret-before", "secret-after"),
				"payload": ({}, {"access_token": "nested-secret", "enabled": True}),
			},
		)

	def test_default_omits_values_and_physical_identities(self):
		text = format_json_report(Plan([self.change()]), operation="plan")
		for private in ("private-identity", "secret-before", "secret-after", "nested-secret", "1.23456789"):
			self.assertNotIn(private, text)
		report = loads(text)
		self.assertEqual(report["summary"]["update"], 1)
		self.assertEqual(report["changes"][0]["differences"][0], {"field": "amount"})
		self.assertEqual(report["changes"][0]["id"], "setting")
		self.assertIsNone(report["applied"])

	def test_opt_in_preserves_decimal_missing_null_and_redacts_credentials(self):
		text = format_json_report(Plan([self.change()]), operation="plan", include_values=True)
		report = loads(text)
		differences = {item["field"]: item for item in report["changes"][0]["differences"]}
		self.assertEqual(differences["amount"]["before"], {"present": False})
		self.assertEqual(differences["amount"]["after"]["value"], Decimal("1.234567890123456789"))
		self.assertEqual(differences["nullable"]["before"], {"present": True, "value": None})
		self.assertEqual(differences["api_secret"]["before"], {"redacted": True})
		self.assertEqual(differences["payload"]["after"]["value"]["access_token"], {"redacted": True})
		self.assertNotIn("nested-secret", text)

	def test_failure_and_partial_execution_never_serialize_native_message(self):
		class UnsafeError(Exception):
			def __str__(self):
				raise AssertionError("message must never be read")

		change = self.change()
		plan = Plan(
			[change],
			applied=[change],
			execution=ExecutionState(
				status="failed", stage="verify", current_batch=[change], schema_attempted=True
			),
		)
		report = loads(format_json_report(plan, operation="apply", error=UnsafeError()))
		self.assertEqual(report["error"], {"type": "UnsafeError"})
		self.assertEqual(report["execution"]["stage"], "verify")
		self.assertFalse(report["execution"]["writes_are_confirmed_commits"])
		self.assertEqual(report["summary"]["applied"], 1)
		self.assertEqual(loads(format_json_report(operation="apply", error=UnsafeError()))["status"], "error")

	def test_unsupported_and_cyclic_values_never_use_repr(self):
		class Unsafe:
			def __repr__(self):
				raise AssertionError("repr must never be read")

		value = [Unsafe()]
		value.append(value)
		self.assertEqual(safe_value(value), [{"unsupported": "Unsafe"}, {"unsupported": "cyclic_value"}])
		self.assertEqual(safe_value(float("nan")), {"unsupported": "non_finite_number"})

	def test_policy_status_and_options(self):
		change = self.change()
		plan = Plan([], final_violations=[change])
		self.assertEqual(loads(format_json_report(plan, operation="apply"))["status"], "violations")
		plan = Plan([], unstable=[change])
		self.assertEqual(loads(format_json_report(plan, operation="apply"))["status"], "unstable")
		with self.assertRaises(ValueError):
			format_json_report(operation="export")
		with self.assertRaises(TypeError):
			format_json_report(operation="plan", include_values="yes")

	def test_password_schema_defaults_and_setters_are_redacted(self):
		for kind, spec in (
			("custom_field", {"fieldtype": "Password"}),
			("custom_field", {}),
			("property_setter", {"property": "default"}),
			("property_setter", {"field_name": "api_key"}),
			("property_setter", {"property_type": "Password"}),
		):
			resource = Resource(kind, "managed", spec, Source("consumer", "x.json", 0))
			change = Change(resource, "update", True, {"default": ("credential-before", "credential-after")})
			text = format_json_report(Plan([change]), operation="plan", include_values=True)
			self.assertNotIn("credential-before", text)
			self.assertNotIn("credential-after", text)

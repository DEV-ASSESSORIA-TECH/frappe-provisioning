from copy import deepcopy
from datetime import date
from decimal import Decimal
from unittest import TestCase
from unittest.mock import Mock

from frappe_provisioning.engine import planner
from frappe_provisioning.engine.comparison import MISSING, structured_diff
from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.report import format_plan
from frappe_provisioning.engine.resource import ProvisioningError, Resource, Source
from frappe_provisioning.tests.utils import MemoryHandler


class StructuredMemoryHandler(MemoryHandler):
	def compare(self, spec, current):
		return structured_diff(spec, current, self.compared_fields(spec))


def resource(spec, policy="managed"):
	return Resource("memory", policy, {"name": "a", **spec}, Source("app", "test.json", 0), "a")


class TestStructuredComparison(TestCase):
	def compare(self, declared, actual):
		return structured_diff({"value": declared}, {"value": actual}, ["value"])

	def test_scalar_types_and_numeric_equivalence(self):
		cases = [
			(None, None, True),
			(None, "", False),
			("", "", True),
			(1, 1.0, True),
			(0.0, -0.0, True),
			(10**400, 10**400, True),
			("1", 1, False),
			(True, 1, False),
			(False, 0, False),
			(True, True, True),
			(True, False, False),
			("", 0, False),
		]
		for declared, actual, equal in cases:
			with self.subTest(declared=declared, actual=actual):
				self.assertEqual(not self.compare(declared, actual), equal)

	def test_nested_objects_ignore_key_order(self):
		declared = {"rows": [{"enabled": True, "options": {"first": 1, "second": 2}}]}
		actual = {"rows": [{"options": {"second": 2.0, "first": 1.0}, "enabled": True}]}
		self.assertEqual(self.compare(declared, actual), {})

	def test_lists_preserve_order_and_length(self):
		for declared, actual in [([1, 2], [2, 1]), ([1], [1, 2]), ([], {}), ([True], [1])]:
			with self.subTest(declared=declared, actual=actual):
				self.assertEqual(self.compare(declared, actual), {"value": (actual, declared)})

	def test_nested_changes_remain_whole_field_values(self):
		declared = {"rows": [{"enabled": True}]}
		actual = {"rows": [{"enabled": 1}]}
		self.assertEqual(self.compare(declared, actual), {"value": (actual, declared)})

	def test_declared_json_object_is_a_complete_value(self):
		declared = {"enabled": True}
		actual = {"enabled": True, "extra": "existing"}
		self.assertEqual(self.compare(declared, actual), {"value": (actual, declared)})

	def test_missing_null_and_empty_values_are_distinct(self):
		for declared in (None, "", [], {}):
			with self.subTest(declared=declared):
				self.assertEqual(
					structured_diff({"value": declared}, {}, ["value"]),
					{"value": (MISSING, declared)},
				)
		self.assertEqual(self.compare({"key": None}, {}), {"value": ({}, {"key": None})})
		self.assertNotEqual(MISSING, None)
		self.assertNotEqual(MISSING, "<missing>")

	def test_undeclared_fields_are_not_compared(self):
		self.assertEqual(structured_diff({"value": 1}, {"value": 1, "unmanaged": object()}, ["value"]), {})

	def test_comparison_does_not_mutate_inputs(self):
		spec = {"value": {"rows": [{"enabled": True}]}}
		current = {"value": {"rows": [{"enabled": False}]}, "unmanaged": ["keep"]}
		expected = deepcopy((spec, current))
		structured_diff(spec, current, ["value"])
		self.assertEqual((spec, current), expected)

	def test_non_json_values_are_rejected_on_either_side(self):
		invalid = [(), set(), b"bytes", object(), Decimal("1.0"), date(2026, 1, 1), {1: "value"}]
		for value in invalid:
			for declared, actual in ((value, None), (None, value)):
				with self.subTest(declared=declared, actual=actual), self.assertRaises(TypeError):
					self.compare(declared, actual)
		with self.assertRaises(TypeError):
			self.compare({"nested": [()]}, None)

	def test_non_finite_numbers_are_rejected(self):
		for value in (float("nan"), float("inf"), float("-inf")):
			for declared, actual in ((value, 0), (0, value)):
				with self.subTest(value=value), self.assertRaisesRegex(ValueError, "finite"):
					self.compare(declared, actual)

	def test_missing_field_still_validates_declared_value(self):
		with self.assertRaises(TypeError):
			structured_diff({"value": ()}, {}, ["value"])


class TestHandlerComparison(TestCase):
	def test_default_handler_and_existing_planner_helpers_preserve_equivalences(self):
		spec = {"name": "a", "number": 1, "flag": False, "blank": None}
		current = {"number": "1", "flag": "0", "blank": ""}
		self.assertEqual(MemoryHandler().compare(spec, current), {})
		self.assertEqual(planner.diff(spec, current, ["number", "flag", "blank"]), {})
		self.assertEqual(planner.normalize(None), "")
		self.assertEqual(planner.normalize(True), "1")

	def test_planner_and_stability_use_handler_comparison(self):
		handler = StructuredMemoryHandler(
			on_save=lambda row: {**row, "payload": dict(reversed(list(row["payload"].items())))}
		)
		handlers = {"memory": handler}
		declaration = resource({"payload": {"first": 1, "second": 2}})
		plan = planner.build_plan([declaration], handlers)
		execute(plan, handlers)
		self.assertEqual(plan.unstable, [])
		self.assertEqual(planner.build_plan([declaration], handlers).writes, [])

	def test_nested_type_change_after_save_is_unstable(self):
		handler = StructuredMemoryHandler(on_save=lambda row: {**row, "payload": {"enabled": 1}})
		handlers = {"memory": handler}
		declaration = resource({"payload": {"enabled": True}})
		plan = planner.build_plan([declaration], handlers)
		execute(plan, handlers)
		self.assertEqual(plan.unstable[0].differences, {"payload": ({"enabled": 1}, {"enabled": True})})

	def test_managed_preserves_undeclared_document_fields(self):
		handler = StructuredMemoryHandler({"a": {"payload": {"old": 1}, "unmanaged": "keep"}})
		handlers = {"memory": handler}
		declaration = resource({"payload": {"new": 2}})
		plan = planner.build_plan([declaration], handlers)
		execute(plan, handlers)
		self.assertEqual(handler.store["a"], {"payload": {"new": 2}, "unmanaged": "keep"})
		self.assertEqual(planner.build_plan([declaration], handlers).writes, [])

	def test_null_on_missing_field_is_written_once_and_reported_as_missing(self):
		handler = StructuredMemoryHandler({"a": {}})
		handlers = {"memory": handler}
		declaration = resource({"payload": None})
		plan = planner.build_plan([declaration], handlers)
		self.assertIn("<missing> -> None", format_plan(plan))
		self.assertIs(plan.changes[0].differences["payload"][0], MISSING)
		execute(plan, handlers)
		self.assertIn("payload", handler.store["a"])
		self.assertIsNone(handler.store["a"]["payload"])
		self.assertEqual(planner.build_plan([declaration], handlers).writes, [])

	def test_policies_keep_their_existing_write_rules(self):
		for policy, action in (("default", "unchanged"), ("managed", "update"), ("validate", "violation")):
			with self.subTest(policy=policy):
				handler = StructuredMemoryHandler({"a": {"payload": 1}})
				handlers = {"memory": handler}
				plan = planner.build_plan([resource({"payload": True}, policy)], handlers)
				self.assertEqual(plan.changes[0].action, action)
				if policy == "validate":
					with self.assertRaises(ProvisioningError):
						execute(plan, handlers)
				else:
					execute(plan, handlers)
				self.assertEqual(handler.calls, [("update", "a")] if policy == "managed" else [])

	def test_comparison_can_return_actual_field_names_from_an_envelope(self):
		class EnvelopeHandler(MemoryHandler):
			def compare(self, spec, current):
				return structured_diff(spec["fields"], current, list(spec["fields"]))

		handler = EnvelopeHandler({"a": {"payload": {"enabled": False}, "unmanaged": "keep"}})
		handlers = {"memory": handler}
		declaration = resource({"fields": {"payload": {"enabled": True}}})
		plan = planner.build_plan([declaration], handlers)
		self.assertEqual(plan.changes[0].differences, {"payload": ({"enabled": False}, {"enabled": True})})
		execute(plan, handlers)
		self.assertEqual(handler.store["a"], {"payload": {"enabled": True}, "unmanaged": "keep"})
		self.assertEqual(plan.unstable, [])

	def test_missing_resource_does_not_call_compare(self):
		handler = StructuredMemoryHandler()
		handler.compare = Mock(side_effect=AssertionError("missing resource must not be compared"))
		plan = planner.build_plan([resource({"payload": None})], {"memory": handler})
		self.assertEqual(plan.changes[0].action, "create")
		handler.compare.assert_not_called()

	def test_document_type_is_not_registered_by_the_comparison_foundation(self):
		parsed, errors = parse_manifest(
			{"policy": "managed", "resources": [{"type": "document", "spec": {}}]},
			"app",
			"test.json",
			{"memory": StructuredMemoryHandler()},
		)
		self.assertEqual(parsed, [])
		self.assertIn("unknown resource type 'document'", errors[0])

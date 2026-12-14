from copy import deepcopy
from decimal import Decimal
from unittest import TestCase

from frappe_provisioning.engine.json_values import dumps, loads
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.child_tables import reconcile, table_errors
from frappe_provisioning.handlers.document_fields import normalize


def table(strategy="merge", rows=None, key=None):
	return {"strategy": strategy, "key": key or ["code"], "rows": rows if rows is not None else []}


class TestChildTables(TestCase):
	def setUp(self):
		self.types = {"code": "Data", "group": "Data", "value": "Int", "payload": "JSON"}

	def test_merge_preserves_position_and_only_updates_declared_fields(self):
		current = [{"code": "b", "value": 1, "keep": "b"}, {"code": "a", "value": 1, "keep": "a"}]
		spec = table(rows=[{"code": "a", "value": 2}, {"code": "c", "value": 3}])
		change = reconcile(spec, current, self.types)
		self.assertEqual(change.rows, [(0, {}), (1, {"value": 2}), (None, {"code": "c", "value": 3})])
		self.assertNotIn("keep", repr(change))
		self.assertEqual(change.details["remove"], [])
		self.assertNotIn("order", change.details)

	def test_replace_defines_membership_and_order_without_resetting_matched_fields(self):
		current = [{"code": "b", "value": 1}, {"code": "a", "value": 1}, {"code": "removed"}]
		spec = table("replace", [{"code": "a", "value": 2}, {"code": "b"}])
		change = reconcile(spec, current, self.types)
		self.assertEqual(change.rows, [(1, {"value": 2}), (0, {})])
		self.assertEqual(change.details["remove"], [{"code": "removed"}])
		self.assertEqual(change.details["order"], [{"code": "a"}, {"code": "b"}])

	def test_append_ignores_differing_values_on_existing_rows(self):
		current = [{"code": "a", "value": 1}]
		spec = table("append", [{"code": "a", "value": 2}, {"code": "b", "value": 3}])
		change = reconcile(spec, current, self.types)
		self.assertEqual(change.rows, [(0, {}), (None, {"code": "b", "value": 3})])
		self.assertEqual(change.details["update"], [])
		self.assertFalse(
			reconcile(table("append", [{"code": "a", "value": 99}]), current, self.types).changed
		)

	def test_empty_rows_only_clear_with_explicit_replace(self):
		for strategy in ("merge", "append", "replace"):
			with self.subTest(strategy=strategy):
				change = reconcile(table(strategy), [{"code": "a"}], self.types)
				self.assertEqual(change.changed, strategy == "replace")
				self.assertEqual(change.rows, [] if strategy == "replace" else [(0, {})])

	def test_composite_keys_are_scoped_to_all_key_fields(self):
		current = [{"code": "a", "group": "x", "value": 1}, {"code": "a", "group": "y", "value": 2}]
		spec = table(rows=[{"code": "a", "group": "y", "value": 3}], key=["code", "group"])
		self.assertEqual(reconcile(spec, current, self.types).rows, [(0, {}), (1, {"value": 3})])

	def test_normalized_keys_detect_ambiguity_and_numeric_equivalence(self):
		for current, declared in [
			([{"value": 1}, {"value": 1.0}], []),
			([], [{"value": 1}, {"value": 1.0}]),
		]:
			with self.subTest(current=current), self.assertRaisesRegex(ProvisioningError, "duplicate"):
				reconcile(table(rows=declared, key=["value"]), current, self.types)
		self.assertFalse(
			reconcile(table(rows=[{"value": 1.0}], key=["value"]), [{"value": 1}], self.types).changed
		)

	def test_missing_keys_in_declared_and_existing_rows_fail(self):
		for value in (None, "", [], {}):
			for current, rows in (([{"code": value}], []), ([], [{"code": value}])):
				with self.subTest(value=value), self.assertRaises(ProvisioningError):
					reconcile(table(rows=rows), current, self.types)

	def test_nested_json_uses_structured_comparison(self):
		current = [{"code": "a", "payload": '{"b":2,"a":true}'}]
		self.assertFalse(
			reconcile(
				table(rows=[{"code": "a", "payload": {"a": True, "b": 2}}]), current, self.types
			).changed
		)
		self.assertTrue(
			reconcile(table(rows=[{"code": "a", "payload": {"a": 1, "b": 2}}]), current, self.types).changed
		)

	def test_strategy_order_rules_are_stable(self):
		current = [{"code": "b"}, {"code": "a"}]
		for strategy in ("replace", "merge", "append"):
			with self.subTest(strategy=strategy):
				change = reconcile(table(strategy, [{"code": "a"}, {"code": "b"}]), current, self.types)
				self.assertEqual(change.changed, strategy == "replace")

	def test_inputs_and_operation_values_are_independent(self):
		current = [{"code": "a", "payload": {"old": 1}}]
		spec = table(rows=[{"code": "a", "payload": {"new": 2}}, {"code": "b", "payload": []}])
		original = deepcopy((spec, current))
		change = reconcile(spec, current, self.types)
		change.rows[0][1]["payload"]["new"] = 3
		change.rows[1][1]["payload"].append(4)
		self.assertEqual((spec, current), original)

	def test_invalid_contracts_are_rejected(self):
		for tables in (
			[],
			{"rows": []},
			{"rows": {}},
			{"rows": table("invalid")},
			{"rows": {**table(), "key": []}},
			{"rows": {**table(), "key": [{}]}},
			{"rows": table(key=["code", "code"])},
			{"rows": {**table(), "rows": {}}},
			{"rows": table(rows=[{"code": "a", "name": "x"}])},
			{"rows": table(rows=[{}])},
			{"rows": {**table(), "unknown": 1}},
			{"rows": table(rows=[{"code": "a", "idx": 1}])},
		):
			with self.subTest(tables=tables):
				self.assertTrue(table_errors(tables))
		self.assertEqual(table_errors({"rows": table(rows=[{"code": "a", "payload": {"nested": []}}])}), [])


class TestStoredNumbers(TestCase):
	def test_numeric_strings_are_allowed_only_for_storage(self):
		for kind in ("Int", "Long Int", "Float", "Currency", "Percent", "Duration", "Rating"):
			with self.subTest(kind=kind):
				self.assertEqual(normalize(kind, "7", stored=True), 7)
				self.assertEqual(normalize(kind, "", stored=True), 0)
				with self.assertRaises(ProvisioningError):
					normalize(kind, "7")
				for value in ("bad", "NaN", "Infinity"):
					with self.assertRaises(ProvisioningError):
						normalize(kind, value, stored=True)


class TestExactDecimals(TestCase):
	def test_json_roundtrip_preserves_numbers_and_escapes(self):
		value = loads('{"amount":100000000000.000001,"json":[0.1,true,null,"quote\\""]}')
		self.assertEqual(value["amount"], Decimal("100000000000.000001"))
		self.assertEqual(loads(dumps(value)), value)
		self.assertIn("100000000000.000001", dumps(value))
		for text in ("NaN", "Infinity", "-Infinity"):
			with self.assertRaises(ValueError):
				loads(text)

	def test_decimal_drift_and_distinct_row_keys_are_preserved(self):
		first = Decimal("100000000000.000001")
		second = Decimal("100000000000.000002")
		self.assertNotEqual(normalize("Currency", first), normalize("Currency", second))
		self.assertNotEqual(normalize("Currency", first), normalize("Currency", 100000000000))
		result = reconcile(table(key=["value"]), [{"value": first}, {"value": second}], {"value": "Currency"})
		self.assertFalse(result.changed)
		spec = table(rows=[{"code": "a", "value": second}])
		result = reconcile(spec, [{"code": "a", "value": first}], {"code": "Data", "value": "Currency"})
		self.assertTrue(result.changed)

	def test_json_decimal_numbers_compare_by_numeric_value(self):
		spec = table(rows=[{"code": "a", "payload": loads('{"value":0.1}')}])
		current = [{"code": "a", "payload": '{"value":0.1}'}]
		self.assertFalse(reconcile(spec, current, {"code": "Data", "payload": "JSON"}).changed)

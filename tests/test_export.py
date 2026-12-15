from copy import deepcopy
from decimal import Decimal
from unittest import TestCase

from frappe_provisioning.api import export_resources
from frappe_provisioning.engine.export import ExportedSpec
from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.json_values import dumps, loads
from frappe_provisioning.engine.resource import ProvisioningError


class ExportHandler(Handler):
	resource_type = "memory"
	identity_fields = ("name",)

	def __init__(self):
		self.reads = []

	def key(self, spec):
		return spec["name"]

	def export(self, selector, *, fields, tables=None):
		self.reads.append(deepcopy(selector))
		return ExportedSpec(
			{"name": selector["name"], **dict.fromkeys(fields, Decimal("1.234567890123456789"))},
			("Memory", selector["name"]),
		)


class TestExport(TestCase):
	def setUp(self):
		self.handler = ExportHandler()
		self.handlers = {"memory": self.handler}
		self.selection = {
			"resources": [{"type": "memory", "selector": {"name": "one"}, "fields": ["amount"]}]
		}

	def export(self, selection=None, **kwargs):
		return export_resources(
			self.selection if selection is None else selection,
			policy="managed",
			handlers=self.handlers,
			**kwargs,
		)

	def test_export_is_explicit_deterministic_and_decimal_safe(self):
		before = deepcopy(self.selection)
		result = self.export()
		self.assertEqual(result["policy"], "managed")
		self.assertEqual(self.selection, before)
		self.assertEqual(result, self.export())
		self.assertEqual(loads(dumps(result)), result)
		self.assertIn("1.234567890123456789", dumps(result))

	def test_policy_is_required_and_existing_policies_are_preserved(self):
		for policy in ("default", "managed", "validate"):
			self.assertEqual(
				export_resources(self.selection, policy=policy, handlers=self.handlers)["policy"], policy
			)
		for policy in (None, "absent", True, []):
			with self.subTest(policy=policy), self.assertRaises(ProvisioningError):
				export_resources(self.selection, policy=policy, handlers=self.handlers)

	def test_invalid_dependencies_fail_before_any_handler_reads(self):
		for extra in (
			{"depends_on": ["missing"]},
			{"id": "one", "depends_on": ["one"]},
			{"depends_on": ["app:one"]},
		):
			selection = deepcopy(self.selection)
			selection["resources"][0].update(extra)
			with self.assertRaises(ProvisioningError):
				self.export(selection)
		self.assertEqual(self.handler.reads, [])

	def test_explicit_ids_and_dependencies_are_preserved(self):
		selection = deepcopy(self.selection)
		selection["resources"][0]["id"] = "first"
		selection["resources"].append(
			{
				"type": "memory",
				"selector": {"name": "two"},
				"fields": [],
				"id": "second",
				"depends_on": ["first"],
			}
		)
		result = self.export(selection)
		self.assertEqual(result["resources"][1]["depends_on"], ["first"])

	def test_credentials_duplicate_fields_and_invalid_shapes_fail_before_reads(self):
		for value in (None, "amount", ["api_secret"], ["custom_access_token"], ["amount", "amount"], [1]):
			selection = deepcopy(self.selection)
			selection["resources"][0]["fields"] = value
			with self.assertRaises(ProvisioningError):
				self.export(selection)
		self.assertEqual(self.handler.reads, [])
		with self.assertRaises(ProvisioningError):
			self.export({"resources": [], "unknown": 1})

	def test_duplicate_targets_and_unsupported_handlers_fail(self):
		selection = deepcopy(self.selection)
		selection["resources"] *= 2
		with self.assertRaisesRegex(ProvisioningError, "duplicate"):
			self.export(selection)
		with self.assertRaisesRegex(ProvisioningError, "not supported"):
			Handler().export({}, fields=[])

	def test_sensitive_nested_values_are_not_returned(self):
		self.handler.export = lambda *a, **k: {"name": "one", "payload": {"api_secret": "never-export"}}
		with self.assertRaises(ProvisioningError) as error:
			self.export()
		self.assertNotIn("never-export", str(error.exception))

	def test_object_key_order_does_not_change_serialized_export(self):
		self.handler.export = lambda *a, **k: {"name": "one", "payload": {"b": 1, "a": 2}}
		first = dumps(self.export())
		self.handler.export = lambda *a, **k: {"payload": {"a": 2, "b": 1}, "name": "one"}
		self.assertEqual(dumps(self.export()), first)

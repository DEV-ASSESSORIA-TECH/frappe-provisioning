from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from frappe_provisioning.api import ManifestSource, Provisioner
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.tests.utils import MemoryHandler


class TestEmbeddedAPI(TestCase):
	def setUp(self):
		self.root = Path(self.enterContext(TemporaryDirectory()))
		self.file = self.root / "manifest.json"
		self.file.write_text(
			'{"policy":"managed","resources":[{"type":"memory","id":"value","spec":{"name":"value","label":"first"}}]}'
		)
		self.handler = MemoryHandler()
		self.provisioner = Provisioner(
			manifests=[ManifestSource("consumer", self.root, ("manifest.json",))],
			handlers={"memory": self.handler},
		)

	def test_plan_is_read_only_and_apply_replans_with_fresh_manifests(self):
		plan = self.provisioner.plan()
		self.assertEqual(len(plan.writes), 1)
		self.assertFalse(self.handler.store)
		self.file.write_text(self.file.read_text().replace("first", "second"))
		result = self.provisioner.apply()
		self.assertEqual(result.writes[0].resource.spec["label"], "second")
		self.assertEqual(self.handler.store["value"]["label"], "second")
		self.assertFalse(self.provisioner.plan().writes)

	def test_missing_cross_consumer_dependency_blocks_before_reads(self):
		self.file.write_text(self.file.read_text().replace('"id":"value"', '"depends_on":["other:value"]'))
		with patch.object(self.handler, "read", side_effect=AssertionError("read before validation")):
			with self.assertRaisesRegex(ProvisioningError, "does not exist"):
				self.provisioner.apply()
		self.assertFalse(self.handler.store)

	def test_violations_block_all_writes(self):
		self.file.write_text(self.file.read_text().replace('"managed"', '"validate"'))
		with self.assertRaisesRegex(ProvisioningError, "violations"):
			self.provisioner.apply()
		self.assertFalse(self.handler.store)

	def test_invalid_sources_and_handlers_fail_at_configuration(self):
		for manifests, handlers in (
			(["path"], {}),
			([], {"different": self.handler}),
			([], {"memory": object()}),
		):
			with self.subTest(manifests=manifests), self.assertRaises(ProvisioningError):
				Provisioner(manifests=manifests, handlers=handlers)

	def test_configurations_do_not_share_handler_registry(self):
		other = Provisioner(manifests=self.provisioner.manifests, handlers={"memory": MemoryHandler()})
		self.provisioner.apply()
		self.assertEqual(len(other.plan().writes), 1)

	def test_last_plan_retains_failed_execution_and_resets_on_planning_error(self):
		self.assertIsNone(self.provisioner.last_plan)
		error = RuntimeError("native failure")
		with patch.object(self.handler, "create", side_effect=error):
			with self.assertRaises(RuntimeError) as raised:
				self.provisioner.apply()
		self.assertIs(raised.exception, error)
		self.assertEqual(self.provisioner.last_plan.execution.status, "failed")
		self.assertEqual(self.provisioner.last_plan.applied, [])
		self.file.write_text("invalid json")
		with self.assertRaises(ProvisioningError):
			self.provisioner.apply()
		self.assertIsNone(self.provisioner.last_plan)

	def test_last_plan_is_the_successful_return_value(self):
		result = self.provisioner.apply()
		self.assertIs(self.provisioner.last_plan, result)
		self.assertEqual(result.execution.status, "completed")

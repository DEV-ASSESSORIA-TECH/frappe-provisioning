from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from frappe_provisioning.engine.manifest import ManifestSource, load_manifest_sources
from frappe_provisioning.engine.registry import build_handlers
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.tests.utils import MemoryHandler


class TestExplicitSources(TestCase):
	def setUp(self):
		self.root = Path(self.enterContext(TemporaryDirectory()))
		self.handlers = {"memory": MemoryHandler()}

	def load(self, paths=("manifest.json",)):
		return load_manifest_sources([ManifestSource("consumer", self.root, paths)], self.handlers)

	def test_explicit_loading_preserves_precision_and_source(self):
		(self.root / "manifest.json").write_text(
			'{"policy":"managed","resources":[{"type":"memory","spec":{"name":"value","amount":1.000000000000000001}}]}'
		)
		resources = self.load()
		self.assertEqual(resources[0].spec["amount"], Decimal("1.000000000000000001"))
		self.assertEqual(str(resources[0].source), "consumer:manifest.json#0")

	def test_unknown_paths_and_non_string_entries_fail(self):
		for paths in (("missing",), (4,), ("../escape.json",)):
			with self.subTest(paths=paths), self.assertRaises(ProvisioningError):
				self.load(paths)

	def test_symlinks_cannot_escape_directory_or_file_sources(self):
		outside = Path(self.enterContext(TemporaryDirectory())) / "outside.json"
		outside.write_text('{"resources":[]}')
		(self.root / "linked.json").symlink_to(outside)
		for paths in ((".",), ("linked.json",)):
			with self.subTest(paths=paths), self.assertRaisesRegex(ProvisioningError, "outside the app"):
				self.load(paths)

	def test_duplicate_declarations_are_rejected(self):
		(self.root / "manifest.json").write_text(
			'{"policy":"managed","resources":[{"type":"memory","spec":{"name":"value"}}]}'
		)
		with self.assertRaisesRegex(ProvisioningError, "already declared"):
			self.load(("manifest.json", "manifest.json"))

	def test_registry_consolidates_identical_paths_and_rejects_conflicts(self):
		path = "frappe_provisioning.tests.utils.MemoryHandler"
		handlers = build_handlers([("first", {"memory": path}), ("second", {"memory": [path]})])
		self.assertIsInstance(handlers["memory"], MemoryHandler)
		with self.assertRaisesRegex(ProvisioningError, "registered by both"):
			build_handlers([("first", {"memory": path}), ("second", {"memory": "other.Handler"})])

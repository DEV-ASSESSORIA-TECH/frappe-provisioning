from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import frappe

from frappe_provisioning import engine
from frappe_provisioning.engine import policies
from frappe_provisioning.engine.manifest import get_manifest_files, load_resources
from frappe_provisioning.engine.registry import get_handlers
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.custom_field import CustomFieldHandler
from frappe_provisioning.tests.integration import IntegrationTestCase

APP = "frappe_provisioning"
CUSTOM_FIELD = "frappe_provisioning.handlers.custom_field.CustomFieldHandler"


PROVISIONING_HOOKS = ("provisioning_handlers", "provisioning_manifests")


def fake_hooks(declared: dict[str, dict]):
	"""Serve the provisioning hooks from `declared` ({app: {hook: value}}); every other hook is real.

	Both installed apps (`frappe` and this one) can declare hooks this way.
	"""
	real_get_hooks = frappe.get_hooks

	def get_hooks(hook=None, default="_KEEP_DEFAULT_LIST", app_name=None):
		if hook in PROVISIONING_HOOKS:
			return declared.get(app_name, {}).get(hook)
		return real_get_hooks(hook, default, app_name)

	return patch("frappe.get_hooks", side_effect=get_hooks)


class TestRegistry(IntegrationTestCase):
	def test_registers_installed_handlers(self):
		with fake_hooks({APP: {"provisioning_handlers": {"custom_field": [CUSTOM_FIELD]}}}):
			handlers = get_handlers()
		self.assertIsInstance(handlers["custom_field"], CustomFieldHandler)

	def test_type_registered_by_two_apps(self):
		declared = {"provisioning_handlers": {"custom_field": [CUSTOM_FIELD]}}
		other = {"provisioning_handlers": {"custom_field": ["frappe_provisioning.tests.utils.MemoryHandler"]}}
		with fake_hooks({APP: declared, "frappe": other}):
			with self.assertRaisesRegex(ProvisioningError, "registered by both"):
				get_handlers()

	def test_handler_must_declare_its_type(self):
		declared = {"provisioning_handlers": {"other": [CUSTOM_FIELD]}}
		with fake_hooks({APP: declared}):
			with self.assertRaisesRegex(ProvisioningError, "declares resource_type 'custom_field'"):
				get_handlers()

	def test_handler_must_be_a_handler(self):
		declared = {"provisioning_handlers": {"custom_field": ["frappe.get_doc"]}}
		with fake_hooks({APP: declared}):
			with self.assertRaisesRegex(ProvisioningError, "is not a Handler subclass"):
				get_handlers()

	def test_handler_that_cannot_be_loaded(self):
		declared = {"provisioning_handlers": {"custom_field": ["frappe_provisioning.no_such_module.Handler"]}}
		with fake_hooks({APP: declared}):
			with self.assertRaisesRegex(ProvisioningError, "cannot load"):
				get_handlers()


class TestManifestDiscovery(IntegrationTestCase):
	def tearDown(self):
		# Creating a custom field alters the table, which commits on MariaDB: the deletion must commit too.
		frappe.delete_doc("Custom Field", "ToDo-provisioning_test_hook", force=True, ignore_missing=True)
		frappe.db.commit()

	def test_directory_files_in_name_order(self):
		with fake_hooks({APP: {"provisioning_manifests": ["tests/manifests"]}}):
			files = get_manifest_files()
		self.assertEqual([file.name for _, file in files], ["a_fields.json", "b_empty.json"])

	def test_single_file(self):
		with fake_hooks({APP: {"provisioning_manifests": ["tests/manifests/b_empty.json"]}}):
			files = get_manifest_files()
		self.assertEqual([file.name for _, file in files], ["b_empty.json"])

	def test_missing_path(self):
		with fake_hooks({APP: {"provisioning_manifests": ["tests/no_such_dir"]}}):
			with self.assertRaisesRegex(ProvisioningError, "does not exist"):
				get_manifest_files()

	def test_path_outside_the_app(self):
		with fake_hooks({APP: {"provisioning_manifests": ["../frappe_provisioning/hooks.py"]}}):
			get_manifest_files()  # still inside the app
		with fake_hooks({APP: {"provisioning_manifests": ["../../sites"]}}):
			with self.assertRaisesRegex(ProvisioningError, "is outside the app"):
				get_manifest_files()

	def test_path_must_be_a_string(self):
		with fake_hooks({APP: {"provisioning_manifests": [{"path": "manifests"}]}}):
			with self.assertRaisesRegex(ProvisioningError, "must be a string"):
				get_manifest_files()

	def test_plan_and_apply_from_hooks(self):
		declared = {
			APP: {
				"provisioning_handlers": {"custom_field": [CUSTOM_FIELD]},
				"provisioning_manifests": ["tests/manifests"],
			}
		}
		with fake_hooks(declared):
			plan = engine.plan()
			self.assertEqual([c.action for c in plan.changes], [policies.CREATE])
			self.assertEqual(str(plan.changes[0].resource.source), f"{APP}:tests/manifests/a_fields.json#0")
			self.assertFalse(frappe.db.exists("Custom Field", "ToDo-provisioning_test_hook"))

			engine.apply()
			self.assertTrue(frappe.db.exists("Custom Field", "ToDo-provisioning_test_hook"))
			self.assertEqual(engine.plan().writes, [])


class TestManifestPaths(TestCase):
	def test_directory_file_symlinks_cannot_escape_and_are_rechecked_before_reads(self):
		with TemporaryDirectory(prefix="provisioning-paths-") as directory:
			base = Path(directory)
			app = base / "app"
			(app / "manifests").mkdir(parents=True)
			external = base / "outside.json"
			external.write_text('{"resources":[]}')
			internal = app / "internal.json"
			internal.write_text('{"resources":[]}')
			link = app / "manifests" / "linked.json"
			link.symlink_to(external)
			with (
				patch("frappe.get_installed_apps", return_value=["app"]),
				patch("frappe.get_app_path", return_value=str(app)),
				patch("frappe.get_hooks", return_value=["manifests"]),
			):
				with self.assertRaisesRegex(ProvisioningError, "outside the app"):
					get_manifest_files()
				link.unlink()
				link.symlink_to(internal)
				files = get_manifest_files()
				self.assertEqual(len(files), 1)
				self.assertEqual(load_resources({}), [])
				link.unlink()
				link.symlink_to(external)
				with patch("frappe_provisioning.engine.manifest.get_manifest_files", return_value=files):
					with self.assertRaisesRegex(ProvisioningError, "outside the app"):
						load_resources({})

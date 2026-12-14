from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import frappe

from frappe_provisioning.api import Provisioner, default_handlers
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.document import DocumentHandler
from frappe_provisioning.tests.integration import IntegrationTestCase


class TestNativeEmbeddedAPI(IntegrationTestCase):
	def test_admission_is_explicit_isolated_and_legacy_remains_supported(self):
		first = default_handlers(admitted_doctypes=["ToDo"])
		second = default_handlers()
		for kind in ("document", "singleton"):
			self.assertEqual(first[kind].admitted_doctypes, ("ToDo",))
			self.assertEqual(second[kind].admitted_doctypes, ())
		legacy = DocumentHandler()
		self.assertIsNone(legacy.admitted_doctypes)
		original = frappe.get_hooks
		with patch(
			"frappe.get_hooks",
			side_effect=lambda hook=None, *args, **kwargs: ["ToDo"]
			if hook == "provisioning_document_doctypes"
			else original(hook, *args, **kwargs),
		):
			legacy.schema({"doctype": "ToDo", "identity": {"name": "unused"}, "fields": {"description": "x"}})
			with self.assertRaisesRegex(ProvisioningError, "not admitted"):
				second["document"].schema({"doctype": "ToDo", "identity": {"name": "unused"}, "fields": {}})

	def test_from_apps_reads_only_selected_consumer_hooks(self):
		with TemporaryDirectory() as directory:
			root = Path(directory)
			(root / "manifest.json").write_text(
				'{"policy":"managed","resources":[{"type":"memory","spec":{"name":"value"}}]}'
			)
			calls = []

			def hooks(hook, app_name=None):
				calls.append((hook, app_name))
				self.assertEqual(app_name, "frappe")
				return {
					"provisioning_manifests": ["manifest.json"],
					"provisioning_document_doctypes": ["ToDo"],
					"provisioning_handlers": {"memory": ["frappe_provisioning.tests.utils.MemoryHandler"]},
				}[hook]

			with (
				patch("frappe.get_hooks", side_effect=hooks),
				patch("frappe.get_app_path", return_value=directory),
			):
				provisioner = Provisioner.from_apps("frappe")
				self.assertEqual(len(provisioner.plan().writes), 1)
			self.assertEqual({app for _, app in calls}, {"frappe"})
			self.assertEqual(provisioner.handlers["document"].admitted_doctypes, ("ToDo",))
			self.assertEqual(
				set(provisioner.handlers),
				{"document", "singleton", "custom_field", "property_setter", "memory"},
			)

	def test_unknown_app_rejected_without_hook_discovery(self):
		with patch("frappe.get_hooks", side_effect=AssertionError("hooks read for unknown app")):
			with self.assertRaisesRegex(ProvisioningError, "not installed"):
				Provisioner.from_apps("not_installed")

	def test_selection_keeps_installation_order(self):
		from frappe_provisioning.engine.discovery import installed_apps

		with patch("frappe.get_installed_apps", return_value=["first", "second"]):
			self.assertEqual(installed_apps(("second", "first")), ["first", "second"])


class LegacyDocumentHandler(DocumentHandler):
	def __init__(self):
		self.legacy_constructor = True


class TestLegacyHandlerFactory(IntegrationTestCase):
	def test_no_argument_subclass_keeps_legacy_default_and_can_be_scoped(self):
		from frappe_provisioning.api import native_factory

		self.assertIsNone(LegacyDocumentHandler().admitted_doctypes)
		scoped = native_factory(("ToDo",))(LegacyDocumentHandler)
		self.assertTrue(scoped.legacy_constructor)
		self.assertEqual(scoped.admitted_doctypes, ("ToDo",))

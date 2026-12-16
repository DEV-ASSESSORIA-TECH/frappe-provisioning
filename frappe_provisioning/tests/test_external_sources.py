import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import frappe

from frappe_provisioning.api import Provisioner, format_json_report
from frappe_provisioning.engine.discovery import configured_sources
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.tests.integration import IntegrationTestCase

ROLE = "External Source Test Role"


class TestConfiguredSources(IntegrationTestCase):
	def setUp(self):
		self.addCleanup(frappe.db.rollback)
		self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
		self.write(
			"provisioning.json",
			{
				"format_version": 1,
				"name": "test_environment",
				"groups": [
					{"path": "access"},
					{"path": "missing_app", "requires_apps": ["not_installed_app"], "when_missing": "skip"},
				],
				"document_doctypes": ["Role"],
			},
		)
		self.write(
			"access/roles/role.json",
			{
				"policy": "managed",
				"resources": [
					{
						"type": "document",
						"id": "role",
						"spec": {
							"doctype": "Role",
							"identity": {"fields": {"role_name": ROLE}},
							"fields": {"desk_access": 1},
						},
					}
				],
			},
		)
		self.write("missing_app/ignored.json", {"resources": "not read"})

	def write(self, relative, content):
		path = self.root / relative
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text(json.dumps(content))

	def configure(self, sources):
		return patch.dict(frappe.conf, {"provisioning_sources": sources})

	def test_site_sources_follow_installed_apps_and_admit_their_doctypes(self):
		with self.configure([{"path": str(self.root)}]):
			self.assertEqual(Provisioner.from_apps().manifests[-1].app, "test_environment")
			provisioner = Provisioner.from_apps("test_environment")
			self.assertEqual(provisioner.handlers["document"].admitted_doctypes, ("Role",))
			plan = provisioner.plan()
			self.assertEqual([change.action for change in plan.writes], ["create"])
			self.assertFalse(frappe.db.exists("Role", ROLE))
			provisioner.apply()
		self.assertEqual(frappe.db.get_value("Role", ROLE, "desk_access"), 1)
		report = json.loads(format_json_report(plan, operation="plan"))
		self.assertEqual(report["changes"][0]["source"]["app"], "test_environment")
		self.assertEqual(report["changes"][0]["source"]["path"], "access/roles/role.json")
		self.assertEqual(
			report["sources"][0]["groups"][1],
			{
				"path": "missing_app",
				"status": "skipped",
				"requires_apps": ["not_installed_app"],
				"missing_apps": ["not_installed_app"],
			},
		)

	def test_selection_accepts_source_names(self):
		with self.configure([{"path": str(self.root)}]):
			only = Provisioner.from_apps("test_environment")
			self.assertEqual([source.app for source in only.manifests], ["test_environment"])
			apps = Provisioner.from_apps("frappe")
			self.assertEqual(apps.sources, ())
			with self.assertRaisesRegex(ProvisioningError, "not installed or configured as sources: other"):
				Provisioner.from_apps("other")
		self.assertEqual(Provisioner.from_apps().sources, ())

	def test_configuration_errors(self):
		for declared, expected in (
			({"path": str(self.root)}, "must be a list"),
			([str(self.root)], r"provisioning_sources\[0\] must be an object"),
			([{"path": str(self.root), "branch": "main"}], "only 'path'"),
			(
				[{"path": str(self.root)}, {"path": str(self.root)}],
				"declares source 'test_environment' twice",
			),
			([{"path": "relative"}], "must be absolute"),
		):
			with self.subTest(declared=declared), self.configure(declared):
				with self.assertRaisesRegex(ProvisioningError, expected):
					configured_sources()

	def test_bench_app_names_are_reserved(self):
		with (
			self.configure([{"path": str(self.root)}]),
			patch("frappe_provisioning.engine.discovery.bench_apps", return_value=["test_environment"]),
		):
			with self.assertRaisesRegex(ProvisioningError, "is an app name"):
				configured_sources()

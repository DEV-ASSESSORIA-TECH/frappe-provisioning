"""Exercise a wheel-only installation on a disposable Frappe site."""

import argparse
import json
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

import frappe

import frappe_provisioning
from frappe_provisioning.api import ManifestSource, Provisioner, default_handlers
from frappe_provisioning.tests.document_fixtures import create_schema, delete_schema

PARENT = "Provisioning Embedded Parent"
CHILD = "Provisioning Embedded Row"
SINGLE = "Provisioning Embedded Single"
SINGLE_CHILD = "Provisioning Embedded Single Row"


def check(site):
	frappe.init(site)
	connected = False
	created = []
	try:
		frappe.connect()
		connected = True
		frappe.set_user("Administrator")
		if (
			"frappe_provisioning" in frappe.get_installed_apps()
			or "frappe_provisioning" in frappe.get_all_apps()
		):
			raise AssertionError("embedded validation requires an unregistered provisioning package")
		if "site-packages" not in Path(frappe_provisioning.__file__).parts:
			raise AssertionError("embedded validation must import the installed wheel")
		for parent, child, single in ((PARENT, CHILD, False), (SINGLE, SINGLE_CHILD, True)):
			create_schema(parent, child, single=single, module="Core")
			created.append((parent, child))
		provisioner = Provisioner.from_apps("provisioning_consumer")
		if len(provisioner.plan().writes) != 4:
			raise AssertionError("consumer hooks did not discover schema and dependent resources")
		if any(frappe.get_meta(name).get_field("provisioning_marker") for name in (PARENT, SINGLE)):
			raise AssertionError("planning changed cached metadata")
		if frappe.db.exists("Custom Field", {"dt": PARENT, "fieldname": "provisioning_marker"}):
			raise AssertionError("planning wrote a Custom Field")
		if provisioner.apply().unstable or provisioner.plan().writes:
			raise AssertionError("hook provisioning is not stable and idempotent")
		frappe.db.commit()
		for kind, doctype in (("document", PARENT), ("singleton", SINGLE)):
			for strategy in ("replace", "merge", "append"):
				spec = {
					"doctype": doctype,
					"fields": {"note": strategy},
					"tables": {
						"rows": {
							"strategy": strategy,
							"key": ["code"],
							"rows": [{"code": "a", "value": 3}, {"code": strategy, "value": 4}],
						}
					},
				}
				if kind == "document":
					spec["identity"] = {"fields": {"external_key": "embedded"}}
				with TemporaryDirectory() as directory:
					root = Path(directory)
					(root / "resource.json").write_text(
						json.dumps({"policy": "managed", "resources": [{"type": kind, "spec": spec}]})
					)
					explicit = Provisioner(
						manifests=[ManifestSource("provisioning_consumer", root, ("resource.json",))],
						handlers=default_handlers(admitted_doctypes=[PARENT, SINGLE]),
					)
					if explicit.apply().unstable or explicit.plan().writes:
						raise AssertionError(f"{kind} {strategy} is not idempotent")
					frappe.db.rollback()
		frappe.set_user("Guest")
		try:
			provisioner.plan()
		except frappe.PermissionError:
			pass
		else:
			raise AssertionError("native read permissions were bypassed")
		print(
			"Embedded wheel validation passed: consumer hooks, schema dependencies, native permissions, documents, Singles and child strategies"
		)
	finally:
		if connected:
			frappe.set_user("Administrator")
			frappe.db.rollback()
			for parent, child in reversed(created):
				frappe.delete_doc(
					"Custom Field", f"{parent}-provisioning_marker", force=True, ignore_missing=True
				)
				delete_schema(parent, child)
		frappe.destroy()


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--site", required=True)
	args = parser.parse_args()
	with chdir(Path.cwd() / "sites"):
		check(args.site)

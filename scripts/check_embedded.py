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


def check_execution_failure():
	"""Force native MariaDB DDL failure and inspect the library caller's retained plan."""
	fieldname = "provisioning_failure"
	handlers = default_handlers(admitted_doctypes=[PARENT])
	spec = {"dt": PARENT, "fieldname": fieldname, "fieldtype": "Data", "label": "Failure test"}
	handlers["custom_field"].create(spec)
	frappe.get_doc(
		{"doctype": PARENT, "external_key": "failure-existing", fieldname: "not-a-number"}
	).insert()
	frappe.db.commit()
	frappe.delete_doc("Custom Field", f"{PARENT}-{fieldname}")
	frappe.db.commit()
	entries = [
		{
			"id": "seed",
			"type": "document",
			"spec": {
				"doctype": PARENT,
				"identity": {"fields": {"external_key": "failure-seed"}},
				"fields": {"note": "seed before DDL"},
			},
		},
		{
			"id": "schema",
			"type": "custom_field",
			"depends_on": ["seed"],
			"spec": {**spec, "fieldtype": "Int"},
		},
	]
	with TemporaryDirectory() as directory:
		root = Path(directory)
		(root / "failure.json").write_text(json.dumps({"policy": "managed", "resources": entries}))
		provisioner = Provisioner(
			manifests=[ManifestSource("provisioning_consumer", root, ("failure.json",))], handlers=handlers
		)
		try:
			provisioner.apply()
		except Exception as error:
			conversion = error
			while conversion is not None and (
				not conversion.args or conversion.args[0] not in (1265, 1292, 1366)
			):
				conversion = conversion.__cause__ or conversion.__context__
			if conversion is None:
				raise
		else:
			raise AssertionError("native DDL was expected to fail")
		frappe.db.rollback()
		plan = provisioner.last_plan
		if (
			plan.execution.status != "failed"
			or plan.execution.stage != "apply"
			or not plan.execution.schema_attempted
		):
			raise AssertionError("failed schema execution lost its state")
		if [change.resource.id for change in plan.applied] != ["seed"]:
			raise AssertionError("completed data batch was not retained")
		if [change.resource.id for change in plan.execution.current_batch] != ["schema"]:
			raise AssertionError("failed schema batch was not retained")
		if not frappe.db.exists(PARENT, {"external_key": "failure-seed"}) or not frappe.db.exists(
			"Custom Field", f"{PARENT}-{fieldname}"
		):
			raise AssertionError("expected native pre-DDL commit was not observed")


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
		result = provisioner.apply()
		if provisioner.last_plan is not result or result.execution.status != "completed":
			raise AssertionError("successful embedded execution lost its plan")
		if result.unstable or provisioner.plan().writes:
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
		from frappe_provisioning.tests.automation_fixtures import check_automation
		from frappe_provisioning.tests.locking_fixtures import check_locking
		from frappe_provisioning.tests.state_fixtures import (
			SQLiteHistoryStore,
			SQLiteStateStore,
			check_all_types,
			check_history_flow,
			check_history_interruption,
			check_state,
			check_state_failure,
		)

		with TemporaryDirectory() as state_directory:
			store = SQLiteStateStore(Path(state_directory) / "claims.sqlite")
			check_state(store)
			check_all_types(store)
			check_state_failure(store)
		with TemporaryDirectory() as history_directory:
			history_store = SQLiteHistoryStore(Path(history_directory) / "history.sqlite")
			check_history_flow(history_store)
			check_state_failure(history_store)
			check_history_interruption(history_store)
		check_automation()
		check_locking()
		check_execution_failure()
		frappe.set_user("Guest")
		try:
			provisioner.plan()
		except frappe.PermissionError:
			pass
		else:
			raise AssertionError("native read permissions were bypassed")
		print(
			"Embedded wheel validation passed: consumer hooks, schema dependencies, partial DDL diagnostics, native permissions, documents, Singles and child strategies"
		)
	finally:
		if connected:
			frappe.set_user("Administrator")
			frappe.db.rollback()
			for parent, child in reversed(created):
				for fieldname in ("provisioning_marker", "provisioning_failure"):
					frappe.delete_doc(
						"Custom Field", f"{parent}-{fieldname}", force=True, ignore_missing=True
					)
				delete_schema(parent, child)
		frappe.destroy()


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--site", required=True)
	args = parser.parse_args()
	with chdir(Path.cwd() / "sites"):
		check(args.site)

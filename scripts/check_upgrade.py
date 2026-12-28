"""Check, on a disposable site, that a new version keeps what the last published one provisioned.

`create` runs with the published version: it applies the manifests of the integration consumer and saves the
resulting records. `check` runs after the migration to the new version: the records are the same, and the new
version finds nothing to write. Both run from the `sites` folder of the Bench.
"""

import argparse
import json
import sys
from pathlib import Path

import frappe

PARENT, CHILD = "Provisioning Embedded Parent", "Provisioning Embedded Row"
SINGLE, SINGLE_CHILD = "Provisioning Embedded Single", "Provisioning Embedded Single Row"
STATE = ("Provisioning Ownership", "Provisioning Run", "Provisioning Run Event")
# Changed by the migration, and not by provisioning.
IGNORED = {"modified", "modified_by"}


def create():
	"""Use the fixtures and the public API of the published version."""
	from frappe.installer import update_site_config

	from frappe_provisioning.api import Provisioner, execution_lock
	from frappe_provisioning.tests.document_fixtures import create_schema

	create_schema(PARENT, CHILD, module="Core")
	create_schema(SINGLE, SINGLE_CHILD, single=True, module="Core")
	plan = Provisioner.from_apps().apply()
	frappe.db.commit()
	# Ownership and history are off by default. A site that turns them on adopts what it already has.
	update_site_config("provisioning_state_backend", "frappe")
	with execution_lock():
		provisioner = Provisioner.from_apps()
		provisioner.adopt(*provisioner.adoption_candidates(), dry_run=False)
		provisioner.apply()
		frappe.db.commit()
	return plan


def read_values():
	"""Every field of the provisioned records and of the provisioning state, by DocType and name, as text."""
	names = {doctype: frappe.get_all(doctype, pluck="name", limit=0) for doctype in (PARENT, *STATE)}
	names["Custom Field"] = frappe.get_all("Custom Field", {"dt": ["in", (PARENT, SINGLE)]}, pluck="name")
	names[SINGLE] = [SINGLE]
	return {
		doctype: {
			name: {
				field: frappe.as_json(value)
				for field, value in frappe.get_doc(doctype, name).as_dict().items()
				if field not in IGNORED
			}
			for name in records
		}
		for doctype, records in names.items()
	}


def get_differences(before, after):
	"""What the new version lost or changed. New records and fields are not a problem."""
	differences = []
	for doctype, records in before.items():
		for name, old in records.items():
			new = after.get(doctype, {}).get(name)
			if new is None:
				differences.append(f"{doctype} {name}: missing")
				continue
			differences += [
				f"{doctype} {name}: {field} was {value} and is {new.get(field)}"
				for field, value in old.items()
				if new.get(field) != value
			]
	return differences


def get_pending():
	"""What the new version would write on a site that the published one had converged."""
	from frappe_provisioning.api import Provisioner

	plan = Provisioner.from_apps().plan()
	return [f"Not converged: {change}" for change in (*plan.writes, *plan.violations)]


def run(step, path):
	if step == "create":
		if not create().writes:
			raise AssertionError("the published version applied nothing")
		values = read_values()
		path.write_text(json.dumps(values))
		print({doctype: len(records) for doctype, records in values.items()})
		# A comparison of nothing would prove nothing.
		return 0 if all(values.values()) else 1
	before = json.loads(path.read_text())
	differences = get_differences(before, read_values()) + get_pending()
	print("\n".join(differences))
	print(f"{sum(map(len, before.values()))} records compared, {len(differences)} differences")
	return 1 if differences else 0


def main():
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("step", choices=("create", "check"))
	parser.add_argument("--site", required=True)
	parser.add_argument("--values", type=Path, required=True, help="file with the values of the old version")
	args = parser.parse_args()
	frappe.init(args.site)
	try:
		frappe.connect()
		frappe.set_user("Administrator")
		return run(args.step, args.values)
	finally:
		frappe.destroy()


if __name__ == "__main__":
	sys.exit(main())

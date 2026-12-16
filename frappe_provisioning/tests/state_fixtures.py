"""Disposable state backends and app/library acceptance fixtures."""

import sqlite3
from dataclasses import astuple
from pathlib import Path
from tempfile import TemporaryDirectory

import frappe

from frappe_provisioning.api import ManifestSource, Provisioner, default_handlers, execution_lock
from frappe_provisioning.engine.json_values import dumps
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.state import Claim, StateStore, check_reservation, digest


class SQLiteStateStore(StateStore):
	def __init__(self, path):
		self.path = str(path)
		with sqlite3.connect(self.path) as db:
			db.execute(
				"CREATE TABLE IF NOT EXISTS claims (key TEXT PRIMARY KEY, consumer TEXT, status TEXT, run_id TEXT, token TEXT)"
			)

	def read(self, keys):
		keys = tuple(set(keys))
		if not keys:
			return {}
		with sqlite3.connect(self.path) as db:
			rows = db.execute(
				"SELECT * FROM claims WHERE key IN (" + ",".join("?" for _ in keys) + ")", keys
			).fetchall()
		return {row[0]: Claim(*row) for row in rows}

	def reserve(self, claims, *, run_id, adoption=False):
		with sqlite3.connect(self.path) as db:
			db.execute("BEGIN IMMEDIATE")
			for claim in claims:
				row = db.execute("SELECT * FROM claims WHERE key=?", (claim.key,)).fetchone()
				check_reservation(Claim(*row) if row else None, claim, run_id, adoption)
				db.execute(
					"INSERT OR REPLACE INTO claims VALUES (?,?,?,?,?)",
					(claim.key, claim.consumer, "reserved", run_id, claim.token),
				)

	def finish(self, run_id, claims):
		with sqlite3.connect(self.path) as db:
			db.execute("BEGIN IMMEDIATE")
			for key, claim in claims.items():
				row = db.execute("SELECT run_id FROM claims WHERE key=?", (key,)).fetchone()
				if row and row[0] == run_id:
					if claim is None:
						db.execute("DELETE FROM claims WHERE key=?", (key,))
					else:
						db.execute(
							"UPDATE claims SET consumer=?,status=?,run_id=?,token=? WHERE key=?",
							(claim.consumer, claim.status, claim.run_id, claim.token, key),
						)


def clear_fixture_claims(store, keys, consumer):
	from uuid import uuid4

	claims = [claim for claim in store.read(keys).values() if claim.consumer == consumer]
	if claims:
		run_id = uuid4().hex
		store.reserve(claims, run_id=run_id, adoption=True)
		store.finish(run_id, {claim.key: None for claim in claims})


def check_state(store):
	# ToDo records are confined to this fixture and deleted with their ownership aliases.
	from uuid import uuid4

	name = "provisioning-owned-" + uuid4().hex
	doctype = "ToDo"
	with TemporaryDirectory() as directory:
		root = Path(directory)
		spec = {"doctype": doctype, "identity": {"name": name}, "fields": {"description": "owned fixture"}}
		manifest = {"policy": "managed", "resources": [{"id": "setting", "type": "document", "spec": spec}]}
		(root / "manifest.json").write_text(dumps(manifest))
		handlers = default_handlers(admitted_doctypes=[doctype])

		def provisioner(consumer="consumer"):
			return Provisioner(
				manifests=[ManifestSource(consumer, root, ("manifest.json",))], handlers=handlers, store=store
			)

		p = provisioner()
		try:
			connection = frappe.db._conn
			user = frappe.session.user
			if p.plan().violations:
				raise AssertionError("missing owned fixture did not plan")
			if frappe.db._conn is not connection or frappe.session.user != user:
				raise AssertionError("state read changed the caller context")
			try:
				p.apply()
			except ProvisioningError:
				pass
			else:
				raise AssertionError("tracked apply ran without a lock")

			item = handlers["document"].ownership_identity(spec)
			abandoned = [Claim(key, "consumer", "reserved", "abandoned") for key in item.keys]
			store.reserve(abandoned, run_id="abandoned")
			if not p.plan().violations:
				raise AssertionError("abandoned reservation was ignored")
			preview = p.recover("consumer:setting")
			if preview.applied or not store.read(item.keys):
				raise AssertionError("recovery preview mutated state")
			with execution_lock():
				p.recover("consumer:setting", dry_run=False)
			if store.read(item.keys):
				raise AssertionError("explicit recovery did not release abandoned claims")
			with execution_lock():
				p.apply()
				frappe.db.rollback()
				if frappe.db.exists(doctype, name):
					raise AssertionError("fixture write survived DML rollback")
				if p.plan().violations:
					raise AssertionError("rolled-back creation retained ownership")
				p.apply()
				frappe.db.commit()
			if provisioner("other").plan().violations == []:
				raise AssertionError("another consumer managed an owned record")
			if p.plan().writes or p.plan().violations:
				raise AssertionError("owned fixture did not converge")

			# The same owner may recreate its missing record; the new incarnation is confirmed after commit.
			frappe.delete_doc(doctype, name)
			frappe.db.commit()
			with execution_lock():
				p.apply()
				frappe.db.commit()
			if p.plan().violations:
				raise AssertionError("owned missing record could not be recreated")
			# A different record starts without ownership and requires explicit administrative adoption.
			frappe.delete_doc(doctype, name)
			frappe.db.commit()
			frappe.get_doc({"doctype": doctype, "name": name, "description": "user record"}).insert(
				set_name=name
			)
			frappe.db.commit()
			if not p.plan().violations:
				raise AssertionError("replacement was silently adopted")
			preview = p.adopt("consumer:setting")
			if preview.applied:
				raise AssertionError("adoption preview wrote ownership")
			before = frappe.db.get_value(doctype, name, "description")
			with execution_lock():
				p.adopt("consumer:setting", dry_run=False)
			if frappe.db.get_value(doctype, name, "description") != before:
				raise AssertionError("adoption mutated resource values")
			with execution_lock():
				p.apply()
				frappe.db.commit()
			if p.plan().writes or p.plan().violations:
				raise AssertionError("adopted fixture did not converge")
			frappe.set_user("Guest")
			try:
				p.adopt("consumer:setting")
			except frappe.PermissionError:
				pass
			else:
				raise AssertionError("Guest adopted a resource")
			finally:
				frappe.set_user(user)
		finally:
			frappe.set_user(user)
			item = handlers["document"].ownership_identity(spec)
			clear_fixture_claims(store, item.keys, "consumer")
			frappe.db.rollback()
			if frappe.db.exists(doctype, name):
				frappe.delete_doc(doctype, name)
			frappe.db.commit()


def check_all_types(store):
	from frappe_provisioning.tests.export_fixtures import FIELD, PARENT, SINGLE, check_export, selection

	keys = [digest("logical", entry["type"], entry["selector"]) for entry in selection()["resources"]]
	keys += [
		digest("physical", "Custom Field", f"{PARENT}-{FIELD}"),
		digest("physical", "Property Setter", f"{PARENT}-{FIELD}-bold"),
		digest("physical", SINGLE, SINGLE),
	]
	clear_fixture_claims(store, keys, "export")

	def verify(manifest, initial, handlers):
		manifest["resources"][3]["id"] = "single"
		with TemporaryDirectory() as directory:
			root = Path(directory)
			(root / "manifest.json").write_text(dumps(manifest))
			p = Provisioner(
				manifests=[ManifestSource("export", root, ("manifest.json",))], handlers=handlers, store=store
			)
			if len(p.plan().violations) != 1:
				raise AssertionError("unowned Single did not require adoption")
			with execution_lock():
				p.adopt("export:single", dry_run=False)
				result = p.apply()
				frappe.db.commit()
			if result.unstable or p.plan().writes or p.plan().violations:
				raise AssertionError("four native ownership types did not converge")
			keys = [
				key
				for change in result.changes
				for key in handlers[change.resource.type].ownership_identity(change.resource.spec).keys
			]
			clear_fixture_claims(store, keys, "export")
			return result

	check_export(verify=verify)


def check_state_failure(store):
	from uuid import uuid4

	from frappe_provisioning.tests.document_fixtures import create_schema, delete_schema

	parent = "Provisioning State Failure Parent"
	child = "Provisioning State Failure Row"
	field = "custom_conversion"
	keys = []
	handlers = default_handlers(admitted_doctypes=[parent])
	try:
		create_schema(parent, child, module="Core")
		cf = {"dt": parent, "fieldname": field, "fieldtype": "Data"}
		handlers["custom_field"].create(cf)
		frappe.get_doc({"doctype": parent, "external_key": "invalid-number", field: "not-a-number"}).insert()
		frappe.db.commit()
		frappe.delete_doc("Custom Field", f"{parent}-{field}")
		frappe.db.commit()
		seed = {
			"doctype": parent,
			"identity": {"fields": {"external_key": "seed-" + uuid4().hex}},
			"fields": {"note": "before failed ddl"},
		}
		manifest = {
			"policy": "managed",
			"resources": [
				{"id": "seed", "type": "document", "spec": seed},
				{
					"id": "conversion",
					"depends_on": ["seed"],
					"type": "custom_field",
					"spec": {**cf, "fieldtype": "Int"},
				},
			],
		}
		with TemporaryDirectory() as directory:
			root = Path(directory)
			(root / "manifest.json").write_text(dumps(manifest))
			p = Provisioner(
				manifests=[ManifestSource("failure", root, ("manifest.json",))],
				handlers=handlers,
				store=store,
			)
			with execution_lock():
				try:
					p.apply()
				except BaseException as error:
					if isinstance(error, ProvisioningError):
						raise AssertionError("expected native DDL failure, got ownership failure") from error
					frappe.db.rollback()
				else:
					raise AssertionError("invalid numeric conversion unexpectedly succeeded")
			if (
				p.last_plan.execution.status != "failed"
				or not p.last_plan.execution.schema_attempted
				or len(p.last_plan.applied) != 1
			):
				raise AssertionError("partial execution diagnostics were lost")
			seed_identity = handlers["document"].ownership_identity(seed)
			field_identity = handlers["custom_field"].ownership_identity({**cf, "fieldtype": "Int"})
			keys = [*seed_identity.keys, *field_identity.keys]
			if not seed_identity.physical or not field_identity.physical:
				raise AssertionError("expected native pre-DDL commits were not observed")
			if any(claim.status != "owned" for claim in store.read(seed_identity.keys).values()):
				raise AssertionError("completed committed creation was not reconciled")
			if any(claim.status != "uncertain" for claim in store.read(field_identity.keys).values()):
				raise AssertionError("failed schema batch was silently claimed")
	finally:
		frappe.db.rollback()
		if keys:
			clear_fixture_claims(store, keys, "failure")
		if frappe.db.exists("Custom Field", f"{parent}-{field}"):
			frappe.delete_doc("Custom Field", f"{parent}-{field}")
		frappe.db.commit()
		if frappe.db.exists("DocType", parent):
			frappe.db.delete(parent)
			frappe.db.delete(child)
			delete_schema(parent, child)

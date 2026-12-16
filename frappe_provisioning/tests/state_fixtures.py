"""Disposable state backends and app/library acceptance fixtures."""

import sqlite3
from dataclasses import astuple
from pathlib import Path
from tempfile import TemporaryDirectory

import frappe

from frappe_provisioning.api import ManifestSource, Provisioner, default_handlers, execution_lock
from frappe_provisioning.engine.json_values import dumps
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.state import Claim, StateStore, check_reservation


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
			frappe.db.rollback()
			if frappe.db.exists(doctype, name):
				frappe.delete_doc(doctype, name)
			frappe.db.commit()

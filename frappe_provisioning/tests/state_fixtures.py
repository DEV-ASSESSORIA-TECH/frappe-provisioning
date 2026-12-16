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
			if p.history_enabled:
				run = store.get_run(p.last_run_id)["run"]
				if (
					run["status"] != "failed"
					or run["transaction_outcome"] != "rolled_back_open_transaction"
					or not run["schema_attempted"]
					or run["result"]["summary"]["applied"] != 1
				):
					raise AssertionError("partial DDL history was not retained truthfully")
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


from frappe_provisioning.state.history import (
	HistoryStore,
	check_event,
	check_page,
	check_run_id,
	check_start,
	summary,
	utc_now,
)


class SQLiteHistoryStore(SQLiteStateStore, HistoryStore):
	"""Ownership-only fixture remains supported; this subclass adds the optional history contract."""

	def __init__(self, path):
		super().__init__(path)
		with sqlite3.connect(self.path) as db:
			db.execute("CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, record TEXT)")
			db.execute(
				"CREATE TABLE IF NOT EXISTS events (run_id TEXT, sequence INTEGER, record TEXT, PRIMARY KEY(run_id,sequence))"
			)

	def start_run(self, record):
		frappe.only_for("System Manager")
		record = check_start(record)
		event = {"sequence": 1, "kind": "started", "recorded_at": record["started_at"], "data": {}}
		with sqlite3.connect(self.path) as db:
			db.execute("INSERT INTO runs VALUES (?,?)", (record["run_id"], dumps(record)))
			db.execute("INSERT INTO events VALUES (?,?,?)", (record["run_id"], 1, dumps(event)))

	def append_event(self, run_id, kind, data, *, updates=None):
		frappe.only_for("System Manager")
		check_run_id(run_id)
		data, updates = check_event(kind, data, updates or {})
		with sqlite3.connect(self.path) as db:
			db.execute("BEGIN IMMEDIATE")
			row = db.execute("SELECT record FROM runs WHERE run_id=?", (run_id,)).fetchone()
			if row is None:
				raise ProvisioningError("history run does not exist")
			from frappe_provisioning.engine.json_values import loads

			record = loads(row[0])
			record.update(updates)
			record["last_sequence"] += 1
			event = {
				"sequence": record["last_sequence"],
				"kind": kind,
				"recorded_at": utc_now(),
				"data": data,
			}
			db.execute("INSERT INTO events VALUES (?,?,?)", (run_id, event["sequence"], dumps(event)))
			db.execute("UPDATE runs SET record=? WHERE run_id=?", (dumps(record), run_id))

	def _records(self):
		frappe.only_for("System Manager")
		from frappe_provisioning.engine.json_values import loads

		with sqlite3.connect(self.path) as db:
			records = [loads(row[0]) for row in db.execute("SELECT record FROM runs")]
		return sorted(records, key=lambda record: (record["started_at"], record["run_id"]), reverse=True)

	def pending_runs(self, *, limit=200):
		check_page(limit)
		return [summary(record) for record in self._records() if record["transaction_outcome"] == "pending"][
			:limit
		]

	def list_runs(self, *, consumer=None, limit=50, before=None):
		check_page(limit)
		records = self._records()
		if before is not None:
			check_run_id(before)
			cursor = next(record for record in records if record["run_id"] == before)
			records = [
				record
				for record in records
				if (record["started_at"], record["run_id"]) < (cursor["started_at"], cursor["run_id"])
			]
		if consumer is not None:
			records = [record for record in records if consumer in record["consumers"]]
		return {
			"format_version": 1,
			"operation": "history_list",
			"runs": [summary(record) for record in records[:limit]],
			"next_cursor": records[limit - 1]["run_id"] if len(records) > limit else None,
		}

	def get_run(self, run_id, *, limit=100, after=0):
		check_run_id(run_id)
		check_page(limit, after)
		record = next(record for record in self._records() if record["run_id"] == run_id)
		from frappe_provisioning.engine.json_values import loads

		with sqlite3.connect(self.path) as db:
			events = [
				loads(row[0])
				for row in db.execute(
					"SELECT record FROM events WHERE run_id=? AND sequence>? ORDER BY sequence LIMIT ?",
					(run_id, after, limit + 1),
				)
			]
		return {
			"format_version": 1,
			"operation": "history_show",
			"run": record,
			"events": events[:limit],
			"next_event_cursor": events[limit - 1]["sequence"] if len(events) > limit else None,
		}


def check_history_flow(store):
	from uuid import uuid4

	from frappe_provisioning.engine.json_values import loads

	consumer = "history_flow_" + uuid4().hex
	name = "history-private-" + uuid4().hex
	private_value = "sensitive-history-value-" + uuid4().hex
	with TemporaryDirectory() as directory:
		root = Path(directory)
		manifest = {
			"policy": "managed",
			"resources": [
				{
					"id": "setting",
					"type": "document",
					"spec": {
						"doctype": "ToDo",
						"identity": {"name": name},
						"fields": {"description": private_value},
					},
				}
			],
		}
		file = root / "manifest.json"
		file.write_text(dumps(manifest))
		handlers = default_handlers(admitted_doctypes=["ToDo"])

		def instance():
			return Provisioner(
				manifests=[ManifestSource(consumer, root, ("manifest.json",))], handlers=handlers, store=store
			)

		p = instance()
		try:
			if not p.history_enabled:
				raise AssertionError("history capability is not visible")
			p.plan()
			p.recover(consumer + ":setting")
			if store.list_runs(consumer=consumer)["runs"]:
				raise AssertionError("a read-only preview created history")
			with execution_lock():
				p.apply()
				first = p.last_run_id
				detail = store.get_run(first)
				if detail["run"]["transaction_outcome"] != "pending":
					raise AssertionError("apply claimed a resource commit")
				try:
					instance().apply()
				except ProvisioningError:
					pass
				else:
					raise AssertionError("nested tracked transaction was accepted")
				frappe.db.rollback()
			if store.get_run(first)["run"]["transaction_outcome"] != "rolled_back_open_transaction":
				raise AssertionError("rollback history was lost")
			with execution_lock():
				p.apply()
				second = p.last_run_id
				frappe.db.commit()
			detail = store.get_run(second)
			if detail["run"]["transaction_outcome"] != "committed":
				raise AssertionError("commit outcome was not observed")
			for marker in (private_value, name):
				if marker in dumps(detail):
					raise AssertionError("history disclosed resource values or identities")
			file.write_text("invalid json")
			with execution_lock():
				try:
					p.apply()
				except ProvisioningError:
					frappe.db.rollback()
				else:
					raise AssertionError("invalid manifest succeeded")
			detail = store.get_run(p.last_run_id)
			if detail["run"]["status"] != "failed" or p.last_plan is not None:
				raise AssertionError("pre-plan failure was not retained")
			manifest["resources"][0]["spec"]["fields"]["status"] = "invalid-native-status"
			file.write_text(dumps(manifest))
			with execution_lock():
				try:
					p.apply()
				except frappe.ValidationError as error:
					native_type = type(error).__name__
					frappe.db.rollback()
				else:
					raise AssertionError("native validation unexpectedly succeeded")
			detail = store.get_run(p.last_run_id)
			if detail["run"]["result"]["error"] != {"type": native_type}:
				raise AssertionError("native exception type was not preserved")
			if "invalid-native-status" in dumps(detail):
				raise AssertionError("history stored native diagnostics or field values")
			if len(store.list_runs(consumer=consumer)["runs"]) != 4:
				raise AssertionError("read-only or refused nested operations were recorded")
		finally:
			frappe.db.rollback()
			spec = manifest["resources"][0]["spec"]
			item = handlers["document"].ownership_identity(spec)
			clear_fixture_claims(store, item.keys, consumer)
			if frappe.db.exists("ToDo", name):
				frappe.delete_doc("ToDo", name)
			frappe.db.commit()


def check_history_interruption(store):
	import json
	import subprocess
	import sys
	from tempfile import TemporaryDirectory
	from uuid import uuid4

	import frappe

	from frappe_provisioning.api import ManifestSource, Provisioner, default_handlers, execution_lock
	from frappe_provisioning.state.frappe_store import FrappeStateStore

	consumer = "interruption_" + uuid4().hex
	name = "history-interruption-" + uuid4().hex
	process = None
	with TemporaryDirectory() as directory:
		root = Path(directory)
		(root / "resource.json").write_text(
			json.dumps(
				{
					"policy": "managed",
					"resources": [
						{
							"id": "setting",
							"type": "document",
							"spec": {
								"doctype": "ToDo",
								"identity": {"name": name},
								"fields": {"description": "interruption fixture"},
							},
						}
					],
				}
			)
		)
		p = Provisioner(
			manifests=[ManifestSource(consumer, root, ("resource.json",))],
			handlers=default_handlers(admitted_doctypes=["ToDo"]),
			store=store,
		)
		backend = (
			"FrappeStateStore()"
			if isinstance(store, FrappeStateStore)
			else f"SQLiteHistoryStore({str(store.path)!r})"
		)
		code = f"""
import json, os, sys
from pathlib import Path
import frappe
from frappe_provisioning.api import *
from frappe_provisioning.handlers.document import DocumentHandler
from frappe_provisioning.tests.state_fixtures import SQLiteHistoryStore
frappe.init({frappe.local.site!r}, sites_path={str(Path(frappe.get_site_path()).resolve().parent)!r})
frappe.connect()
class Paused(DocumentHandler):
    def create(self, spec):
        print(json.dumps({{'paused': provisioner.last_run_id}}), flush=True)
        sys.stdin.readline()
        os._exit(77)
handlers = default_handlers(admitted_doctypes=['ToDo'])
handlers['document'] = Paused()
handlers['document'].set_admitted_doctypes(['ToDo'])
provisioner = Provisioner(manifests=[ManifestSource({consumer!r}, Path({str(root)!r}), ('resource.json',))], handlers=handlers, store={backend})
with execution_lock():
    provisioner.apply()
"""
		try:
			process = subprocess.Popen(
				[sys.executable, "-c", code],
				stdin=subprocess.PIPE,
				stdout=subprocess.PIPE,
				stderr=subprocess.PIPE,
				text=True,
			)
			import selectors

			with selectors.DefaultSelector() as ready:
				ready.register(process.stdout, selectors.EVENT_READ)
				if not ready.select(30):
					raise AssertionError("child did not reach the reserved write boundary")
				line = process.stdout.readline()
			if not line:
				raise AssertionError("child exited before pausing: " + process.stderr.read())
			run_id = json.loads(line)["paused"]
			before = store.get_run(run_id)["run"]
			assert before["status"] == "running" and before["transaction_outcome"] == "pending"
			assert store.get_run(run_id)["run"] == before, "history reads must not recover a run"
			process.kill()
			process.communicate(timeout=15)
			with execution_lock(timeout=5):
				p.recover(consumer + ":setting", dry_run=False)
				recovered = store.get_run(run_id)["run"]
				assert recovered["status"] == "interrupted"
				assert recovered["transaction_outcome"] == "unknown"
				result = p.apply()
				assert not result.unstable
				frappe.db.commit()
			assert not p.plan().writes
		finally:
			if process is not None and process.poll() is None:
				process.kill()
				process.communicate(timeout=15)
			frappe.db.rollback()
			resource = p.plan().changes[0].resource
			item = p.handlers["document"].ownership_identity(resource.spec)
			clear_fixture_claims(store, item.keys, consumer)
			if frappe.db.exists("ToDo", name):
				frappe.delete_doc("ToDo", name)
			frappe.db.commit()

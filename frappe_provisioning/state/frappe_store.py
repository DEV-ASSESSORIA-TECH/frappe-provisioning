"""Native app backend, using independent Frappe contexts and transactions."""

from contextvars import Context
from dataclasses import asdict
from pathlib import Path

from frappe_provisioning.engine.json_values import dumps, loads
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.state import Claim, StateStore, check_reservation, digest
from frappe_provisioning.state.history import (
	HistoryStore,
	check_cutoff,
	check_event,
	check_page,
	check_run_id,
	check_start,
	prune_result,
	summary,
	utc_now,
)

PRUNE_CHUNK = 500

DOCTYPE = "Provisioning Ownership"


class FrappeStateStore(StateStore, HistoryStore):
	def __init__(self):
		import frappe

		if "frappe_provisioning" not in frappe.get_installed_apps():
			raise ProvisioningError(
				"Frappe state backend requires the Provisioning app installed on this site"
			)
		self.site = frappe.local.site
		self.sites_path = str(Path(frappe.get_site_path()).resolve().parent)
		self.database = frappe.db.sql("SELECT DATABASE()")[0][0]
		self.namespace = digest("database", self.database)

	def _call(self, action, *, write=False):
		import frappe

		if frappe.local.site != self.site:
			raise ProvisioningError("state store cannot be reused across sites")
		user = frappe.session.user

		def isolated():
			import frappe

			primary = None
			try:
				frappe.init(self.site, sites_path=self.sites_path)
				frappe.connect()
				frappe.set_user(user)
				if frappe.db.sql("SELECT DATABASE()")[0][0] != self.database:
					raise ProvisioningError("state backend database changed")
				frappe.has_permission(DOCTYPE, "write" if write else "read", throw=True)
				if not frappe.db.exists("DocType", DOCTYPE):
					raise ProvisioningError("state backend schema is missing; migrate the installed app")
				result = action(frappe)
				if write:
					frappe.db.commit()
				return result
			except BaseException as error:
				primary = error
				try:
					frappe.db.rollback()
				except BaseException as rollback_error:
					error.add_note("State rollback failed: " + type(rollback_error).__name__)
				raise
			finally:
				try:
					frappe.destroy()
				except BaseException as cleanup_error:
					if primary is None:
						raise
					primary.add_note("State cleanup failed: " + type(cleanup_error).__name__)

		return Context().run(isolated)

	def _name(self, key):
		return digest(self.namespace, key)

	def read(self, keys):
		keys = tuple(dict.fromkeys(keys))
		if not keys:
			return {}
		names = {self._name(key): key for key in keys}

		def read(frappe):
			rows = frappe.get_all(
				DOCTYPE,
				filters={"name": ["in", list(names)]},
				fields=["name", "consumer", "status", "run_id", "record_token"],
			)
			return {
				names[row.name]: Claim(
					names[row.name], row.consumer, row.status, row.run_id or "", row.record_token or ""
				)
				for row in rows
			}

		return self._call(read)

	def reserve(self, claims, *, run_id, adoption=False):
		claims = tuple(claims)

		def reserve(frappe):
			for claim in sorted(claims, key=lambda item: item.key):
				name = self._name(claim.key)
				rows = frappe.db.sql(
					"SELECT consumer, status, run_id, record_token FROM `tabProvisioning Ownership` WHERE name=%s FOR UPDATE",
					(name,),
				)
				current = Claim(claim.key, *[value or "" for value in rows[0]]) if rows else None
				check_reservation(current, claim, run_id, adoption)
				values = {
					"consumer": claim.consumer,
					"status": "reserved",
					"run_id": run_id,
					"record_token": claim.token,
					"state_key": claim.key,
				}
				if rows:
					doc = frappe.get_doc(DOCTYPE, name)
					doc.update(values)
					doc.save()
				else:
					frappe.get_doc({"doctype": DOCTYPE, "name": name, **values}).insert()

		return self._call(reserve, write=True)

	def finish(self, run_id, claims):
		def finish(frappe):
			for key, claim in sorted(claims.items()):
				name = self._name(key)
				rows = frappe.db.sql(
					"SELECT run_id FROM `tabProvisioning Ownership` WHERE name=%s FOR UPDATE", (name,)
				)
				if not rows or rows[0][0] != run_id:
					continue
				if claim is None:
					frappe.delete_doc(DOCTYPE, name)
				else:
					doc = frappe.get_doc(DOCTYPE, name)
					doc.update(
						{
							"consumer": claim.consumer,
							"status": claim.status,
							"run_id": claim.run_id,
							"record_token": claim.token,
						}
					)
					doc.save()

		return self._call(finish, write=True)

	def _history_access(self, frappe, write=False):
		for doctype in ("Provisioning Run", "Provisioning Run Event"):
			if not frappe.db.exists("DocType", doctype):
				raise ProvisioningError("history schema is missing; migrate the installed app")
			frappe.has_permission(doctype, "read", throw=True)
		if write:
			frappe.has_permission("Provisioning Run", "write", throw=True)
			frappe.has_permission("Provisioning Run Event", "create", throw=True)

	@staticmethod
	def _run_record(doc):
		result = loads(doc.result_json) if doc.result_json else None
		if result is not None:
			from frappe_provisioning.state.history import check_report

			check_report(result)
		return {
			"format_version": 1,
			"run_id": doc.name,
			"operation": doc.operation,
			"status": doc.status,
			"actor": doc.actor,
			"consumers": loads(doc.consumers_json),
			"started_at": doc.started_at,
			"completed_at": doc.completed_at or None,
			"transaction_outcome": doc.transaction_outcome,
			"schema_attempted": bool(doc.schema_attempted),
			"last_sequence": doc.last_sequence,
			"result": result,
		}

	def start_run(self, record):
		record = check_start(record)

		def start(frappe):
			self._history_access(frappe, write=True)
			frappe.get_doc(
				{
					"doctype": "Provisioning Run",
					"name": record["run_id"],
					"operation": record["operation"],
					"status": "running",
					"actor": record["actor"],
					"consumers_json": dumps(record["consumers"]),
					"started_at": record["started_at"],
					"transaction_outcome": "pending",
					"schema_attempted": 0,
					"last_sequence": 1,
				}
			).insert()
			frappe.get_doc(
				{
					"doctype": "Provisioning Run Event",
					"name": record["run_id"] + "-0000000001",
					"run_id": record["run_id"],
					"sequence": 1,
					"kind": "started",
					"recorded_at": record["started_at"],
					"payload": "{}",
				}
			).insert()

		return self._call(start, write=True)

	def append_event(self, run_id, kind, data, *, updates=None):
		check_run_id(run_id)
		data, updates = check_event(kind, data, updates or {})

		def append(frappe):
			self._history_access(frappe, write=True)
			if not frappe.db.sql(
				"SELECT name FROM `tabProvisioning Run` WHERE name=%s FOR UPDATE", (run_id,)
			):
				raise ProvisioningError("history run does not exist")
			doc = frappe.get_doc("Provisioning Run", run_id)
			sequence = doc.last_sequence + 1
			frappe.get_doc(
				{
					"doctype": "Provisioning Run Event",
					"name": f"{run_id}-{sequence:010d}",
					"run_id": run_id,
					"sequence": sequence,
					"kind": kind,
					"recorded_at": utc_now(),
					"payload": dumps(data),
				}
			).insert()
			for key, value in updates.items():
				doc.set("result_json" if key == "result" else key, dumps(value) if key == "result" else value)
			doc.last_sequence = sequence
			doc.save()

		return self._call(append, write=True)

	@staticmethod
	def _history_summary_rows(frappe, names):
		if not names:
			return []
		rows = frappe.get_list(
			"Provisioning Run",
			filters={"name": ["in", names]},
			fields=[
				"name",
				"operation",
				"status",
				"actor",
				"consumers_json",
				"started_at",
				"completed_at",
				"transaction_outcome",
				"schema_attempted",
				"last_sequence",
			],
			limit_page_length=len(names),
		)
		by_name = {row.name: row for row in rows}
		if len(by_name) != len(names):
			raise frappe.PermissionError("history contains inaccessible records")
		return [by_name[name] for name in names]

	def pending_runs(self, *, limit=200):
		check_page(limit)

		def pending(frappe):
			self._history_access(frappe)
			names = frappe.get_all(
				"Provisioning Run",
				filters={"transaction_outcome": "pending"},
				pluck="name",
				limit_page_length=limit,
				order_by="started_at asc,name asc",
			)
			return [summary(self._run_record(row)) for row in self._history_summary_rows(frappe, names)]

		return self._call(pending)

	def list_runs(self, *, consumer=None, limit=50, before=None):
		check_page(limit)
		if before is not None:
			check_run_id(before)
		if consumer is not None and (not isinstance(consumer, str) or not consumer):
			raise ProvisioningError("history consumer filter must be a non-empty name")

		def list_page(frappe):
			self._history_access(frappe)
			conditions = []
			values = []
			if consumer is not None:
				conditions.append("JSON_CONTAINS(consumers_json,%s)")
				values.append(dumps(consumer))
			if before is not None:
				cursor = frappe.get_doc("Provisioning Run", before)
				cursor.check_permission("read")
				conditions.append("(started_at<%s OR (started_at=%s AND name<%s))")
				values.extend([cursor.started_at, cursor.started_at, before])
			sql = (
				"SELECT name FROM `tabProvisioning Run`"
				+ (" WHERE " + " AND ".join(conditions) if conditions else "")
				+ " ORDER BY started_at DESC,name DESC LIMIT %s"
			)
			rows = frappe.db.sql(sql, (*values, limit + 1))
			runs = [
				summary(self._run_record(row))
				for row in self._history_summary_rows(frappe, [row[0] for row in rows[:limit]])
			]
			return {
				"format_version": 1,
				"operation": "history_list",
				"runs": runs,
				"next_cursor": runs[-1]["run_id"] if len(rows) > limit else None,
			}

		return self._call(list_page)

	def prune_runs(self, *, before, dry_run=True):
		check_cutoff(before)
		if type(dry_run) is not bool:
			raise ProvisioningError("dry_run must be a boolean")
		settled = [["transaction_outcome", "!=", "pending"], ["started_at", "<", before]]

		def access(frappe):
			self._history_access(frappe)
			for doctype in ("Provisioning Run", "Provisioning Run Event"):
				frappe.has_permission(doctype, "delete", throw=True)

		def count(frappe):
			access(frappe)
			runs = frappe.db.count("Provisioning Run", settled)
			events = frappe.db.sql(
				"SELECT COUNT(*) FROM `tabProvisioning Run Event` e JOIN `tabProvisioning Run` r"
				" ON e.run_id=r.name WHERE r.transaction_outcome!='pending' AND r.started_at<%s",
				(before,),
			)[0][0]
			return runs, events

		def chunk(frappe):
			access(frappe)
			names = frappe.get_all(
				"Provisioning Run",
				filters=settled,
				pluck="name",
				order_by="started_at asc,name asc",
				limit_page_length=PRUNE_CHUNK,
			)
			if not names:
				return 0, 0
			events = frappe.db.count("Provisioning Run Event", {"run_id": ["in", names]})
			frappe.db.delete("Provisioning Run Event", {"run_id": ["in", names]})
			frappe.db.delete("Provisioning Run", {"name": ["in", names]})
			return len(names), events

		if dry_run:
			return prune_result(before, *self._call(count), False)
		runs = events = 0
		# Bounded independent transactions; each removes whole runs with their events.
		while True:
			removed, removed_events = self._call(chunk, write=True)
			runs, events = runs + removed, events + removed_events
			if removed < PRUNE_CHUNK:
				return prune_result(before, runs, events, True)

	def get_run(self, run_id, *, limit=100, after=0):
		check_run_id(run_id)
		check_page(limit, after)

		def detail(frappe):
			self._history_access(frappe)
			doc = frappe.get_doc("Provisioning Run", run_id)
			doc.check_permission("read")

			names = frappe.get_all(
				"Provisioning Run Event",
				filters=[["name", ">", f"{run_id}-{after:010d}"], ["name", "<", run_id + "~"]],
				pluck="name",
				order_by="name asc",
				limit_page_length=limit + 1,
			)
			rows = (
				frappe.get_list(
					"Provisioning Run Event",
					filters={"name": ["in", names]},
					fields=["name", "sequence", "kind", "recorded_at", "payload"],
					limit_page_length=len(names),
				)
				if names
				else []
			)
			by_name = {row.name: row for row in rows}
			if len(by_name) != len(names):
				raise frappe.PermissionError("history contains inaccessible events")
			rows = [by_name[name] for name in names]
			events = []
			for row in rows[:limit]:
				data = loads(row.payload)
				check_event(row.kind, data, {})
				events.append(
					{"sequence": row.sequence, "kind": row.kind, "recorded_at": row.recorded_at, "data": data}
				)

			return {
				"format_version": 1,
				"operation": "history_show",
				"run": self._run_record(doc),
				"events": events,
				"next_event_cursor": events[-1]["sequence"] if len(rows) > limit else None,
			}

		return self._call(detail)


def configured_store():
	import frappe

	backend = frappe.conf.get("provisioning_state_backend")
	if backend is None:
		return None
	if backend != "frappe":
		raise ProvisioningError("unknown provisioning_state_backend")
	return FrappeStateStore()

"""Native app backend, using independent Frappe contexts and transactions."""

from contextvars import Context
from dataclasses import asdict
from pathlib import Path

from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.state import Claim, StateStore, check_reservation, digest

DOCTYPE = "Provisioning Ownership"


class FrappeStateStore(StateStore):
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
				if current is not None and current.status == "owned" and not adoption:
					continue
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

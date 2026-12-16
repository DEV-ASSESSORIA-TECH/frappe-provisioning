from frappe_provisioning.api import FrappeStateStore
from frappe_provisioning.tests.integration import IntegrationTestCase
from frappe_provisioning.tests.state_fixtures import check_all_types, check_state, check_state_failure


class TestNativeOwnership(IntegrationTestCase):
	def test_isolated_state_transactions_adoption_and_native_permissions(self):
		check_state(FrappeStateStore())

	def test_all_native_types_and_ddl_settlement(self):
		check_all_types(FrappeStateStore())

	def test_store_permissions_follow_current_user(self):
		import frappe

		store = FrappeStateStore()
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				store.read(["probe"])
		finally:
			frappe.set_user("Administrator")

	def test_failed_ddl_retains_uncertain_claims_after_rollback(self):
		check_state_failure(FrappeStateStore())

	def test_atomic_reservations_across_independent_processes(self):
		import json
		import subprocess
		import sys
		from pathlib import Path
		from uuid import uuid4

		import frappe

		from frappe_provisioning.state import digest

		shared = digest("reservation", uuid4().hex)
		unique = [digest("reservation", uuid4().hex) for _ in range(2)]
		code = """
import sys, json
import frappe
from frappe_provisioning.api import FrappeStateStore
from frappe_provisioning.state import Claim
frappe.init(sys.argv[1],sites_path=sys.argv[2]);frappe.connect()
print('ready',flush=True)
sys.stdin.readline()
try:
    store=FrappeStateStore()
    store.reserve([Claim(sys.argv[3],sys.argv[5],'reserved'),Claim(sys.argv[4],sys.argv[5],'reserved')],run_id=sys.argv[5])
    print(json.dumps({'ok':True}),flush=True)
except Exception:
    print(json.dumps({'ok':False}),flush=True)
finally:frappe.destroy()
"""
		sites = str(Path(frappe.get_site_path()).resolve().parent)
		processes = [
			subprocess.Popen(
				[
					sys.executable,
					"-u",
					"-c",
					code,
					frappe.local.site,
					sites,
					shared,
					unique[i],
					f"contender-{i}",
				],
				stdin=subprocess.PIPE,
				stdout=subprocess.PIPE,
				stderr=subprocess.PIPE,
				text=True,
			)
			for i in range(2)
		]
		try:
			for process in processes:
				self.assertEqual(process.stdout.readline().strip(), "ready")
			for process in processes:
				process.stdin.write("go\n")
				process.stdin.flush()
			results = []
			for process in processes:
				output, error = process.communicate(timeout=30)
				self.assertEqual(process.returncode, 0, error)
				results.append(json.loads(output.strip().splitlines()[-1])["ok"])
			self.assertEqual(sum(results), 1)
			store = FrappeStateStore()
			claims = store.read([shared, *unique])
			self.assertEqual(len(claims), 2)
			self.assertEqual(len({claim.consumer for claim in claims.values()}), 1)
			winner = next(iter(claims.values())).run_id
			store.finish(winner, {key: None for key in claims})
		finally:
			for process in processes:
				if process.poll() is None:
					process.kill()
					process.communicate()

	def test_site_backend_configuration_and_explicit_override(self):
		from unittest.mock import patch

		import frappe

		from frappe_provisioning.api import Provisioner

		with patch.dict(frappe.conf, {"provisioning_state_backend": "frappe"}):
			self.assertIsInstance(Provisioner.from_apps("frappe_provisioning").store, FrappeStateStore)
			self.assertIsNone(Provisioner.from_apps("frappe_provisioning", store=None).store)
		with patch.dict(frappe.conf, {"provisioning_state_backend": "invalid"}):
			from frappe_provisioning.engine.resource import ProvisioningError

			with self.assertRaises(ProvisioningError):
				Provisioner.from_apps("frappe_provisioning")

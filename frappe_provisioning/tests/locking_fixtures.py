"""Independent connection probes, restricted to disposable test sites."""

import json
import subprocess
import sys
from pathlib import Path

import frappe

from frappe_provisioning.api import execution_lock
from frappe_provisioning.engine.locking import lock_name

CHILD = r"""
import json, os, sys
import frappe
from frappe_provisioning.api import execution_lock
from frappe_provisioning.engine.resource import ProvisioningError
frappe.init(sys.argv[1], sites_path=sys.argv[2])
frappe.connect()
mode=sys.argv[3]
try:
    if mode == 'other':
        frappe.db.sql('USE information_schema')
    if mode == 'wait':
        try:
            with execution_lock():
                raise AssertionError('parent lock was not held')
        except ProvisioningError:
            print('waiting', flush=True)
    try:
        with execution_lock(timeout=5 if mode == 'wait' else 0):
            if mode == 'hold':
                print('holding', flush=True)
                sys.stdin.readline()
                os._exit(0)
            print(json.dumps({'status':'acquired'}),flush=True)
    except ProvisioningError:
        print(json.dumps({'status':'blocked'}),flush=True)
finally:
    frappe.destroy()
"""


def child(mode):
	sites = Path(frappe.get_site_path()).resolve().parent
	return subprocess.Popen(
		[sys.executable, "-c", CHILD, frappe.local.site, str(sites), mode],
		stdin=subprocess.PIPE,
		stdout=subprocess.PIPE,
		stderr=subprocess.PIPE,
		text=True,
	)


def finish(process):
	try:
		output, error = process.communicate(timeout=15)
	except BaseException:
		process.kill()
		process.communicate()
		raise
	if process.returncode:
		raise AssertionError(f"lock probe failed: {error}")
	return json.loads(output.strip().splitlines()[-1])


def check_locking():
	database = frappe.db.sql("SELECT DATABASE()")[0][0]
	name = lock_name(database)
	with execution_lock():
		if finish(child("probe"))["status"] != "blocked":
			raise AssertionError("independent process entered an occupied lock")
		with execution_lock():
			pass
		frappe.db.commit()
		frappe.db.sql_ddl("CREATE TABLE IF NOT EXISTS `tabProvisioning Lock Probe` (value int)")
		if finish(child("probe"))["status"] != "blocked":
			raise AssertionError("commit, DDL or nested context released the parent lock")
		if finish(child("other"))["status"] != "acquired":
			raise AssertionError("a different database shared the lock")
		waiter = child("wait")
		if waiter.stdout.readline().strip() != "waiting":
			waiter.kill()
			raise AssertionError("waiter did not encounter contention")
	if finish(waiter)["status"] != "acquired":
		raise AssertionError("waiting caller did not acquire the released lock")
	try:
		with execution_lock():
			raise RuntimeError("expected fixture failure")
	except RuntimeError:
		pass
	if finish(child("probe"))["status"] != "acquired":
		raise AssertionError("exception did not release lock")
	holder = child("hold")
	if holder.stdout.readline().strip() != "holding":
		holder.kill()
		raise AssertionError("connection holder did not acquire lock")
	if frappe.db.sql("SELECT IS_FREE_LOCK(%s)", (name,))[0][0] != 0:
		holder.kill()
		raise AssertionError("connection holder was not visible")
	holder.communicate(input="close", timeout=15)
	if finish(child("probe"))["status"] != "acquired":
		raise AssertionError("terminated connection did not release lock")
	frappe.db.sql_ddl("DROP TABLE IF EXISTS `tabProvisioning Lock Probe`")

"""Connection-owned MariaDB advisory locking; no transaction management."""

import hashlib
import math
from contextlib import contextmanager

from frappe_provisioning.engine.resource import ProvisioningError


def validate_timeout(timeout):
	if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
		raise ValueError("lock timeout must be a finite non-negative number")
	try:
		valid = math.isfinite(timeout) and timeout >= 0
	except OverflowError:
		valid = False
	if not valid:
		raise ValueError("lock timeout must be a finite non-negative number")
	return timeout


def lock_name(database):
	if not isinstance(database, str) or not database:
		raise ProvisioningError("execution lock requires a connected database")
	return "frappe-provisioning:" + hashlib.sha256(database.encode()).hexdigest()[:40]


@contextmanager
def execution_lock(timeout=0):
	"""Hold one acquisition through caller-managed commit/rollback; require MariaDB."""
	validate_timeout(timeout)
	import frappe

	db = frappe.db
	if getattr(db, "db_type", None) != "mariadb":
		raise ProvisioningError("execution locks require MariaDB")
	name = lock_name(db.sql("SELECT DATABASE()")[0][0])
	if db.sql("SELECT GET_LOCK(%s, %s)", (name, timeout))[0][0] != 1:
		raise ProvisioningError("provisioning execution lock could not be acquired")
	connection = db._conn

	def release():
		if db._conn is not connection:
			raise ProvisioningError("execution lock connection changed; ownership cannot be verified")
		if db.sql("SELECT RELEASE_LOCK(%s)", (name,))[0][0] != 1:
			raise ProvisioningError("execution lock was not owned at release")

	# Only an error raised inside this context is primary; an outer handled error must not hide release failures.
	try:
		yield
	except BaseException as primary:
		try:
			release()
		except BaseException as cleanup_error:
			primary.add_note("Lock cleanup failed: " + type(cleanup_error).__name__)
		raise
	else:
		release()

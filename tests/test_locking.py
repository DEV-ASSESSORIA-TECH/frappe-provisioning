from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from frappe_provisioning.api import execution_lock
from frappe_provisioning.engine.locking import lock_name
from frappe_provisioning.engine.resource import ProvisioningError


class TestExecutionLock(TestCase):
	def fake(self, acquire=1, release=1):
		db = SimpleNamespace(db_type="mariadb", _conn=object())
		db.sql = Mock(side_effect=[[("actual_database",)], [(acquire,)], [(release,)]])
		self.enterContext(patch.dict("sys.modules", {"frappe": SimpleNamespace(db=db)}))
		return db

	def test_acquire_and_release_once_on_original_database(self):
		db = self.fake()
		with execution_lock(timeout=0.5):
			self.assertEqual(db.sql.call_count, 2)
		self.assertEqual(db.sql.call_count, 3)
		self.assertEqual(db.sql.call_args.args, ("SELECT RELEASE_LOCK(%s)", (lock_name("actual_database"),)))
		self.assertNotEqual(lock_name("actual_database"), lock_name("other"))
		self.assertLessEqual(len(lock_name("actual_database")), 64)

	def test_invalid_timeout_and_unsupported_backend_fail_before_sql(self):
		db = self.fake()
		for timeout in (-1, float("inf"), float("nan"), True, "1", 10**1000):
			with self.assertRaises(ValueError), execution_lock(timeout=timeout):
				self.fail("must not enter")
		db.db_type = "postgres"
		with self.assertRaises(ProvisioningError), execution_lock():
			self.fail("must not enter")
		db.sql.assert_not_called()

	def test_failed_acquisition_never_releases(self):
		for value in (0, None):
			db = self.fake(acquire=value)
			with self.assertRaises(ProvisioningError), execution_lock():
				self.fail("must not enter")
			self.assertEqual(db.sql.call_count, 2)

	def test_cleanup_preserves_original_and_changed_connection_is_not_unlocked(self):
		db = self.fake(release=0)
		error = RuntimeError("original")
		try:
			with execution_lock():
				raise error
		except RuntimeError as caught:
			self.assertIs(caught, error)
		self.assertTrue(error.__notes__)
		db = self.fake()
		with self.assertRaises(ProvisioningError), execution_lock():
			db._conn = object()
		self.assertEqual(db.sql.call_count, 2)
		self.fake(release=0)
		with self.assertRaises(ProvisioningError), execution_lock():
			pass

	def test_release_failure_is_raised_inside_an_outer_exception_handler(self):
		self.fake(release=0)
		try:
			raise KeyError("handled by the caller")
		except KeyError:
			with self.assertRaises(ProvisioningError), execution_lock():
				pass

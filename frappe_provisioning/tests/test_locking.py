from frappe_provisioning.tests.integration import IntegrationTestCase
from frappe_provisioning.tests.locking_fixtures import check_locking


class TestNativeLocking(IntegrationTestCase):
	def test_independent_processes_ddl_wait_and_connection_termination(self):
		check_locking()

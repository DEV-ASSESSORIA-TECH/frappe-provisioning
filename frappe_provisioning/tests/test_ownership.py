from frappe_provisioning.api import FrappeStateStore
from frappe_provisioning.tests.integration import IntegrationTestCase
from frappe_provisioning.tests.state_fixtures import check_state


class TestNativeOwnership(IntegrationTestCase):
	def test_isolated_state_transactions_adoption_and_native_permissions(self):
		check_state(FrappeStateStore())

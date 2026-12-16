from frappe_provisioning.tests.export_fixtures import check_export
from frappe_provisioning.tests.integration import IntegrationTestCase


class TestNativeExport(IntegrationTestCase):
	def test_native_export_round_trip_and_permissions(self):
		check_export()

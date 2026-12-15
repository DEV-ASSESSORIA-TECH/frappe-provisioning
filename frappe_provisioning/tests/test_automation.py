from frappe_provisioning.tests.automation_fixtures import check_automation
from frappe_provisioning.tests.integration import IntegrationTestCase


class TestAutomationFlow(IntegrationTestCase):
	def test_export_locked_apply_report_and_convergence(self):
		check_automation()

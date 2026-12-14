import frappe

if int(frappe.__version__.split(".")[0]) >= 16:
	from frappe.tests import IntegrationTestCase
else:
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase

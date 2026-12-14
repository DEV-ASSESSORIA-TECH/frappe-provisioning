from typing import ClassVar

import frappe

from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.handlers.document import DocumentHandler


class SingletonHandler(DocumentHandler):
	resource_type = "singleton"
	single: ClassVar[bool] = True
	identity_fields: ClassVar[tuple[str, ...]] = ("doctype",)

	def key(self, spec):
		return spec["doctype"]

	def existing(self, spec):
		doc = frappe.get_doc(spec["doctype"])
		doc.check_permission("read")
		return doc

	def create(self, spec):
		raise ProvisioningError("Singles always exist; use managed to configure them")

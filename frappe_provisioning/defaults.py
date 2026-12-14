"""Shipped resource types shared by the app and embedded API."""

HANDLER_PATHS = {
	"singleton": "frappe_provisioning.handlers.singleton.SingletonHandler",
	"document": "frappe_provisioning.handlers.document.DocumentHandler",
	"custom_field": "frappe_provisioning.handlers.custom_field.CustomFieldHandler",
	"property_setter": "frappe_provisioning.handlers.property_setter.PropertySetterHandler",
}

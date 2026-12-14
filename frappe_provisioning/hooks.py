app_name = "frappe_provisioning"
app_title = "Frappe Provisioning"
app_publisher = "ASSESSORIA TECNOLOGIA E GESTÃO"
app_description = "Declarative configuration provisioning for Frappe apps"
app_email = "contato@assessoriatech.com"
app_license = "apache-2.0"

provisioning_handlers = {
	"singleton": "frappe_provisioning.handlers.singleton.SingletonHandler",
	"document": "frappe_provisioning.handlers.document.DocumentHandler",
	"custom_field": "frappe_provisioning.handlers.custom_field.CustomFieldHandler",
	"property_setter": "frappe_provisioning.handlers.property_setter.PropertySetterHandler",
}

import importlib

from frappe_provisioning.engine.handler import Handler
from frappe_provisioning.engine.resource import ProvisioningError


def get_handlers() -> dict[str, Handler]:
	"""Return one handler instance per resource type, from the `provisioning_handlers` hook of installed apps."""

	from frappe_provisioning.engine.discovery import handler_declarations

	return build_handlers(handler_declarations())


def build_handlers(declarations, *, factory=None) -> dict[str, Handler]:
	"""Build a registry from (consumer, resource-type mapping) declarations."""

	paths: dict[str, tuple[str, str]] = {}

	for app, declared in declarations:
		if not isinstance(declared, dict):
			raise ProvisioningError(f"handler declarations from '{app}' must be a mapping")
		for resource_type, values in declared.items():
			if not isinstance(resource_type, str) or not resource_type:
				raise ProvisioningError("resource types must be non-empty strings")
			for path in values if isinstance(values, list) else [values]:
				if resource_type in paths and paths[resource_type][1] != path:
					raise ProvisioningError(
						f"resource type '{resource_type}' is registered by both "
						f"'{paths[resource_type][0]}' and '{app}'"
					)
				paths[resource_type] = (app, path)

	handlers = {}
	for resource_type, (app, path) in paths.items():
		try:
			module, name = path.rsplit(".", 1)
			handler_class = getattr(importlib.import_module(module), name)
		except Exception as e:
			raise ProvisioningError(f"cannot load '{path}' registered by '{app}': {e}") from e
		if not (isinstance(handler_class, type) and issubclass(handler_class, Handler)):
			raise ProvisioningError(f"'{path}' registered by '{app}' is not a Handler subclass")
		if handler_class.resource_type != resource_type:
			raise ProvisioningError(
				f"'{path}' registered by '{app}' as '{resource_type}' "
				f"declares resource_type '{handler_class.resource_type}'"
			)
		handlers[resource_type] = factory(handler_class) if factory else handler_class()

	return handlers

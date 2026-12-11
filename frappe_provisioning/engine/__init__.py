from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import load_resources
from frappe_provisioning.engine.planner import Plan, build_plan
from frappe_provisioning.engine.registry import get_handlers


def plan() -> Plan:
	"""Compare the manifests of all installed apps with the site. Writes nothing."""
	handlers = get_handlers()
	return build_plan(load_resources(handlers), handlers)


def apply() -> Plan:
	"""Plan and apply the manifests of all installed apps. Does not commit."""
	handlers = get_handlers()
	result = build_plan(load_resources(handlers), handlers)
	execute(result, handlers)
	return result

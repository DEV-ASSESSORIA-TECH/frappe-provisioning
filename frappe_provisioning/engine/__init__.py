from frappe_provisioning.engine.planner import Plan


def plan() -> Plan:
	"""Compare manifests of all installed apps with the site. Writes nothing."""
	from frappe_provisioning.api import Provisioner

	return Provisioner.from_apps().plan()


def apply() -> Plan:
	"""Apply manifests of all installed apps. The caller owns the transaction."""
	from frappe_provisioning.api import Provisioner

	return Provisioner.from_apps().apply()

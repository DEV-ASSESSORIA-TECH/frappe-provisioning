"""Versioned machine reports with opt-in, credential-filtered values."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from math import isfinite

from frappe_provisioning.engine.comparison import MISSING
from frappe_provisioning.engine.export import sensitive_name
from frappe_provisioning.engine.json_values import dumps
from frappe_provisioning.handlers.child_tables import TableChanges


def safe_value(value, seen=None):
	if value is MISSING:
		return {"missing": True}
	if value is None or isinstance(value, (str, bool, int)):
		return value
	if isinstance(value, Decimal):
		return value if value.is_finite() else {"unsupported": "non_finite_number"}
	if isinstance(value, float):
		return value if isfinite(value) else {"unsupported": "non_finite_number"}
	if isinstance(value, (datetime, date, time)):
		return value.isoformat()
	if isinstance(value, timedelta):
		from frappe_provisioning.handlers.document_fields import normalize

		try:
			return normalize("Time", value, stored=True)
		except Exception:
			return {"unsupported": "timedelta"}
	if isinstance(value, TableChanges):
		value = value.details
	if not isinstance(value, (dict, list, tuple)):
		return {"unsupported": type(value).__name__}
	seen = set() if seen is None else seen
	if id(value) in seen:
		return {"unsupported": "cyclic_value"}
	seen.add(id(value))
	try:
		if isinstance(value, dict):
			return {
				key: {"redacted": True} if sensitive_name(key) else safe_value(item, seen)
				for key, item in value.items()
				if isinstance(key, str)
			}
		return [safe_value(item, seen) for item in value]
	finally:
		seen.remove(id(value))


def field_value(field, value):
	if sensitive_name(field):
		return {"redacted": True}
	return {"present": False} if value is MISSING else {"present": True, "value": safe_value(value)}


def change_report(change, include_values):
	resource = change.resource
	protected = (
		resource.spec.get("fieldtype") == "Password" or resource.spec.get("property_type") == "Password"
	)
	protected = (
		protected
		or sensitive_name(resource.spec.get("fieldname"))
		or sensitive_name(resource.spec.get("field_name"))
	)
	result = {
		"source": {"app": resource.source.app, "path": resource.source.path, "index": resource.source.index},
		"id": resource.id,
		"type": resource.type,
		"policy": resource.policy,
		"action": change.action,
		"exists": change.exists,
		"differences": [],
	}
	protected = protected or (
		resource.type == "property_setter" and resource.spec.get("property") == "default"
	)
	for name, (before, after) in change.differences.items():
		item = {"field": name}
		if include_values:
			hide = protected or (
				resource.type == "custom_field" and name == "default" and not resource.spec.get("fieldtype")
			)
			item.update(
				before=field_value("password" if hide else name, before),
				after=field_value("password" if hide else name, after),
			)
		result["differences"].append(item)
	return result


def format_json_report(plan=None, *, operation, error=None, include_values=False):
	"""Return one JSON document, never raw specs, physical identities or exception messages."""
	if operation not in {"plan", "apply"}:
		raise ValueError("report operation must be plan or apply")
	if not isinstance(include_values, bool):
		raise TypeError("include_values must be a boolean")
	state = plan.execution if plan is not None else None
	status = (
		"error"
		if error is not None or (state and state.status == "failed")
		else "violations"
		if plan and (plan.violations or plan.final_violations)
		else "unstable"
		if plan and plan.unstable
		else "success"
	)

	def describe(changes):
		return [change_report(change, include_values) for change in changes]

	result = {
		"format_version": 1,
		"operation": operation,
		"status": status,
		"values_included": include_values,
		"summary": None,
		"changes": [],
		"violations": [],
		"unstable": [],
		"final_violations": [],
		"applied": None,
		"execution": None,
		"error": {"type": type(error).__name__} if error is not None else None,
		"sources": [],
	}
	if plan is not None:
		result.update(
			sources=safe_value(plan.sources),
			summary={
				**{
					action: len(plan.by_action(action))
					for action in ("create", "update", "unchanged", "violation")
				},
				"unstable": len(plan.unstable),
				"final_violations": len(plan.final_violations),
				"applied": len(plan.applied) if plan.applied is not None else None,
			},
			changes=describe(plan.changes),
			violations=describe(plan.violations),
			unstable=describe(plan.unstable),
			final_violations=describe(plan.final_violations),
			applied=describe(plan.applied) if plan.applied is not None else None,
		)
	if state is not None:
		result["execution"] = {
			"status": state.status,
			"stage": state.stage,
			"schema_attempted": state.schema_attempted,
			"current_batch": describe(state.current_batch),
			"writes_are_confirmed_commits": False,
		}
	return dumps(result)

"""Combined portable export, locked apply and JSON report acceptance checks."""

from pathlib import Path
from tempfile import TemporaryDirectory

import frappe

from frappe_provisioning.api import (
	ManifestSource,
	Provisioner,
	execution_lock,
	format_json_report,
	get_schema,
)
from frappe_provisioning.engine.json_values import dumps, loads
from frappe_provisioning.tests.export_fixtures import check_export, selection


def check_automation(output=None):
	def verify(manifest, initial, handlers):
		for kind in ("manifest", "selection", "report"):
			if get_schema(kind)["$schema"] != "https://json-schema.org/draft/2020-12/schema":
				raise AssertionError("packaged schema is unavailable")
		with TemporaryDirectory() as directory:
			root = Path(directory)
			(root / "manifest.json").write_text(dumps(manifest), encoding="utf-8")
			provisioner = Provisioner(
				manifests=[ManifestSource("export", root, ("manifest.json",))], handlers=handlers
			)
			with execution_lock():
				try:
					result = provisioner.apply()
					frappe.db.commit()
				except BaseException:
					frappe.db.rollback()
					raise
			report = format_json_report(result, operation="apply")
			values_report = format_json_report(result, operation="apply", include_values=True)
			if loads(report)["status"] != "success" or len(result.applied) != 4:
				raise AssertionError("locked apply did not complete all exported types")
			converged = provisioner.plan()
			if converged.writes or converged.violations or frappe.db.transaction_writes:
				raise AssertionError("combined flow did not converge without further writes")
			if output is not None:
				destination = Path(output)
				destination.mkdir(parents=True, exist_ok=True)
				for name, value in (
					("manifest", dumps(manifest)),
					("selection", dumps(selection())),
					("report", report),
					("report-values", values_report),
					("report-plan", format_json_report(converged, operation="plan")),
				):
					(destination / f"{name}.json").write_text(value, encoding="utf-8")
			return result

	check_export(verify=verify)

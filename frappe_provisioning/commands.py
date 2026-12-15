import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import click
import frappe
from frappe.commands import get_site, pass_context

from frappe_provisioning import engine
from frappe_provisioning.api import Provisioner, execution_lock, export_resources, format_json_report
from frappe_provisioning.engine.json_values import dumps, loads
from frappe_provisioning.engine.report import format_execution, format_plan
from frappe_provisioning.engine.resource import ProvisioningError


@click.group("provisioning")
def provisioning():
	"""Plan and apply the provisioning manifests of installed apps."""


@provisioning.command("plan")
@click.option("--format", "output_format", type=click.Choice(["text", "json"]), default="text")
@click.option("--include-values", is_flag=True)
@pass_context
def plan(context, output_format="text", include_values=False):
	"""Show the changes needed to make the site match the manifests. Writes nothing.

	Exits with status 1 when the plan has violations."""
	if output_format == "json":
		return run_json(context, "plan", include_values=include_values)
	if include_values:
		raise click.UsageError("--include-values requires --format json")
	site = get_site(context)
	frappe.init(site)
	try:
		frappe.connect()
		result = engine.plan()
	except ProvisioningError as e:
		raise click.ClickException(str(e)) from e
	finally:
		preserve_cleanup(frappe.destroy)

	click.echo(format_plan(result))
	if result.violations:
		raise SystemExit(1)


@provisioning.command("apply")
@click.option("--lock-timeout", type=float, default=0, show_default=True)
@click.option("--format", "output_format", type=click.Choice(["text", "json"]), default="text")
@click.option("--include-values", is_flag=True)
@pass_context
def apply(context, output_format="text", include_values=False, lock_timeout=0):
	"""Apply the manifests to the site and commit.

	Exits with status 1 when final state is unstable or validation fails."""
	if output_format == "json":
		return run_json(context, "apply", include_values=include_values, lock_timeout=lock_timeout)
	if include_values:
		raise click.UsageError("--include-values requires --format json")

	state = {"provisioner": None}
	try:
		frappe.init(get_site(context))
		frappe.connect()
		result = apply_connected(state, lock_timeout)
	except ProvisioningError as error:
		preserve_cleanup(lambda: report_failure(state["provisioner"]))
		raise click.ClickException(str(error)) from error
	except BaseException:
		preserve_cleanup(lambda: report_failure(state["provisioner"]))
		raise
	finally:
		preserve_cleanup(frappe.destroy)

	click.echo(format_plan(result))
	if result.unstable:
		raise SystemExit(1)


def preserve_cleanup(action):
	primary = sys.exception()
	try:
		action()
	except BaseException as cleanup_error:
		if primary is None:
			raise
		primary.add_note("Cleanup failed: " + type(cleanup_error).__name__)


def apply_connected(state, timeout):
	with execution_lock(timeout=timeout):
		try:
			state["provisioner"] = Provisioner.from_apps()
			result = state["provisioner"].apply()
			frappe.db.commit()
			return result
		except BaseException:
			preserve_cleanup(frappe.db.rollback)
			raise


def run_json(context, operation, *, include_values, lock_timeout=0):
	result = None
	state = {"provisioner": None}
	error = None
	with redirect_stdout(click.get_text_stream("stderr")):
		try:
			frappe.init(get_site(context))
			frappe.connect()
			result = engine.plan() if operation == "plan" else apply_connected(state, lock_timeout)
		except BaseException as primary:
			error = primary
			provisioner = state["provisioner"]
			result = provisioner.last_plan if provisioner is not None else None
		finally:
			try:
				frappe.destroy()
			except BaseException as cleanup_error:
				if error is None:
					error = cleanup_error
				else:
					error.add_note("Cleanup failed: " + type(cleanup_error).__name__)
	try:
		text = format_json_report(result, operation=operation, error=error, include_values=include_values)
	except Exception as report_error:
		text = dumps(
			{
				"format_version": 1,
				"operation": operation,
				"status": "error",
				"values_included": False,
				"summary": None,
				"changes": [],
				"violations": [],
				"unstable": [],
				"final_violations": [],
				"applied": None,
				"execution": None,
				"error": {"type": type(error or report_error).__name__},
			}
		)
		error = error or report_error
	click.echo(text)
	if error is not None or (
		result is not None and (result.violations or result.final_violations or result.unstable)
	):
		raise SystemExit(1)


@provisioning.command("export")
@click.option(
	"--selection",
	"selection_path",
	required=True,
	type=click.Path(exists=True, dir_okay=False, path_type=Path),
)
@click.option("--policy", required=True, type=click.Choice(["managed", "default", "validate"]))
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--force", is_flag=True, help="Replace an existing output file.")
@pass_context
def export(context, selection_path, policy, output, force):
	"""Export explicitly selected resources without changing site data."""
	if output is not None:
		if output.resolve() == selection_path.resolve() or (
			output.exists() and os.path.samefile(output, selection_path)
		):
			raise click.ClickException("output must not overwrite the selection")
		if output.exists() and not force:
			raise click.ClickException("output exists; use --force to replace it")
	try:
		selection = loads(selection_path.read_text(encoding="utf-8"))
		with redirect_stdout(click.get_text_stream("stderr")):
			frappe.init(get_site(context))
			try:
				frappe.connect()
				manifest = export_resources(selection, policy=policy)
			finally:
				preserve_cleanup(frappe.destroy)
		text = dumps(manifest) + "\n"
		if output is None:
			click.echo(text, nl=False)
		else:
			write_export(output, text, force=force)
	except (ProvisioningError, ValueError, OSError) as error:
		raise click.ClickException(str(error)) from error


def write_export(output, text, *, force):
	"""Publish only a completed export, without truncating an existing destination."""
	with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as stream:
		temporary = Path(stream.name)
		try:
			stream.write(text)
			stream.flush()
			os.fsync(stream.fileno())
		except BaseException:
			temporary.unlink(missing_ok=True)
			raise
	try:
		if force:
			os.replace(temporary, output)
		else:
			os.link(temporary, output)
	finally:
		temporary.unlink(missing_ok=True)


def report_failure(provisioner):
	result = provisioner.last_plan if provisioner is not None else None
	if result is not None and result.execution is not None:
		click.echo(format_execution(result), err=True)
		click.echo("Rollback affects only the open transaction; earlier commits cannot be undone.", err=True)


commands = [provisioning]

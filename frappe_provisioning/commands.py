import os
import tempfile
from contextlib import contextmanager, redirect_stdout
from pathlib import Path

import click
import frappe
from frappe.commands import get_site, pass_context

from frappe_provisioning import engine
from frappe_provisioning.api import Provisioner, execution_lock, export_resources, format_json_report
from frappe_provisioning.engine.json_values import dumps, loads
from frappe_provisioning.engine.locking import validate_timeout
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
	with cleanup_after(frappe.destroy):
		try:
			frappe.connect()
			result = engine.plan()
		except ProvisioningError as e:
			raise click.ClickException(str(e)) from e

	click.echo(format_plan(result))
	if result.violations:
		raise SystemExit(1)


@provisioning.command("apply")
@click.option(
	"--lock-timeout",
	type=float,
	default=0,
	show_default=True,
	callback=lambda context, parameter, value: checked_timeout(value),
	help="Seconds to wait for the execution lock; 0 fails immediately.",
)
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
	with cleanup_after(frappe.destroy):
		try:
			frappe.init(get_site(context))
			frappe.connect()
			result = apply_connected(state, lock_timeout)
		except ProvisioningError as error:
			preserve_cleanup(lambda: report_failure(state["provisioner"]), error)
			raise click.ClickException(str(error)) from error
		except BaseException as error:
			preserve_cleanup(lambda: report_failure(state["provisioner"]), error)
			raise

	click.echo(format_plan(result))
	if settlement := settlement_error(state["provisioner"]):
		report_settlement(settlement)
		raise SystemExit(1)
	if result.unstable:
		raise SystemExit(1)


def settlement_error(provisioner):
	return getattr(provisioner, "settlement_error", None) if provisioner is not None else None


def report_settlement(error):
	click.echo(
		f"Changes were committed, but ownership state could not be settled ({type(error).__name__}). "
		"Affected resources stay reserved: review them and adopt them explicitly.",
		err=True,
	)


def checked_timeout(value):
	try:
		return validate_timeout(value)
	except ValueError as error:
		raise click.BadParameter(str(error)) from error


def preserve_cleanup(action, primary):
	"""Run cleanup after `primary` without letting a cleanup failure replace it."""
	try:
		action()
	except BaseException as cleanup_error:
		primary.add_note("Cleanup failed: " + type(cleanup_error).__name__)


@contextmanager
def cleanup_after(action):
	"""Run `action` on exit; a cleanup failure is raised only when the block succeeded."""
	try:
		yield
	except BaseException as primary:
		preserve_cleanup(action, primary)
		raise
	else:
		action()


def apply_connected(state, timeout):
	with execution_lock(timeout=timeout):
		try:
			state["provisioner"] = Provisioner.from_apps()
			result = state["provisioner"].apply()
			frappe.db.commit()
			return result
		except BaseException as error:
			preserve_cleanup(frappe.db.rollback, error)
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
			if settlement := settlement_error(state["provisioner"]):
				report_settlement(settlement)
				error = settlement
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
	if isinstance(error, ProvisioningError):
		click.echo(f"Error: {error}", err=True)
	elif error is not None:
		click.echo(f"Error: {type(error).__name__}; native messages are omitted from JSON mode", err=True)
	if error is not None or (
		result is not None and (result.violations or result.final_violations or result.unstable)
	):
		raise SystemExit(1)


@provisioning.command("adopt")
@click.option("--resource", "references", multiple=True, help="Explicit consumer:resource_id.")
@click.option(
	"--pending",
	is_flag=True,
	help="Select every existing managed resource that only awaits a first adoption.",
)
@click.option(
	"--app", "apps", multiple=True, help="Limit --pending to these consumer apps or external sources."
)
@click.option(
	"--apply", "confirm", is_flag=True, help="Record ownership; the default is a read-only preview."
)
@click.option(
	"--lock-timeout", type=float, default=0, callback=lambda context, parameter, value: checked_timeout(value)
)
@click.option("--format", "output_format", type=click.Choice(["text", "json"]), default="text")
@pass_context
def adopt(context, references, pending, apps, confirm, lock_timeout, output_format):
	"""Adopt explicit existing resources without modifying their values."""
	if bool(references) == pending:
		raise click.UsageError("use either --resource or --pending")
	if apps and not pending:
		raise click.UsageError("--app requires --pending")
	selected = apps or tuple(dict.fromkeys(ref.split(":", 1)[0] for ref in references))

	def operation():
		from frappe_provisioning.state.adoption import AdoptionResult

		provisioner = Provisioner.from_apps(*selected)
		chosen = references or provisioner.adoption_candidates()
		if not chosen:
			return AdoptionResult((), False)
		return provisioner.adopt(*chosen, dry_run=False) if confirm else provisioner.adopt(*chosen)

	with redirect_stdout(click.get_text_stream("stderr")), cleanup_after(frappe.destroy):
		frappe.init(get_site(context))
		frappe.connect()
		try:
			if confirm:
				with execution_lock(timeout=lock_timeout):
					result = operation()
			else:
				result = operation()
		except ProvisioningError as error:
			raise click.ClickException(str(error)) from error
	if output_format == "json":
		click.echo(result.to_json())
	elif not result.references:
		click.echo("Nothing to adopt")
	else:
		click.echo(("Adopted: " if result.applied else "Would adopt: ") + ", ".join(result.references))


@provisioning.command("recover")
@click.option("--resource", "references", multiple=True, required=True)
@click.option(
	"--apply", "confirm", is_flag=True, help="Release unresolved own reservations for absent targets."
)
@click.option(
	"--lock-timeout", type=float, default=0, callback=lambda context, parameter, value: checked_timeout(value)
)
@click.option("--format", "output_format", type=click.Choice(["text", "json"]), default="text")
@pass_context
def recover(context, references, confirm, lock_timeout, output_format):
	"""Preview or release abandoned reservations; never release confirmed ownership."""
	with redirect_stdout(click.get_text_stream("stderr")), cleanup_after(frappe.destroy):
		frappe.init(get_site(context))
		frappe.connect()
		try:
			if confirm:
				with execution_lock(timeout=lock_timeout):
					result = Provisioner.from_apps(
						*dict.fromkeys(ref.split(":", 1)[0] for ref in references)
					).recover(*references, dry_run=False)
			else:
				result = Provisioner.from_apps(
					*dict.fromkeys(ref.split(":", 1)[0] for ref in references)
				).recover(*references)
		except ProvisioningError as error:
			raise click.ClickException(str(error)) from error
	click.echo(
		result.to_json()
		if output_format == "json"
		else ("Recovered reservations: " if result.applied else "Would recover reservations: ")
		+ ", ".join(result.references)
	)


@provisioning.group("history")
def history():
	"""Read durable execution observations without loading manifests."""


@history.command("list")
@click.option("--app", "consumer")
@click.option("--limit", type=click.IntRange(1, 200), default=50, show_default=True)
@click.option("--before")
@click.option("--format", "output_format", type=click.Choice(["text", "json"]), default="text")
@pass_context
def history_list(context, consumer, limit, before, output_format):
	"""List recent runs; --before continues a previous page."""
	return read_history(context, "list", output_format, consumer=consumer, limit=limit, before=before)


@history.command("show")
@click.argument("run_id")
@click.option("--limit", type=click.IntRange(1, 200), default=100, show_default=True)
@click.option("--after", type=click.IntRange(min=0), default=0)
@click.option("--format", "output_format", type=click.Choice(["text", "json"]), default="text")
@pass_context
def history_show(context, run_id, limit, after, output_format):
	"""Show one run and a bounded page of its events."""
	return read_history(context, "show", output_format, run_id=run_id, limit=limit, after=after)


@history.command("prune")
@click.option(
	"--older-than-days",
	"days",
	type=click.IntRange(min=1),
	required=True,
	help="Remove settled runs started more than this many days ago.",
)
@click.option("--apply", "confirm", is_flag=True, help="Delete; the default is a read-only count.")
@click.option("--format", "output_format", type=click.Choice(["text", "json"]), default="text")
@pass_context
def history_prune(context, days, confirm, output_format):
	"""Count or delete old settled runs and their events; pending runs are always kept."""
	from frappe_provisioning.state.history import retention_cutoff

	return read_history(context, "prune", output_format, before=retention_cutoff(days), dry_run=not confirm)


def read_history(context, action, output_format, **options):
	from frappe_provisioning.state.frappe_store import configured_store
	from frappe_provisioning.state.history import HistoryStore

	result = None
	error = None
	with redirect_stdout(click.get_text_stream("stderr")):
		try:
			with cleanup_after(frappe.destroy):
				frappe.init(get_site(context))
				frappe.connect()
				store = configured_store()
				if not isinstance(store, HistoryStore):
					raise ProvisioningError("configured state store does not support execution history")
				operation = {"list": store.list_runs, "show": store.get_run, "prune": store.prune_runs}[
					action
				]
				result = operation(**options)
		except Exception as primary:
			error = primary
	if error is not None:
		if output_format == "json":
			click.echo(
				dumps(
					{
						"format_version": 1,
						"operation": "history_" + action,
						"status": "error",
						"error": {"type": type(error).__name__},
					}
				)
			)
		click.echo(
			f"History {'prune' if action == 'prune' else 'read'} failed: " + type(error).__name__, err=True
		)
		raise SystemExit(1)
	if output_format == "json":
		click.echo(dumps(result))
	elif action == "prune":
		verb = "Deleted" if result["applied"] else "Would delete"
		click.echo(
			f"{verb} {result['runs']} runs and {result['events']} events started before {result['before']}"
		)
	elif action == "list":
		for run in result["runs"]:
			click.echo(f"{run['run_id']}  {run['operation']}  {run['status']}  {run['transaction_outcome']}")
		if result["next_cursor"]:
			click.echo("Next page: --before " + result["next_cursor"])
	else:
		run = result["run"]
		click.echo(f"{run['run_id']}: {run['status']} ({run['transaction_outcome']})")
		for event in result["events"]:
			click.echo(f"{event['sequence']}: {event['kind']}")
		if result["next_event_cursor"] is not None:
			click.echo(f"Next events: --after {result['next_event_cursor']}")


@provisioning.command("sources")
@click.option("--format", "output_format", type=click.Choice(["text", "json"]), default="text")
@pass_context
def sources(context, output_format):
	"""List the external sources configured for the site, with their groups and Git revisions.

	Reads no manifest content and writes nothing. Exits with status 1 when a source is unusable."""
	from frappe_provisioning.engine.discovery import configured_sources
	from frappe_provisioning.engine.provenance import clean_revision_error, git_revision
	from frappe_provisioning.engine.report import format_sources

	described, problems, error = [], [], None
	with redirect_stdout(click.get_text_stream("stderr")):
		try:
			with cleanup_after(frappe.destroy):
				frappe.init(get_site(context))
				frappe.connect()
				for source in configured_sources():
					revision = git_revision(source.root, files=source.revision_files())
					described.append(source.describe(revision, files=True))
					if source.require_clean_git and (problem := clean_revision_error(source.name, revision)):
						problems.append(problem)
		except ProvisioningError as primary:
			error = primary
	if output_format == "json":
		click.echo(
			dumps(
				{
					"format_version": 1,
					"operation": "sources",
					"status": "error" if error is not None or problems else "success",
					"sources": described,
					"error": {"type": type(error).__name__} if error is not None else None,
					"problems": problems,
				}
			)
		)
	elif described:
		click.echo(format_sources(described))
	elif error is None:
		click.echo("No external sources configured")
	for message in ([str(error)] if error is not None else []) + problems:
		click.echo(f"Error: {message}", err=True)
	if error is not None or problems:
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
			with cleanup_after(frappe.destroy):
				frappe.connect()
				manifest = export_resources(selection, policy=policy)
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

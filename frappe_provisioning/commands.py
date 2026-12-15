import click
import frappe
from frappe.commands import get_site, pass_context

from frappe_provisioning import engine
from frappe_provisioning.api import Provisioner
from frappe_provisioning.engine.report import format_execution, format_plan
from frappe_provisioning.engine.resource import ProvisioningError


@click.group("provisioning")
def provisioning():
	"""Plan and apply the provisioning manifests of installed apps."""


@provisioning.command("plan")
@pass_context
def plan(context):
	"""Show the changes needed to make the site match the manifests. Writes nothing.

	Exits with status 1 when the plan has violations."""
	site = get_site(context)
	frappe.init(site)
	try:
		frappe.connect()
		result = engine.plan()
	except ProvisioningError as e:
		raise click.ClickException(str(e)) from e
	finally:
		frappe.destroy()

	click.echo(format_plan(result))
	if result.violations:
		raise SystemExit(1)


@provisioning.command("apply")
@pass_context
def apply(context):
	"""Apply the manifests to the site and commit.

	Exits with status 1 when a resource is unstable: the site changed a declared value on save."""
	site = get_site(context)
	frappe.init(site)
	connected = False
	provisioner = None
	try:
		frappe.connect()
		connected = True
		provisioner = Provisioner.from_apps()
		result = provisioner.apply()
		frappe.db.commit()
	except ProvisioningError as e:
		if connected:
			frappe.db.rollback()
			report_failure(provisioner)
		raise click.ClickException(str(e)) from e
	except Exception:
		if connected:
			frappe.db.rollback()
			report_failure(provisioner)
		raise
	finally:
		frappe.destroy()

	click.echo(format_plan(result))
	if result.unstable:
		raise SystemExit(1)


def report_failure(provisioner):
	result = provisioner.last_plan if provisioner is not None else None
	if result is not None and result.execution is not None:
		click.echo(format_execution(result), err=True)
		click.echo("Rollback affects only the open transaction; earlier commits cannot be undone.", err=True)


commands = [provisioning]

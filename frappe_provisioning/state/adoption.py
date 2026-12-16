"""Explicit adoption is administrative metadata, not a resource mutation."""

from dataclasses import asdict, dataclass
from uuid import uuid4

from frappe_provisioning.engine.json_values import dumps
from frappe_provisioning.engine.manifest import load_manifest_sources
from frappe_provisioning.engine.planner import Change
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.state import Claim
from frappe_provisioning.state.ownership import identity, needs_adoption, require_lock


@dataclass(frozen=True)
class AdoptionResult:
	references: tuple[str, ...]
	applied: bool
	operation: str = "adopt"

	def to_json(self):
		return dumps({"format_version": 1, **asdict(self)})


def adoption_candidates(provisioner):
	"""List first adoptions from a read-only plan; foreign, replaced or unresolved claims stay manual."""
	if provisioner.store is None:
		raise ProvisioningError("adoption requires an explicit persistent state store")
	pending = [change.resource for change in provisioner.plan().violations if needs_adoption(change)]
	if missing := [resource for resource in pending if resource.id is None]:
		raise ProvisioningError(
			"declare an id before adopting: " + ", ".join(str(resource.source) for resource in missing)
		)
	return tuple(dict.fromkeys(f"{resource.source.app}:{resource.id}" for resource in pending))


def check_request(provisioner, references, *, dry_run=True):
	import frappe

	frappe.only_for("System Manager")
	if provisioner.store is None:
		raise ProvisioningError("adoption requires an explicit persistent state store")
	if (
		not isinstance(dry_run, bool)
		or not references
		or any(not isinstance(ref, str) or ref.count(":") != 1 for ref in references)
	):
		raise ProvisioningError("adoption requires explicit app:ID references and a boolean dry_run")
	if len(references) != len(set(references)):
		raise ProvisioningError("duplicate adoption reference")
	if not dry_run:
		require_lock()
		if frappe.db.transaction_writes:
			raise ProvisioningError("adoption requires a clean transaction; finish prior writes explicitly")


def selection_operation(provisioner, references, *, dry_run, recovery, run_id=None):
	# Enforces require_clean_git: adoption records ownership of what the source declares.
	provisioner.describe_sources()
	resources = load_manifest_sources(provisioner.manifests, provisioner.handlers)
	by_id = {
		f"{resource.source.app}:{resource.id}": resource for resource in resources if resource.id is not None
	}
	if any(ref not in by_id for ref in references):
		raise ProvisioningError("adoption reference is not in the selected manifest sources")
	claims = []
	targets = set()
	for reference in references:
		resource = by_id[reference]
		handler = provisioner.handlers[resource.type]
		if recovery:
			handler.check_recovery(resource.spec)
			item = identity(handler, resource)
			if item.physical:
				raise ProvisioningError("existing resources must be adopted, not recovered as missing")
			existing = provisioner.store.read(item.keys)
			if any(
				claim.consumer != resource.source.app or claim.status == "owned"
				for claim in existing.values()
			):
				raise ProvisioningError("recovery cannot release confirmed or foreign ownership")
			claims.extend(existing.values())
			continue
		current = handler.read(resource.spec)
		if current is None:
			raise ProvisioningError("cannot adopt a missing resource")
		# Native write guards apply even when the declaration already matches the site.
		handler.check_adoption(resource.spec)
		item = identity(handler, resource)
		if not item.physical:
			raise ProvisioningError("cannot adopt an unresolved resource")
		if item.physical in targets:
			raise ProvisioningError("duplicate physical adoption target")
		targets.add(item.physical)
		existing = provisioner.store.read(item.keys)
		if any(claim.consumer != resource.source.app for claim in existing.values()):
			raise ProvisioningError("cannot transfer ownership from another consumer")
		claims.extend(Claim(key, resource.source.app, "owned", token=item.token) for key in item.keys)
	if not dry_run:
		run_id = run_id or uuid4().hex
		provisioner.store.reserve(claims, run_id=run_id, adoption=True)
		provisioner.store.finish(run_id, {claim.key: None if recovery else claim for claim in claims})
		verified = provisioner.store.read([claim.key for claim in claims])
		if any(verified.get(claim.key) != (None if recovery else claim) for claim in claims):
			raise ProvisioningError("adoption settlement could not be verified")
	return AdoptionResult(tuple(references), not dry_run, "recover" if recovery else "adopt")


def adopt(provisioner, references, *, dry_run=True, recovery=False):
	check_request(provisioner, references, dry_run=dry_run)
	if dry_run:
		return selection_operation(provisioner, references, dry_run=True, recovery=recovery)
	from frappe_provisioning.state.journal import begin_journal, note_failure

	journal = begin_journal(
		provisioner.store, "recover" if recovery else "adopt", [ref.split(":", 1)[0] for ref in references]
	)
	provisioner.last_run_id = journal.run_id if journal else None
	try:
		result = selection_operation(
			provisioner,
			references,
			dry_run=False,
			recovery=recovery,
			run_id=journal.run_id if journal else None,
		)
		if journal:
			journal.execution(references=references)
			journal.transaction("state_committed")
		return result
	except BaseException as error:
		note_failure(journal, None, error, references=references, metadata=True)
		raise
	finally:
		if journal:
			journal.close()

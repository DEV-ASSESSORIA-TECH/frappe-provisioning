from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from test_state_store import DictStore

from frappe_provisioning.api import ManifestSource, Provisioner
from frappe_provisioning.engine.json_values import dumps
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.state import Claim, OwnershipIdentity, digest
from frappe_provisioning.tests.utils import MemoryHandler


class Callbacks:
	def __init__(self):
		self.callbacks = []

	def add(self, callback):
		self.callbacks.append(callback)

	def run(self):
		for callback in self.callbacks:
			callback()
		self.callbacks = []


class OwnedMemory(MemoryHandler):
	def check_recovery(self, spec):
		pass

	def ownership_identity(self, spec):
		exists = spec["name"] in self.store

		return OwnershipIdentity(
			digest("logical", spec["name"]),
			digest("physical", spec["name"]) if exists else None,
			"created" if exists else "",
			candidate=digest("physical", spec["name"]) if not exists else None,
		)


class OwnershipTestCase(TestCase):
	def setUp(self):
		self.root = Path(self.enterContext(TemporaryDirectory()))
		self.file = self.root / "manifest.json"
		self.handler = OwnedMemory()
		self.store = DictStore()
		self.db = SimpleNamespace(after_commit=Callbacks(), after_rollback=Callbacks(), transaction_writes=0)
		self.enterContext(patch.dict("sys.modules", {"frappe": SimpleNamespace(db=self.db, only_for=Mock())}))
		self.lock = self.enterContext(patch("frappe_provisioning.state.ownership.require_lock"))
		self.write()
		self.provisioner = Provisioner(
			manifests=[ManifestSource("consumer", self.root, ("manifest.json",))],
			handlers={"memory": self.handler},
			store=self.store,
		)

	def write(self, policy="managed"):
		self.file.write_text(
			dumps(
				{
					"policy": policy,
					"resources": [
						{"type": "memory", "id": "setting", "spec": {"name": "setting", "label": "desired"}}
					],
				}
			)
		)


class TestOwnership(OwnershipTestCase):
	def test_plan_is_read_only_and_existing_managed_needs_adoption(self):
		self.handler.store["setting"] = {"name": "setting", "label": "desired"}
		plan = self.provisioner.plan()
		self.assertEqual(len(plan.violations), 1)
		self.assertEqual(self.store.writes, 0)
		with self.assertRaises(ProvisioningError):
			self.provisioner.apply()
		self.assertFalse(self.handler.calls)

	def test_creation_reserves_until_commit_and_rejects_other_consumer(self):
		plan = self.provisioner.apply()
		self.assertEqual(len(plan.applied), 1)
		self.assertTrue(all(c.status == "reserved" for c in self.store.claims.values()))
		self.assertFalse(self.provisioner.plan().violations)
		self.db.after_commit.run()
		self.assertTrue(all(c.status == "owned" for c in self.store.claims.values()))
		other = Provisioner(
			manifests=[ManifestSource("other", self.root, ("manifest.json",))],
			handlers={"memory": self.handler},
			store=self.store,
		)
		self.assertEqual(len(other.plan().violations), 1)
		self.assertFalse(self.provisioner.plan().writes)

	def test_rollback_releases_uncommitted_creations_but_not_ddl_persisted_ones(self):
		self.provisioner.apply()
		self.handler.store.clear()
		self.db.after_rollback.run()
		self.assertEqual(self.store.claims, {})
		self.provisioner.apply()
		self.db.after_rollback.run()
		self.assertTrue(all(c.status == "owned" for c in self.store.claims.values()))

	def test_validate_and_existing_default_do_not_claim_or_block_foreign_owner(self):
		self.handler.store["setting"] = {"name": "setting", "label": "desired"}
		key = self.handler.ownership_identity({"name": "setting"}).physical
		self.store.claims[key] = Claim(key, "foreign", "owned", token="created")
		for policy in ("default", "validate"):
			self.write(policy)
			self.assertFalse(self.provisioner.plan().violations)
			self.provisioner.apply()
			self.db.after_commit.run()
		self.assertEqual(len(self.store.claims), 1)

	def test_native_failure_retains_exception_and_uncertain_state(self):
		error = RuntimeError("native failure")
		self.handler.create = lambda spec: (_ for _ in ()).throw(error)
		with self.assertRaises(RuntimeError) as caught:
			self.provisioner.apply()
		self.assertIs(caught.exception, error)
		self.assertTrue(all(c.status == "uncertain" for c in self.store.claims.values()))
		self.assertEqual(self.provisioner.last_plan.execution.status, "failed")
		self.db.after_rollback.run()
		self.assertFalse(self.store.claims)

	def test_lock_is_required_before_manifest_reads_and_legacy_handlers_stay_compatible(self):
		self.lock.side_effect = ProvisioningError("lock required")
		self.file.write_text("invalid json")
		with self.assertRaisesRegex(ProvisioningError, "lock required"):
			self.provisioner.apply()
		self.assertIsNone(self.provisioner.last_plan)
		self.write()
		legacy = Provisioner(manifests=self.provisioner.manifests, handlers={"memory": MemoryHandler()})
		self.assertEqual(len(legacy.apply().applied), 1)
		unsupported = Provisioner(
			manifests=self.provisioner.manifests, handlers={"memory": MemoryHandler()}, store=self.store
		)
		with self.assertRaisesRegex(ProvisioningError, "not supported"):
			unsupported.plan()

	def test_missing_record_with_foreign_reserved_name_is_not_recreated(self):
		key = digest("physical", "setting")
		self.store.claims[key] = Claim(key, "other", "owned", token="old-incarnation")
		self.assertEqual(len(self.provisioner.plan().violations), 1)
		with self.assertRaises(ProvisioningError):
			self.provisioner.apply()
		self.assertFalse(self.handler.calls)

	def test_failed_owned_schema_batch_stays_uncertain_after_rollback(self):
		self.provisioner.apply()
		self.db.after_commit.run()
		self.file.write_text(self.file.read_text().replace("desired", "changed"))
		self.handler.changes_schema = True
		self.handler.update = lambda *args: (_ for _ in ()).throw(RuntimeError("schema failed"))
		with self.assertRaises(RuntimeError):
			self.provisioner.apply()
		self.assertTrue(self.provisioner.plan().violations)
		self.db.after_rollback.run()
		self.assertTrue(all(claim.status == "uncertain" for claim in self.store.claims.values()))
		self.assertTrue(self.provisioner.plan().violations)

	def test_recovery_is_explicit_and_never_releases_owned_or_foreign_claims(self):
		keys = self.handler.ownership_identity({"name": "setting"}).keys
		self.store.reserve([Claim(key, "consumer", "reserved") for key in keys], run_id="abandoned")
		preview = self.provisioner.recover("consumer:setting")
		self.assertFalse(preview.applied)
		self.assertTrue(self.store.claims)
		result = self.provisioner.recover("consumer:setting", dry_run=False)
		self.assertTrue(result.applied)
		self.assertFalse(self.store.claims)
		self.assertEqual(result.operation, "recover")
		for consumer, status in (("consumer", "owned"), ("foreign", "uncertain")):
			self.store.claims = {key: Claim(key, consumer, status) for key in keys}
			with self.assertRaises(ProvisioningError):
				self.provisioner.recover("consumer:setting", dry_run=False)
			self.assertTrue(self.store.claims)
		self.store.claims = {}
		self.handler.store["setting"] = {"name": "setting", "label": "desired"}
		with self.assertRaises(ProvisioningError):
			self.provisioner.recover("consumer:setting", dry_run=False)

	def test_settlement_failure_does_not_make_pending_claims_look_owned(self):
		self.provisioner.apply()
		error = RuntimeError("state unavailable")
		self.store.finish = Mock(side_effect=error)
		# The commit is durable: the failure is reported, never raised from the commit itself.
		self.db.after_commit.run()
		self.assertIs(self.provisioner.settlement_error, error)
		self.assertTrue(self.provisioner.plan().violations)

	def test_lock_must_remain_held_through_settlement(self):
		self.provisioner.apply()
		self.lock.side_effect = ProvisioningError("lock released too early")
		self.db.after_commit.run()
		self.assertRegex(str(self.provisioner.settlement_error), "too early")
		self.lock.side_effect = None
		self.assertTrue(self.provisioner.plan().violations)

	def test_rollback_callback_failure_preserves_the_active_native_exception(self):
		primary = RuntimeError("native resource failure")
		self.handler.create = lambda spec: (_ for _ in ()).throw(primary)
		try:
			try:
				self.provisioner.apply()
			except RuntimeError:
				self.store.finish = Mock(side_effect=ValueError("state settlement unavailable"))
				self.db.after_rollback.run()
				raise
		except RuntimeError as caught:
			self.assertIs(caught, primary)
		self.assertTrue(any("State settlement failed" in note for note in primary.__notes__))

	def test_settlement_error_is_not_hidden_after_original_error_was_handled(self):
		self.handler.create = lambda spec: (_ for _ in ()).throw(RuntimeError("handled"))
		with self.assertRaises(RuntimeError):
			self.provisioner.apply()
		self.store.finish = Mock(side_effect=ValueError("state settlement unavailable"))
		with self.assertRaises(ValueError):
			self.db.after_rollback.run()


class AdoptableMemory(OwnedMemory):
	def check_adoption(self, spec):
		pass


class TestPendingAdoption(OwnershipTestCase):
	def setUp(self):
		super().setUp()
		self.handler = AdoptableMemory()
		self.provisioner.handlers["memory"] = self.handler
		self.handler.store["setting"] = {"name": "setting", "label": "desired"}

	def test_pending_adoption_lists_only_first_adoptions_and_adopts_them(self):
		self.assertEqual(self.provisioner.adoption_candidates(), ("consumer:setting",))
		self.assertEqual(self.store.writes, 0)
		self.provisioner.adopt(*self.provisioner.adoption_candidates(), dry_run=False)
		self.assertEqual(self.provisioner.adoption_candidates(), ())
		self.assertFalse(self.provisioner.plan().violations)
		for consumer, status in (("foreign", "owned"), ("consumer", "uncertain")):
			keys = self.handler.ownership_identity({"name": "setting"}).keys
			self.store.claims = {key: Claim(key, consumer, status, "old") for key in keys}
			self.assertTrue(self.provisioner.plan().violations)
			self.assertEqual(self.provisioner.adoption_candidates(), ())

	def test_declaration_without_id_explains_how_to_adopt(self):
		self.file.write_text(
			dumps({"policy": "managed", "resources": [{"type": "memory", "spec": {"name": "setting"}}]})
		)
		reason = self.provisioner.plan().violations[0].differences["ownership"][0]
		self.assertIn("declare an id", reason)
		with self.assertRaisesRegex(ProvisioningError, "declare an id before adopting: consumer:"):
			self.provisioner.adoption_candidates()


class TestStateRoundTrips(OwnershipTestCase):
	def test_batches_already_reserved_by_the_run_skip_state_round_trips(self):
		self.provisioner.apply()
		self.db.after_commit.run()
		self.file.write_text(self.file.read_text().replace("desired", "changed"))
		reads = []
		read = self.store.read
		self.store.read = lambda keys: reads.append(tuple(keys)) or read(keys)
		writes = self.store.writes
		self.provisioner.apply()
		# Plan read, one upfront reservation and settlement; batch checks reuse the run's reservations.
		self.assertEqual(self.store.writes - writes, 1)
		self.assertEqual(len(reads), 2)
		self.db.after_commit.run()
		self.assertEqual(self.store.writes - writes, 2)
		self.assertTrue(all(c.status == "owned" for c in self.store.claims.values()))

from dataclasses import replace
from unittest import TestCase

from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.state import Claim, OwnershipIdentity, StateStore, check_reservation, digest


class DictStore(StateStore):
	def __init__(self):
		self.claims = {}
		self.writes = 0

	def read(self, keys):
		return {key: self.claims[key] for key in keys if key in self.claims}

	def reserve(self, claims, *, run_id, adoption=False):
		claims = tuple(claims)
		for claim in claims:
			check_reservation(self.claims.get(claim.key), claim, run_id, adoption)
		self.claims.update({claim.key: replace(claim, status="reserved", run_id=run_id) for claim in claims})
		self.writes += 1

	def finish(self, run_id, claims):
		for key, claim in claims.items():
			current = self.claims.get(key)
			if current is not None and current.run_id == run_id:
				if claim is None:
					self.claims.pop(key)
				else:
					self.claims[key] = claim
		self.writes += 1


class TestStateContract(TestCase):
	def test_atomic_conflicts_and_foreign_ownership(self):
		store = DictStore()
		store.claims["foreign"] = Claim("foreign", "other", "owned")
		with self.assertRaises(ProvisioningError):
			store.reserve(
				[Claim("new", "consumer", "reserved"), Claim("foreign", "consumer", "reserved")], run_id="run"
			)
		self.assertNotIn("new", store.claims)
		with self.assertRaises(ProvisioningError):
			store.reserve([Claim("foreign", "consumer", "reserved")], run_id="run", adoption=True)

	def test_unresolved_state_needs_adoption_and_finish_is_scoped(self):
		store = DictStore()
		claim = Claim("key", "consumer", "reserved", "old", "creation")
		store.claims["key"] = claim
		with self.assertRaises(ProvisioningError):
			store.reserve([claim], run_id="new")
		store.finish("different", {"key": None})
		self.assertEqual(store.claims["key"], claim)
		store.reserve([claim], run_id="new", adoption=True)
		store.finish("new", {"key": replace(claim, status="owned", run_id="")})
		self.assertEqual(store.claims["key"].status, "owned")

	def test_replaced_records_and_identity_digest(self):
		current = Claim("key", "consumer", "owned", token="original")
		changed = replace(current, token="replacement")
		with self.assertRaises(ProvisioningError):
			check_reservation(current, changed, "run", False)
		check_reservation(current, changed, "run", True)
		self.assertEqual(digest({"b": 2, "a": 1}), digest({"a": 1, "b": 2}))
		self.assertNotIn("secret", digest("secret"))
		self.assertEqual(OwnershipIdentity("logical", "physical", "token").keys, ("logical", "physical"))

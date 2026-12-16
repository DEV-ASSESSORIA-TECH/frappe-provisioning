"""Explicit persistent state; implementations must isolate their transactions."""

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass

from frappe_provisioning.engine.export import canonical
from frappe_provisioning.engine.json_values import dumps
from frappe_provisioning.engine.resource import ProvisioningError


@dataclass(frozen=True)
class Claim:
	key: str
	consumer: str
	status: str
	run_id: str = ""
	token: str = ""


@dataclass(frozen=True)
class OwnershipIdentity:
	logical: str
	physical: str | None = None
	token: str = ""
	candidate: str | None = None

	@property
	def keys(self):
		return tuple(dict.fromkeys(key for key in (self.logical, self.physical, self.candidate) if key))


def digest(*parts):
	return hashlib.sha256(dumps(canonical(list(parts))).encode()).hexdigest()


class StateStore(ABC):
	"""A site-scoped store shared by all consumers; never commit the caller's transaction."""

	@abstractmethod
	def read(self, keys):
		"""Return key -> Claim in one read; do not mutate state."""

	@abstractmethod
	def reserve(self, claims, *, run_id, adoption=False):
		"""Atomically compare and reserve all keys, rejecting foreign or unresolved claims."""

	@abstractmethod
	def finish(self, run_id, claims):
		"""Atomically settle this run's reservations; None removes only its reservation."""


def check_reservation(current, desired, run_id, adoption):
	if current is None:
		return
	if current.consumer != desired.consumer:
		raise ProvisioningError("resource belongs to another consumer")
	if current.status == "owned":
		if not adoption and current.token and desired.token and current.token != desired.token:
			raise ProvisioningError("owned record was replaced; explicit adoption is required")
		return
	if current.run_id == run_id:
		return
	if not adoption:
		raise ProvisioningError("resource has unresolved ownership; explicit adoption is required")

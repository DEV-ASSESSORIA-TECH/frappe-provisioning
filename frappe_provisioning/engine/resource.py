from dataclasses import dataclass, field
from typing import Any


class ProvisioningError(Exception):
	"""Raised when manifests, handlers or a plan are invalid."""


@dataclass(frozen=True)
class Source:
	"""Where a resource is declared."""

	app: str
	path: str
	index: int

	def __str__(self) -> str:
		return f"{self.app}:{self.path}#{self.index}"


@dataclass
class Resource:
	"""One unit of configuration declared in a manifest."""

	type: str
	policy: str
	spec: dict[str, Any]
	source: Source
	key: str = field(default="")
	id: str | None = None
	depends_on: tuple[str, ...] = ()

	def __str__(self) -> str:
		label = f"{self.type} {self.key}"
		return f"{label} [{self.source.app}:{self.id}]" if self.id is not None else label

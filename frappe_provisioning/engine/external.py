"""External manifest sources: a directory described by its own provisioning.json."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from frappe_provisioning.engine.json_values import loads
from frappe_provisioning.engine.manifest import ManifestSource, source_files
from frappe_provisioning.engine.resource import ProvisioningError

DESCRIPTOR = "provisioning.json"
SOURCE_NAME = re.compile(r"[a-z][a-z0-9_]*")
DESCRIPTOR_ATTRIBUTES = {
	"$schema",
	"format_version",
	"name",
	"groups",
	"document_doctypes",
	"require_clean_git",
}
GROUP_ATTRIBUTES = {"path", "requires_apps", "when_missing"}
WHEN_MISSING = ("error", "skip")
# Names a source can never take, even when the app is absent from the bench.
RESERVED_NAMES = frozenset({"frappe", "frappe_provisioning"})


@dataclass(frozen=True)
class SourceGroup:
	"""A directory or file below the source root, active unless a required app is missing."""

	path: str
	requires_apps: tuple[str, ...] = ()
	when_missing: str = "error"
	missing_apps: tuple[str, ...] = ()

	@property
	def skipped(self) -> bool:
		return bool(self.missing_apps)


@dataclass(frozen=True)
class ExternalSource:
	"""A consumer namespace read from a directory outside any installed app."""

	name: str
	root: Path
	groups: tuple[SourceGroup, ...]
	document_doctypes: tuple[str, ...] = ()
	require_clean_git: bool = False

	@property
	def active_groups(self) -> tuple[SourceGroup, ...]:
		return tuple(group for group in self.groups if not group.skipped)

	def manifest_source(self) -> ManifestSource:
		return ManifestSource(
			self.name, self.root, tuple(group.path for group in self.active_groups), recursive=True
		)

	def revision_files(self) -> tuple[str, ...]:
		"""Include consumed paths and linked targets in the Git tracking check."""
		files = [self.root / DESCRIPTOR, *source_files(self.manifest_source())]
		return tuple(
			dict.fromkeys(
				path.relative_to(self.root).as_posix() for file in files for path in (file, file.resolve())
			)
		)

	def describe(self, revision=None, *, files=False):
		"""Return a value-free description: groups, skipped requirements and, if given, the revision."""
		groups = []
		for group in self.groups:
			item = {"path": group.path, "status": "skipped" if group.skipped else "active"}
			if group.requires_apps:
				item["requires_apps"] = list(group.requires_apps)
			if group.skipped:
				item["missing_apps"] = list(group.missing_apps)
			elif files:
				item["files"] = len(source_files(ManifestSource(self.name, self.root, (group.path,), True)))
			groups.append(item)
		result = {
			"name": self.name,
			"kind": "path",
			"root": str(self.root),
			"require_clean_git": self.require_clean_git,
			"groups": groups,
		}
		if revision is not None:
			result["revision"] = revision
		return result


def load_external_source(
	path, *, installed_apps: Iterable[str], reserved_names: Iterable[str] = ()
) -> ExternalSource:
	"""Read and validate the descriptor of an external source directory.

	Every descriptor error is reported at once; reserved names cannot become source consumers.
	"""
	root, content = read_source_descriptor(path)
	return source_from_descriptor(root, content, installed_apps=installed_apps, reserved_names=reserved_names)


def read_source_descriptor(path):
	"""Read a bounded descriptor without inspecting its groups."""
	if not isinstance(path, (str, Path)) or not str(path).strip():
		raise ProvisioningError("external source path must be a non-empty string")
	given = Path(path)
	if not given.is_absolute():
		raise ProvisioningError(f"external source path '{path}' must be absolute")
	root = given.resolve()
	if not root.is_dir():
		raise ProvisioningError(f"external source path '{path}' is not a directory")
	descriptor = root / DESCRIPTOR
	if not descriptor.resolve().is_relative_to(root) or not descriptor.resolve().is_file():
		raise ProvisioningError(f"external source '{root}' has no {DESCRIPTOR} inside it")
	try:
		content = loads(descriptor.resolve().read_text(encoding="utf-8"))
	except (ValueError, OSError) as error:
		raise ProvisioningError(f"{root}/{DESCRIPTOR}: invalid JSON: {error}") from error

	return root, content


def source_from_descriptor(root, content, *, installed_apps, reserved_names=()):
	"""Validate a previously read descriptor for a selected source."""

	installed = set(installed_apps)
	reserved = set(reserved_names) | RESERVED_NAMES | installed
	errors = []
	source = None
	if not isinstance(content, dict):
		errors.append("the descriptor must be a JSON object")
	else:
		source = parse_descriptor(content, root, installed, reserved, errors)
	if errors:
		raise ProvisioningError(
			f"invalid external source {root}/{DESCRIPTOR}:\n" + "\n".join(f"- {error}" for error in errors)
		)
	return source


def descriptor_name(content, reserved, errors):
	"""Validate the global consumer namespace independently of group selection."""
	if not isinstance(content, dict):
		errors.append("the descriptor must be a JSON object")
		return None
	name = content.get("name")
	if not isinstance(name, str) or not SOURCE_NAME.fullmatch(name):
		errors.append("name must start with a lowercase letter and contain only a-z, 0-9 and _")
	elif name in reserved:
		errors.append(f"name '{name}' is an app name; choose a name no app uses")
	return name


def parse_descriptor(content, root, installed, reserved, errors):
	errors.extend(f"unknown attribute '{name}'" for name in content if name not in DESCRIPTOR_ATTRIBUTES)
	if "$schema" in content and (not isinstance(content["$schema"], str) or not content["$schema"].strip()):
		errors.append("$schema must be a non-empty string")
	if "format_version" not in content:
		errors.append("missing format_version")
	elif type(content["format_version"]) is not int or content["format_version"] != 1:
		errors.append("format_version must be 1")

	name = descriptor_name(content, reserved, errors)

	doctypes = content.get("document_doctypes", [])
	if not isinstance(doctypes, list) or any(
		not isinstance(item, str) or not item.strip() for item in doctypes
	):
		errors.append("document_doctypes must be a list of DocType names")
		doctypes = []
	elif len(set(doctypes)) != len(doctypes):
		errors.append("document_doctypes must not repeat a DocType")

	clean = content.get("require_clean_git", False)
	if not isinstance(clean, bool):
		errors.append("require_clean_git must be a boolean")

	entries = content.get("groups")
	groups = []
	if not isinstance(entries, list) or not entries:
		errors.append("groups must be a non-empty list")
	else:
		for index, entry in enumerate(entries):
			group = parse_group(entry, root, installed, f"groups[{index}]", errors)
			if group is not None:
				groups.append(group)
		group_errors(groups, root, name, errors)

	if errors:
		return None
	return ExternalSource(name, root, tuple(groups), tuple(doctypes), clean)


def parse_group(entry, root, installed, where, errors):
	if not isinstance(entry, dict):
		errors.append(f"{where}: a group must be a JSON object")
		return None
	count = len(errors)
	errors.extend(f"{where}: unknown attribute '{name}'" for name in entry if name not in GROUP_ATTRIBUTES)

	path = entry.get("path")
	if not isinstance(path, str) or not path.strip():
		errors.append(f"{where}: path must be a non-empty string")
	else:
		posix = PurePosixPath(path)
		target = (root / path).resolve()
		if posix.is_absolute() or "\\" in path:
			errors.append(f"{where}: path '{path}' must be relative, with / separators")
		elif not target.is_relative_to(root):
			errors.append(f"{where}: path '{path}' is outside the source")
		elif target == root:
			errors.append(f"{where}: path '{path}' must name a directory or file below the source root")
		elif target == (root / DESCRIPTOR).resolve():
			errors.append(f"{where}: path '{path}' is the source descriptor")
		elif any(part.startswith(".") for part in target.relative_to(root).parts):
			errors.append(f"{where}: path '{path}' is hidden")
		elif not target.exists():
			errors.append(f"{where}: path '{path}' does not exist")

	required = entry.get("requires_apps", [])
	if not isinstance(required, list) or any(not isinstance(app, str) or not app.strip() for app in required):
		errors.append(f"{where}: requires_apps must be a list of app names")
		required = []
	elif len(set(required)) != len(required):
		errors.append(f"{where}: requires_apps must not repeat an app")

	when_missing = entry.get("when_missing", "error")
	if when_missing not in WHEN_MISSING:
		errors.append(f"{where}: when_missing must be 'error' or 'skip'")
	elif "when_missing" in entry and not required:
		errors.append(f"{where}: when_missing requires requires_apps")

	if len(errors) != count:
		return None
	missing = tuple(app for app in required if app not in installed)
	if missing and when_missing == "error":
		errors.append(f"{where}: path '{path}' requires apps that are not installed: {', '.join(missing)}")
		return None
	return SourceGroup(path, tuple(required), when_missing, missing)


def group_errors(groups, root, name, errors):
	"""Reject overlapping groups, then, if the descriptor is otherwise valid, empty active groups."""
	targets = [((root / group.path).resolve(), group.path) for group in groups]
	for position, (target, path) in enumerate(targets):
		for other, other_path in targets[:position]:
			if target == other or target.is_relative_to(other) or other.is_relative_to(target):
				errors.append(f"groups '{other_path}' and '{path}' overlap; each file belongs to one group")
	if errors:
		return
	for group in groups:
		if group.skipped:
			continue
		try:
			found = source_files(ManifestSource(name, root, (group.path,), recursive=True))
		except ProvisioningError as error:
			errors.append(f"group '{group.path}': {error}")
			continue
		if not found:
			errors.append(f"group '{group.path}' contains no manifests")

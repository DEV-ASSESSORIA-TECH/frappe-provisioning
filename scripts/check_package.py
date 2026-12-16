"""Verify wheel/sdist metadata and packaged Frappe resources."""

import argparse
import ast
import email
import tarfile
import tomllib
import zipfile
from pathlib import Path


def source_version(source):
	module = ast.parse(source)
	for node in module.body:
		if isinstance(node, ast.Assign) and any(
			isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets
		):
			return ast.literal_eval(node.value)
	raise ValueError("missing __version__")


def check(directory, tag=None):
	root = Path(__file__).resolve().parents[1]
	version = source_version((root / "frappe_provisioning/__init__.py").read_text())
	project = tomllib.loads((root / "pyproject.toml").read_text())["project"]
	if tag and tag != f"v{version}":
		raise ValueError(f"tag {tag!r} does not match v{version}")
	required = {
		"frappe_provisioning/__init__.py",
		"frappe_provisioning/hooks.py",
		"frappe_provisioning/api.py",
		"frappe_provisioning/state/__init__.py",
		"frappe_provisioning/state/frappe_store.py",
		"frappe_provisioning/state/ownership.py",
		"frappe_provisioning/state/adoption.py",
		"frappe_provisioning/state/history.py",
		"frappe_provisioning/state/journal.py",
		"frappe_provisioning/schemas/history-v1.schema.json",
		"frappe_provisioning/provisioning/doctype/provisioning_run/provisioning_run.json",
		"frappe_provisioning/provisioning/doctype/provisioning_run_event/provisioning_run_event.json",
		"frappe_provisioning/schemas/adoption-v1.schema.json",
		"frappe_provisioning/schemas/recovery-v1.schema.json",
		"frappe_provisioning/provisioning/doctype/provisioning_ownership/provisioning_ownership.json",
		"frappe_provisioning/engine/locking.py",
		"frappe_provisioning/engine/json_report.py",
		"frappe_provisioning/schemas/__init__.py",
		"frappe_provisioning/schemas/manifest-v1.schema.json",
		"frappe_provisioning/schemas/selection-v1.schema.json",
		"frappe_provisioning/schemas/report-v1.schema.json",
		"frappe_provisioning/schemas/source-v1.schema.json",
		"frappe_provisioning/schemas/sources-v1.schema.json",
		"frappe_provisioning/engine/external.py",
		"frappe_provisioning/engine/provenance.py",
		"frappe_provisioning/defaults.py",
		"frappe_provisioning/engine/discovery.py",
		"frappe_provisioning/engine/export.py",
		"frappe_provisioning/handlers/exporting.py",
		"frappe_provisioning/handlers/document.py",
		"frappe_provisioning/handlers/singleton.py",
		"frappe_provisioning/handlers/document_fields.py",
		"frappe_provisioning/handlers/child_tables.py",
		"frappe_provisioning/modules.txt",
		"frappe_provisioning/patches.txt",
		"frappe_provisioning/provisioning/.frappe",
	}
	for suffix in ("*.whl", "*.tar.gz"):
		matches = list(Path(directory).glob(suffix))
		if len(matches) != 1:
			raise ValueError(f"expected one {suffix}, found {len(matches)}")
		archive = matches[0]
		if suffix == "*.whl":
			with zipfile.ZipFile(archive) as package:
				files = {name: package.read(name) for name in package.namelist() if not name.endswith("/")}
			metadata_name = next(name for name in files if name.endswith(".dist-info/METADATA"))
		else:
			with tarfile.open(archive) as package:
				files = {
					member.name.split("/", 1)[1]: package.extractfile(member).read()
					for member in package.getmembers()
					if member.isfile()
				}
			metadata_name = "PKG-INFO"
		missing = required - files.keys()
		if missing:
			raise ValueError(f"{archive}: missing {sorted(missing)}")
		if any(name.startswith((".git/", ".venv/", "site/")) for name in files):
			raise ValueError(f"{archive}: contains generated files")
		metadata = email.message_from_bytes(files[metadata_name])
		assert metadata["Name"].replace("-", "_") == project["name"]
		assert metadata["Version"] == version
		assert metadata["Requires-Python"] == project["requires-python"]
		assert source_version(files["frappe_provisioning/__init__.py"].decode()) == version
		print(f"Verified {archive.name}: {version}")


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("directory", nargs="?", default="dist")
	parser.add_argument("--tag")
	args = parser.parse_args()
	check(args.directory, args.tag)

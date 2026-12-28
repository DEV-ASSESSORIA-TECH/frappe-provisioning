"""Classify Git content and select independent validation domains."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

GROUPS = ("linters", "unit", "server", "package", "automation", "docs")
VERSION = 2
PROOF_JOB = "Checkout proof"
RELEASE_BRANCH = "release-please--branches--main"
RELEASE_MANIFEST = ".release-please-manifest.json"
VERSION_MODULE = "frappe_provisioning/__init__.py"
RELEASE_FILES = frozenset({"CHANGELOG.md", RELEASE_MANIFEST, VERSION_MODULE})
# Changes that run the upgrade in any pull request. The release one always does.
UPGRADE_FILES = frozenset({".github/workflows/ci.yml", "scripts/check_upgrade.py", "scripts/ci_plan.py"})
VERSION_LINE = re.compile(r'__version__ = "[^"\\]+"')
JOBS = {
	"linters": ["Linters"],
	"unit": ["Unit / Python 3.11", "Unit / Python 3.14"],
	"server": ["Server / Frappe 15", "Server / Frappe 16"],
	"package": ["Package"],
	"automation": ["Automation"],
	"docs": ["Documentation"],
}


def git(*args):
	return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)


def domains(path):
	if path.startswith("tests/schemas/"):
		return {"linters", "package"}
	if path.startswith(("docs/", "tests/docs/")):
		return {"docs", "linters"} if path.endswith(".py") else {"docs"}
	if "/" not in path and path.endswith(".md"):
		return {"docs"}
	if path == VERSION_MODULE:
		# It only assigns the version, which tests/test_ci_plan.py checks: a release does not repeat other tests.
		return {"linters", "package", "automation"}
	if path.startswith("frappe_provisioning/"):
		return {"linters", "unit", "server", "package", "automation"}
	if path in {"zensical.toml", "zensical.pt-br.toml", "requirements/docs.txt"}:
		return {"docs"}
	if path in {"scripts/check_site.py", "scripts/check_ci.py", "scripts/check_docs.py"}:
		return {"linters", "automation", "docs"}
	if path == "scripts/check_test_results.py":
		return {"linters", "automation", "server"}
	if path == "scripts/check_package.py":
		return {"linters", "automation", "package"}
	if path.startswith(("scripts/ci_", ".github/workflows/")):
		return set(GROUPS)
	if path.startswith("tests/fixtures/") or path == "scripts/check_embedded.py":
		return {"linters", "automation", "server", "package"}
	if path.startswith(("scripts/", "tests/")):
		return {"linters", "automation"}
	if path in {"release-please-config.json", ".release-please-manifest.json"}:
		return {"linters", "automation", "package"}
	if path in {".gitignore", ".editorconfig", ".github/dependabot.yml"}:
		return {"linters", "automation"}
	return set(GROUPS)


def inventory(ref="HEAD"):
	records = []
	for entry in git("ls-tree", "-rz", "--full-tree", ref).split(b"\0"):
		if entry:
			header, path = entry.split(b"\t", 1)
			mode, kind, blob = header.decode().split()
			records.append((path.decode(), mode, kind, blob))
	return sorted(records)


def fingerprints(records):
	fingerprints = {}
	for group in GROUPS:
		inputs = [row for row in records if group in domains(row[0])]
		payload = json.dumps([VERSION, group, JOBS[group], inputs], ensure_ascii=True, separators=(",", ":"))
		fingerprints[group] = hashlib.sha256(payload.encode()).hexdigest()
	return fingerprints


def identity(ref="HEAD"):
	return {
		"sha": git("rev-parse", ref).decode().strip(),
		"tree": git("rev-parse", f"{ref}^{{tree}}").decode().strip(),
		"fingerprints": fingerprints(inventory(ref)),
	}


def comparison_base(base, sha="HEAD", pull_request=False):
	if not base or set(base) == {"0"}:
		return None
	return git("merge-base", base, sha).decode().strip() if pull_request else base


def changes(base, sha="HEAD", pull_request=False):
	base = comparison_base(base, sha, pull_request)
	if base is None:
		return [row[0] for row in inventory(sha)]
	return [
		name.decode()
		for name in git("diff", "--name-only", "--no-renames", "-z", base, sha).split(b"\0")
		if name
	]


def show(ref, path):
	try:
		return git("show", f"{ref}:{path}").decode()
	except (subprocess.CalledProcessError, UnicodeDecodeError):
		return None


def version_only(base, sha):
	"""Accept a version module whose only difference is the __version__ assignment."""
	old, new = show(base, VERSION_MODULE), show(sha, VERSION_MODULE)
	if old is None or new is None:
		return False
	old, new = old.splitlines(), new.splitlines()
	return len(old) == len(new) and all(
		before == after or (VERSION_LINE.fullmatch(before) and VERSION_LINE.fullmatch(after))
		for before, after in zip(old, new, strict=True)
	)


def manifest_version_only(base, sha):
	try:
		old, new = (json.loads(show(ref, RELEASE_MANIFEST)) for ref in (base, sha))
	except (TypeError, ValueError):
		return False
	return (
		isinstance(old, dict)
		and isinstance(new, dict)
		and set(old) == set(new) == {"."}
		and isinstance(new["."], str)
		and bool(new["."])
	)


def release_metadata_only(base, changed, sha="HEAD"):
	"""Recognize release PR content: changelog, release manifest and version assignment only."""
	if base is None or not changed or not set(changed) <= RELEASE_FILES:
		return False
	if VERSION_MODULE in changed and not version_only(base, sha):
		return False
	return RELEASE_MANIFEST not in changed or manifest_version_only(base, sha)


def needs_upgrade(event, changed, *, release, force=False):
	"""The upgrade from the last published version runs before a merge, so a push never repeats it."""
	if event == "pull_request":
		return release or force or not UPGRADE_FILES.isdisjoint(changed)
	return event != "push"


def make_plan(base=None, *, force=False, event="push", head_ref=None, head_repository=None, repository=None):
	current = identity()
	base_unavailable = False
	pull_request = event == "pull_request"
	release_branch = (
		pull_request and head_ref == RELEASE_BRANCH and bool(repository) and head_repository == repository
	)
	try:
		changed = changes(base, pull_request=pull_request)
		release = (
			release_branch
			and not force
			and release_metadata_only(comparison_base(base, pull_request=True), changed)
		)
	except subprocess.CalledProcessError:
		changed = [row[0] for row in inventory()]
		base_unavailable = True
		release = False
	force = force or base_unavailable
	affected = set().union(*(domains(path) for path in changed)) if changed else set()
	upgrade = needs_upgrade(event, changed, release=release_branch, force=force)
	if release:
		# Release PRs are validated again on the final main commit before Release can publish.
		return {
			"version": VERSION,
			**current,
			"event": event,
			"base_unavailable": False,
			"release_only": True,
			"upgrade": upgrade,
			"changed": changed,
			"groups": {
				group: {"run": False, "reason": "release metadata; validated on main after merge"}
				for group in GROUPS
			},
		}
	return {
		"version": VERSION,
		**current,
		"event": event,
		"base_unavailable": base_unavailable,
		"upgrade": upgrade,
		"changed": changed,
		"groups": {
			group: {
				"run": force or group in affected,
				"reason": "forced" if force else ("changed" if group in affected else "unaffected"),
			}
			for group in GROUPS
		},
	}


def emit(plan):
	Path(".cache").mkdir(exist_ok=True)
	Path(".cache/ci-plan.json").write_text(json.dumps(plan, indent=2) + "\n")
	if output := os.environ.get("GITHUB_OUTPUT"):
		with open(output, "a") as stream:
			for group, decision in plan["groups"].items():
				stream.write(f"{group}={str(decision['run']).lower()}\n")
			stream.write(f"upgrade={str(plan['upgrade']).lower()}\n")
			stream.write(f"docs_fingerprint={plan['fingerprints']['docs']}\n")
			for group in ("server", "automation"):
				origin = plan["groups"][group].get("origin", {})
				stream.write(f"{group}_run={origin.get('run_id', '')}\n")
	if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
		with open(summary, "a") as stream:
			stream.write(f"## Validation plan\n\nTree: `{plan['tree']}`\n\n")
			if lookup := plan.get("lookup"):
				stream.write(f"Evidence lookup: {lookup}\n\n")
			stream.write(f"- upgrade: {'runs' if plan['upgrade'] else 'not needed'}\n")
			for group, decision in plan["groups"].items():
				stream.write(f"- {group}: {decision['reason']} (`{plan['fingerprints'][group]}`)\n")
				if origin := decision.get("origin"):
					stream.write(
						f"  Source: https://github.com/{os.environ.get('GITHUB_REPOSITORY')}/actions/runs/{origin['run_id']}\n"
					)


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--base", default=os.environ.get("BASE_SHA"))
	parser.add_argument("--force", action="store_true")
	args = parser.parse_args()
	plan = make_plan(
		args.base,
		force=args.force or os.environ.get("FORCE_FULL") == "true",
		event=os.environ.get("GITHUB_EVENT_NAME", "push"),
		head_ref=os.environ.get("GITHUB_HEAD_REF"),
		head_repository=os.environ.get("HEAD_REPOSITORY"),
		repository=os.environ.get("GITHUB_REPOSITORY"),
	)
	if os.environ.get("GITHUB_REPOSITORY") and not plan.get("release_only"):
		from scripts.ci_evidence import GitHub, reuse

		reuse(
			plan,
			GitHub(os.environ["GITHUB_REPOSITORY"], os.environ.get("GH_TOKEN", "")),
			force=args.force
			or os.environ.get("FORCE_FULL") == "true"
			or plan["event"] == "schedule"
			or plan["base_unavailable"],
		)
	emit(plan)

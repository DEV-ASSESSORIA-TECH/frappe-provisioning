"""Classify Git content and select independent validation domains."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

GROUPS = ("linters", "unit", "server", "package", "automation", "docs")
VERSION = 2
PROOF_JOB = "Checkout proof"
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


def changes(base, sha="HEAD", pull_request=False):
	if not base or set(base) == {"0"}:
		return [row[0] for row in inventory(sha)]
	if pull_request:
		base = git("merge-base", base, sha).decode().strip()
	return [
		name.decode()
		for name in git("diff", "--name-only", "--no-renames", "-z", base, sha).split(b"\0")
		if name
	]


def make_plan(base=None, *, force=False, event="push"):
	current = identity()
	base_unavailable = False
	try:
		changed = changes(base, pull_request=event == "pull_request")
	except subprocess.CalledProcessError:
		changed = [row[0] for row in inventory()]
		base_unavailable = True
	force = force or base_unavailable
	affected = set().union(*(domains(path) for path in changed)) if changed else set()
	return {
		"version": VERSION,
		**current,
		"event": event,
		"base_unavailable": base_unavailable,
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
			stream.write(f"docs_fingerprint={plan['fingerprints']['docs']}\n")
	if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
		with open(summary, "a") as stream:
			stream.write(f"## Validation plan\n\nTree: `{plan['tree']}`\n\n")
			if lookup := plan.get("lookup"):
				stream.write(f"Evidence lookup: {lookup}\n\n")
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
	)
	if os.environ.get("GITHUB_REPOSITORY"):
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

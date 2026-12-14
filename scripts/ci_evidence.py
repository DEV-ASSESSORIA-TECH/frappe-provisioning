"""Verify original Actions jobs and Git objects before reusing validation."""

import argparse
import io
import json
import os
import re
import urllib.error
import urllib.request
import zipfile
import zlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from scripts.ci_plan import GROUPS, JOBS, VERSION, fingerprints, identity

MAX_AGE = timedelta(days=7)
MAX_BYTES = 2_000_000


class SafeRedirect(urllib.request.HTTPRedirectHandler):
	"""Keep API credentials on their original HTTPS origin."""

	def redirect_request(self, request, response, code, message, headers, new_url):
		old, new = urlsplit(request.full_url), urlsplit(new_url)
		if old.scheme == "https" and new.scheme != "https":
			raise urllib.error.HTTPError(new_url, code, "HTTPS downgrade rejected", headers, response)
		redirected = super().redirect_request(request, response, code, message, headers, new_url)
		old_origin = (old.scheme, old.hostname, old.port or (443 if old.scheme == "https" else 80))
		new_origin = (new.scheme, new.hostname, new.port or (443 if new.scheme == "https" else 80))
		if redirected and old_origin != new_origin:
			for name in ("Authorization", "Proxy-authorization", "Cookie"):
				redirected.remove_header(name)
		return redirected


class GitHub:
	def __init__(self, repository, token):
		self.repository = repository
		self.token = token
		self.cache = {}
		self.opener = urllib.request.build_opener(SafeRedirect())

	def get(self, path, *, raw=False, max_bytes=MAX_BYTES):
		key = (path, raw)
		if key in self.cache:
			return self.cache[key]
		url = f"https://api.github.com/repos/{self.repository}{path}"
		request = urllib.request.Request(
			url,
			headers={
				"Authorization": f"Bearer {self.token}",
				"Accept": "application/vnd.github+json",
				"X-GitHub-Api-Version": "2022-11-28",
			},
		)
		with self.opener.open(request, timeout=30) as response:
			body = response.read(max_bytes + 1)
		if len(body) > max_bytes:
			raise ValueError("GitHub response exceeds evidence limit")
		value = body if raw else json.loads(body)
		self.cache[key] = value
		return value

	def pages(self, path, key):
		separator = "&" if "?" in path else "?"
		for page in range(1, 11):
			items = self.get(f"{path}{separator}per_page=100&page={page}")[key]
			yield from items
			if len(items) < 100:
				return
		raise ValueError("GitHub pagination exceeds evidence limit")

	def content(self, sha):
		commit = self.get(f"/git/commits/{sha}")
		tree = self.get(f"/git/trees/{commit['tree']['sha']}?recursive=1")
		if tree.get("truncated"):
			raise ValueError("truncated Git tree")
		records = sorted(
			(item["path"], item["mode"], item["type"], item["sha"])
			for item in tree["tree"]
			if item["type"] != "tree"
		)
		return commit, fingerprints(records)

	def tested_content(self, run_id, attempt):
		data = self.get(f"/actions/runs/{run_id}/attempts/{attempt}/logs", raw=True, max_bytes=30_000_000)
		with zipfile.ZipFile(io.BytesIO(data)) as archive:
			members = [
				member
				for member in archive.infolist()
				if re.fullmatch(r"Validation plan/\d+_Record tested content\.txt", member.filename)
			]
			if len(members) != 1 or members[0].file_size > 16_384:
				raise ValueError("missing or ambiguous runner checkout proof")
			text = archive.read(members[0]).decode("utf-8")
		values = []
		for field in ("commit", "tree"):
			matches = re.findall(rf"(?m)^\S+ validated-{field}=([0-9a-f]{{40}})\s*$", text)
			if len(matches) != 1:
				raise ValueError("invalid runner checkout proof")
			values.append(matches[0])
		return tuple(values)

	def evidence(self, run):
		artifacts = self.pages(f"/actions/runs/{run['id']}/artifacts", "artifacts")
		artifact = next((a for a in artifacts if a["name"] == "ci-evidence" and not a["expired"]), None)
		if not artifact:
			raise ValueError("missing evidence artifact")
		if artifact["size_in_bytes"] > MAX_BYTES:
			raise ValueError("oversized evidence artifact")
		data = self.get(f"/actions/artifacts/{artifact['id']}/zip", raw=True)
		with zipfile.ZipFile(io.BytesIO(data)) as archive:
			member = archive.getinfo("validation.json")
			if member.file_size > MAX_BYTES:
				raise ValueError("oversized evidence record")
			record = json.loads(archive.read(member))
		if (
			not isinstance(record, dict)
			or not isinstance(record.get("origins"), dict)
			or not isinstance(record.get("fingerprints"), dict)
		):
			raise ValueError("malformed evidence record")
		if record["repository"] != self.repository or record["version"] != VERSION:
			raise ValueError("foreign evidence or unsupported format")
		if record["run_id"] != run["id"] or not 1 <= record["attempt"] <= run["run_attempt"]:
			raise ValueError("evidence belongs to another run attempt")
		return record


def effective_jobs(api, run_id, attempt, names):
	"""Resolve each named job to its latest executed attempt."""
	if not isinstance(attempt, int) or not 1 <= attempt <= 51:
		raise ValueError("invalid workflow attempt")
	pending = set(names)
	resolved = {}
	for number in range(attempt, 0, -1):
		jobs = list(api.pages(f"/actions/runs/{run_id}/attempts/{number}/jobs", "jobs"))
		for name in list(pending):
			matches = [job for job in jobs if job["name"] == name and job["conclusion"] != "skipped"]
			if len(matches) > 1:
				raise ValueError(f"ambiguous executed job: {name}")
			if matches:
				resolved[name] = {**matches[0], "attempt": number}
				pending.remove(name)
		if not pending:
			break
	return resolved


def job_references(jobs, names):
	return {name: {"id": jobs[name]["id"], "attempt": jobs[name]["attempt"]} for name in names}


def verify_origin(api, origin, group, expected, *, now=None):
	now = now or datetime.now(UTC)
	run_id, attempt, sha = origin["run_id"], origin["attempt"], origin["sha"]
	if not isinstance(run_id, int) or not isinstance(attempt, int):
		raise ValueError("invalid run identity")
	run = api.get(f"/actions/runs/{run_id}")
	if (
		run["status"] != "completed"
		or run["conclusion"] not in {"success", "failure"}
		or run["run_attempt"] < attempt
		or run["path"] != ".github/workflows/ci.yml"
		or run["repository"]["full_name"] != api.repository
		or run["event"] not in {"push", "pull_request", "workflow_dispatch"}
	):
		raise ValueError("untrusted or incomplete validation run")
	commit, actual = api.content(sha)
	if api.tested_content(run_id, origin["proof_attempt"]) != (sha, commit["tree"]["sha"]):
		raise ValueError("origin differs from runner-recorded checkout")
	if run["event"] == "pull_request":
		parents = [parent["sha"] for parent in commit["parents"]]
		if len(parents) != 2 or run["head_sha"] not in {sha, parents[1]}:
			raise ValueError("validation is not the tested PR merge")
	elif run["head_sha"] != sha:
		raise ValueError("validation commit differs from workflow commit")
	if actual[group] != expected:
		raise ValueError("validation inputs differ")
	jobs = effective_jobs(api, run_id, run["run_attempt"], JOBS[group])
	if set(jobs) != set(JOBS[group]) or job_references(jobs, JOBS[group]) != origin["jobs"]:
		raise ValueError("original jobs are missing or superseded by another execution")
	completed = []
	for name in JOBS[group]:
		job = jobs[name]
		if job["status"] != "completed" or job["conclusion"] != "success":
			raise ValueError(f"required original job did not pass: {name}")
		stamp = datetime.fromisoformat(job["completed_at"].replace("Z", "+00:00"))
		if not timedelta(0) <= now - stamp <= MAX_AGE:
			raise ValueError("expired or future validation")
		completed.append(stamp)
	return {**origin, "completed_at": max(completed).isoformat()}


def reuse(plan, api, *, force=False):
	for decision in plan["groups"].values():
		decision.update(run=True, reason="forced" if force else "no verified equivalent validation")
	if force:
		return
	try:
		since = (datetime.now(UTC) - MAX_AGE).strftime("%Y-%m-%dT%H:%M:%SZ")
		for run in api.pages(
			f"/actions/workflows/ci.yml/runs?status=completed&created=%3E%3D{since}", "workflow_runs"
		):
			if run["id"] == int(os.environ.get("GITHUB_RUN_ID", "0")):
				continue
			try:
				record = api.evidence(run)
				for group in GROUPS:
					if (
						not plan["groups"][group]["run"]
						or group not in record.get("origins", {})
						or record.get("fingerprints", {}).get(group) != plan["fingerprints"][group]
					):
						continue
					origin = verify_origin(api, record["origins"][group], group, plan["fingerprints"][group])
					plan["groups"][group].update(
						run=False, reason="verified equivalent validation", origin=origin
					)
			except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, RuntimeError, zlib.error):
				continue
			if all(not d["run"] for d in plan["groups"].values()):
				break
	except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, RuntimeError, zlib.error):
		# Lookup failure means fresh validation; already verified origins remain valid.
		pass


def collect(plan, results, api, run_id, attempt):
	current = identity()
	if any(plan[key] != current[key] for key in ("sha", "tree", "fingerprints")):
		raise ValueError("plan does not describe checked-out content")
	names = {name for group in GROUPS for name in JOBS[group]} | {"Validation plan"}
	jobs = effective_jobs(api, run_id, attempt, names)
	proof = jobs.get("Validation plan")
	origins, failed = {}, []
	for group, decision in plan["groups"].items():
		if decision["run"]:
			matches = [jobs[name] for name in JOBS[group] if name in jobs]
			if (
				results[group]["result"] == "success"
				and len(matches) == len(JOBS[group])
				and proof
				and proof["conclusion"] == "success"
				and proof["status"] == "completed"
				and all(job["conclusion"] == "success" and job["status"] == "completed" for job in matches)
			):
				origins[group] = {
					"run_id": run_id,
					"attempt": attempt,
					"sha": current["sha"],
					"proof_attempt": proof["attempt"],
					"jobs": job_references(jobs, JOBS[group]),
					"completed_at": max(job["completed_at"] for job in matches),
				}
			else:
				failed.append(group)
		elif results[group]["result"] == "skipped" and decision.get("origin"):
			try:
				origins[group] = verify_origin(api, decision["origin"], group, current["fingerprints"][group])
			except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, RuntimeError, zlib.error):
				failed.append(group)
		else:
			failed.append(group)

	if results["changes"]["result"] != "success":
		failed.append("changes")
	record = {
		"version": VERSION,
		"repository": api.repository,
		**current,
		"run_id": run_id,
		"attempt": attempt,
		"event": plan["event"],
		"origins": origins,
	}
	return record, failed


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.parse_args()
	api = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"])
	plan = json.loads(Path(".cache/ci-plan.json").read_text())
	record, failed = collect(
		plan,
		json.loads(os.environ["RESULTS"]),
		api,
		int(os.environ["GITHUB_RUN_ID"]),
		int(os.environ["GITHUB_RUN_ATTEMPT"]),
	)
	Path(".cache/validation.json").write_text(json.dumps(record, indent=2) + "\n")
	if failed:
		raise SystemExit("Failed validations: " + ", ".join(failed))

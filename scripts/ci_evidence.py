"""Verify original Actions jobs and Git objects before reusing validation."""

import argparse
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from scripts.ci_plan import GROUPS, JOBS, PROOF_JOB, VERSION, fingerprints, identity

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
		self.deadline = None
		self.remaining_requests = None
		self.lookup_requests = 0

	def start_lookup(self):
		self.deadline = time.monotonic() + 30
		self.remaining_requests = 40
		self.lookup_requests = 0

	def end_lookup(self):
		self.deadline = None
		self.remaining_requests = None

	def get(self, path, *, raw=False, max_bytes=MAX_BYTES):
		timeout = 30
		if self.deadline is not None:
			timeout = min(timeout, self.deadline - time.monotonic())
			if timeout <= 0:
				raise TimeoutError("evidence lookup time budget exceeded")
		key = (path, raw)
		if key in self.cache:
			return self.cache[key]
		if self.remaining_requests is not None:
			if self.remaining_requests <= 0:
				raise TimeoutError("evidence lookup request budget exceeded")
			self.remaining_requests -= 1
			self.lookup_requests += 1
		url = f"https://api.github.com/repos/{self.repository}{path}"
		request = urllib.request.Request(
			url,
			headers={
				"Authorization": f"Bearer {self.token}",
				"Accept": "application/vnd.github+json",
				"X-GitHub-Api-Version": "2022-11-28",
			},
		)
		with self.opener.open(request, timeout=timeout) as response:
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
		job = effective_jobs(self, run_id, attempt, [PROOF_JOB]).get(PROOF_JOB)
		if not job or not job_succeeded(job):
			raise ValueError("missing successful checkout proof job")
		text = self.get(f"/actions/jobs/{job['id']}/logs", raw=True, max_bytes=262_144).decode("utf-8")
		values = []
		for field in ("commit", "tree"):
			matches = re.findall(rf"(?m)^\S+ validated-{field}=([0-9a-f]{{40}})\s*$", text)
			if len(matches) != 1:
				raise ValueError("invalid runner checkout proof")
			values.append(matches[0])
		return tuple(values)

	def candidates(self, group, fingerprint):
		name = f"ci-{group}-{fingerprint}"
		artifacts = self.get(f"/actions/artifacts?name={name}&per_page=3")["artifacts"]
		return [
			artifact for artifact in artifacts[:3] if artifact["name"] == name and not artifact["expired"]
		]

	def evidence(self, run, *, artifact=None, group=None):
		if artifact is None:
			artifacts = self.pages(f"/actions/runs/{run['id']}/artifacts", "artifacts")
			artifact = next(
				(
					a
					for a in artifacts
					if not a["expired"]
					and (a["name"].startswith(f"ci-{group}-") if group else a["name"] == "ci-evidence")
				),
				None,
			)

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


def job_succeeded(job):
	if job.get("conclusion") != "success":
		return False
	if job.get("status") == "completed":
		return True
	if job.get("status") != "in_progress":
		return False
	try:
		started = datetime.fromisoformat(job["started_at"].replace("Z", "+00:00"))
		completed = datetime.fromisoformat(job["completed_at"].replace("Z", "+00:00"))
	except (KeyError, TypeError, ValueError, AttributeError):
		return False
	steps = job.get("steps")
	return (
		started.utcoffset() is not None
		and completed.utcoffset() is not None
		and completed >= started
		and isinstance(steps, list)
		and bool(steps)
		and all(
			isinstance(step, dict)
			and step.get("status") == "completed"
			and step.get("conclusion") in {"success", "skipped"}
			for step in steps
		)
		and any(step.get("name") == "Complete job" and step.get("conclusion") == "success" for step in steps)
	)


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


def verify_origin(api, origin, group, expected, *, now=None, running_run=None):
	now = now or datetime.now(UTC)
	run_id, attempt, sha = origin["run_id"], origin["attempt"], origin["sha"]
	if not isinstance(run_id, int) or not isinstance(attempt, int):
		raise ValueError("invalid run identity")
	run = api.get(f"/actions/runs/{run_id}")
	running_main_docs = (
		group == "docs"
		and run_id == running_run
		and run["status"] == "in_progress"
		and run.get("head_branch") == "main"
		and run["event"] in {"push", "workflow_dispatch"}
	)
	if (
		not (
			running_main_docs
			or (run["status"] == "completed" and run["conclusion"] in {"success", "failure"})
		)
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
		if not job_succeeded(job):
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
	api.start_lookup()
	try:
		for group in GROUPS:
			try:
				for artifact in api.candidates(group, plan["fingerprints"][group]):
					run_id = artifact["workflow_run"]["id"]
					if run_id == int(os.environ.get("GITHUB_RUN_ID", "0")):
						continue
					try:
						run = api.get(f"/actions/runs/{run_id}")
						record = api.evidence(run, artifact=artifact)
						if record["fingerprints"].get(group) != plan["fingerprints"][group]:
							continue
						origin = verify_origin(
							api, record["origins"][group], group, plan["fingerprints"][group]
						)
						plan["groups"][group].update(
							run=False, reason="verified equivalent validation", origin=origin
						)
						break
					except (
						ValueError,
						KeyError,
						TypeError,
						OSError,
						zipfile.BadZipFile,
						RuntimeError,
						zlib.error,
					) as error:
						plan["groups"][group]["reason"] = f"fresh validation: {type(error).__name__}"
			except (ValueError, KeyError, TypeError, OSError) as error:
				plan["groups"][group]["reason"] = f"fresh validation: {type(error).__name__}"
	finally:
		api.end_lookup()
		plan["lookup"] = {"requests": api.lookup_requests, "max_requests": 40, "max_seconds": 30}


def collect(plan, results, api, run_id, attempt, *, groups=GROUPS):
	current = identity()
	if any(plan[key] != current[key] for key in ("sha", "tree", "fingerprints")):
		raise ValueError("plan does not describe checked-out content")
	names = {name for group in groups for name in JOBS[group]} | {PROOF_JOB}
	jobs = effective_jobs(api, run_id, attempt, names)
	proof = jobs.get(PROOF_JOB)
	origins, failed = {}, []
	for group in groups:
		decision = plan["groups"][group]
		if decision["run"]:
			matches = [jobs[name] for name in JOBS[group] if name in jobs]
			if (
				results[group]["result"] == "success"
				and len(matches) == len(JOBS[group])
				and proof
				and job_succeeded(proof)
				and all(job_succeeded(job) for job in matches)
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
		elif (
			plan.get("release_only") is True
			and plan["event"] == "pull_request"
			and results[group]["result"] == "skipped"
		):
			# No evidence is recorded: the merged main commit must validate this content again.
			continue
		else:
			failed.append(group)

	if "docs_approval" in results and results["docs_approval"]["result"] != "success":
		failed.append("docs_approval")
	if "proof" in results and results["proof"]["result"] != "success":
		failed.append("proof")
	if "upgrade" in results and results["upgrade"]["result"] != ("success" if plan["upgrade"] else "skipped"):
		failed.append("upgrade")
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
	parser.add_argument("--group", choices=GROUPS)
	args = parser.parse_args()
	api = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"])
	plan = json.loads(Path(".cache/ci-plan.json").read_text())
	record, failed = collect(
		plan,
		json.loads(os.environ["RESULTS"]),
		api,
		int(os.environ["GITHUB_RUN_ID"]),
		int(os.environ["GITHUB_RUN_ATTEMPT"]),
		groups=(args.group,) if args.group else GROUPS,
	)
	Path(".cache/validation.json").write_text(json.dumps(record, indent=2) + "\n")
	for group in record["origins"]:
		directory = Path(".cache/evidence") / group
		directory.mkdir(parents=True, exist_ok=True)
		(directory / "validation.json").write_text(json.dumps(record, indent=2) + "\n")
		if output := os.environ.get("GITHUB_OUTPUT"):
			with open(output, "a") as stream:
				stream.write(f"{group}_fingerprint={record['fingerprints'][group]}\n")

	if failed:
		raise SystemExit("Failed validations: " + ", ".join(failed))

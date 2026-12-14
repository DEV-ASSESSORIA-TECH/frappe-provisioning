import io
import json
import zipfile
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from scripts.check_ci import documentation_run
from scripts.ci_evidence import GitHub, reuse
from scripts.ci_pages import prepare
from scripts.ci_plan import GROUPS, JOBS, PROOF_JOB, VERSION, identity, inventory


class RESTFixture:
	def __init__(self, group="unit"):
		self.current = identity()
		self.sha = self.current["sha"]
		self.tree = self.current["tree"]
		self.group = group
		self.calls = []
		self.stamp = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
		self.run = {
			"id": 100,
			"run_attempt": 2,
			"path": ".github/workflows/ci.yml",
			"head_sha": self.sha,
			"head_branch": "main",
			"repository": {"full_name": "owner/repo"},
			"event": "push",
			"status": "completed",
			"conclusion": "failure",
		}
		self.jobs = [
			{
				"id": number,
				"name": name,
				"status": "completed",
				"conclusion": "success",
				"completed_at": self.stamp,
			}
			for number, name in enumerate(JOBS[group], 11)
		]
		self.proof = {
			"id": 10,
			"name": PROOF_JOB,
			"status": "completed",
			"conclusion": "success",
			"completed_at": self.stamp,
		}
		origin = {
			"run_id": 100,
			"attempt": 1,
			"sha": self.sha,
			"proof_attempt": 1,
			"jobs": {job["name"]: {"id": job["id"], "attempt": 1} for job in self.jobs},
			"completed_at": self.stamp,
		}
		self.record = {
			**self.current,
			"version": VERSION,
			"repository": "owner/repo",
			"run_id": 100,
			"attempt": 1,
			"event": "push",
			"origins": {group: origin},
		}
		self.artifact = {
			"id": 1,
			"name": f"ci-{group}-{self.current['fingerprints'][group]}",
			"expired": False,
			"size_in_bytes": 1000,
			"workflow_run": {"id": 100},
		}
		self.routes = {
			"/actions/runs/100": self.run,
			f"/git/commits/{self.sha}": {"sha": self.sha, "tree": {"sha": self.tree}, "parents": []},
			f"/git/trees/{self.tree}?recursive=1": {
				"truncated": False,
				"tree": [
					{"path": path, "mode": mode, "type": kind, "sha": blob}
					for path, mode, kind, blob in inventory()
				],
			},
			"/actions/runs/100/attempts/1/jobs?per_page=100&page=1": {"jobs": [self.proof, *self.jobs]},
			"/actions/runs/100/attempts/2/jobs?per_page=100&page=1": {
				"jobs": [
					{"id": 50, "name": "Server / Frappe 15", "status": "completed", "conclusion": "failure"}
				]
			},
			"/actions/jobs/10/logs": (
				f"2026-12-14T12:00:00Z validated-commit={self.sha}\n"
				f"2026-12-14T12:00:00Z validated-tree={self.tree}\n"
			).encode(),
			"/actions/runs/100/artifacts?per_page=100&page=1": {
				"artifacts": [self.artifact, {"id": 2, "name": "documentation-site", "expired": False}]
			},
			"/git/ref/heads/main": {"object": {"sha": self.sha}},
			"/deployments?environment=github-pages&per_page=100&page=1": [],
		}
		for name in GROUPS:
			path = f"/actions/artifacts?name=ci-{name}-{self.current['fingerprints'][name]}&per_page=3"
			self.routes[path] = {"artifacts": [self.artifact] if name == group else []}
		self.api = GitHub("owner/repo", "sentinel")
		self.api.opener = self

	def open(self, request, timeout):
		path = request.full_url.removeprefix("https://api.github.com/repos/owner/repo")
		self.calls.append(path)
		if path == "/actions/artifacts/1/zip":
			stream = io.BytesIO()
			with zipfile.ZipFile(stream, "w") as archive:
				archive.writestr("validation.json", json.dumps(self.record))
			return io.BytesIO(stream.getvalue())
		value = self.routes[path]
		return io.BytesIO(value if isinstance(value, bytes) else json.dumps(value).encode())


class TestIndexedEvidenceContract(TestCase):
	def test_original_matrix_jobs_survive_unrelated_partial_rerun_through_real_client(self):
		fixture = RESTFixture()
		plan = {"groups": {group: {} for group in GROUPS}, "fingerprints": fixture.current["fingerprints"]}
		reuse(plan, fixture.api)
		self.assertFalse(plan["groups"]["unit"]["run"])
		self.assertTrue(plan["groups"]["server"]["run"])
		self.assertEqual(plan["groups"]["unit"]["origin"]["completed_at"], fixture.stamp)
		self.assertLessEqual(len(fixture.calls), 40)
		self.assertFalse(
			any(
				"workflows/ci.yml/runs" in path or path.endswith("/attempts/1/logs") for path in fixture.calls
			)
		)

	def test_new_failed_matrix_execution_cannot_be_hidden_by_old_index(self):
		fixture = RESTFixture()
		fixture.routes["/actions/runs/100/attempts/2/jobs?per_page=100&page=1"] = {
			"jobs": [{**fixture.jobs[0], "id": 99, "conclusion": "failure"}]
		}
		plan = {"groups": {group: {} for group in GROUPS}, "fingerprints": fixture.current["fingerprints"]}
		reuse(plan, fixture.api)
		self.assertTrue(plan["groups"]["unit"]["run"])

	def test_index_payload_cannot_claim_unverified_inputs(self):
		fixture = RESTFixture()
		fixture.record["fingerprints"] = {**fixture.current["fingerprints"], "unit": "forged"}
		plan = {"groups": {group: {} for group in GROUPS}, "fingerprints": fixture.current["fingerprints"]}
		reuse(plan, fixture.api)
		self.assertTrue(plan["groups"]["unit"]["run"])
		self.assertFalse(any(path.startswith("/git/") for path in fixture.calls))

	def test_pages_can_validate_and_prepare_completed_docs_while_ci_is_running(self):
		fixture = RESTFixture("docs")
		fixture.run.update(run_attempt=1, status="in_progress", conclusion=None)
		run = documentation_run("owner/repo", fixture.sha, "sentinel", run_id=100, api=fixture.api)
		self.assertEqual(run["docs_origin"]["jobs"]["Documentation"]["attempt"], 1)
		publication = prepare(fixture.api, fixture.sha, run_id=100)
		self.assertEqual(publication["publish"], "true")
		self.assertEqual(publication["artifact_run"], "100")

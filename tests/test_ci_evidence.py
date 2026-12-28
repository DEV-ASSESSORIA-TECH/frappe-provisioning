import io
import json
import zipfile
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest import TestCase
from unittest.mock import patch

from scripts.ci_evidence import GitHub, collect, job_succeeded, reuse, verify_origin
from scripts.ci_plan import GROUPS, JOBS, PROOF_JOB, VERSION

NOW = datetime(2026, 12, 14, 12, tzinfo=UTC)


class FakeGitHub:
	repository = "owner/repo"

	def __init__(self):
		self.run = {
			"id": 42,
			"run_attempt": 1,
			"path": ".github/workflows/ci.yml",
			"status": "completed",
			"conclusion": "success",
			"head_sha": "commit",
			"repository": {"full_name": self.repository},
			"event": "push",
		}
		self.hashes = dict.fromkeys(GROUPS, "fingerprint")
		self.commit = {"parents": [{"sha": "base"}, {"sha": "head"}], "tree": {"sha": "tree"}}
		self.jobs = [
			{"name": name, "status": "completed", "conclusion": "success", "completed_at": NOW.isoformat()}
			for names in JOBS.values()
			for name in names
		]
		for number, job in enumerate(self.jobs, 1):
			job["id"] = number
		self.jobs.append(
			{
				"name": PROOF_JOB,
				"id": 99,
				"status": "completed",
				"conclusion": "success",
				"completed_at": NOW.isoformat(),
			}
		)
		self.origin = {
			"run_id": 42,
			"attempt": 1,
			"sha": "commit",
			"proof_attempt": 1,
			"jobs": {
				job["name"]: {"id": job["id"], "attempt": 1}
				for job in self.jobs
				if job["name"] in JOBS["unit"]
			},
		}

		self.record = {
			"version": VERSION,
			"fingerprints": self.hashes,
			"origins": {
				group: {
					**self.origin,
					"jobs": {
						job["name"]: {"id": job["id"], "attempt": 1}
						for job in self.jobs
						if job["name"] in JOBS[group]
					},
				}
				for group in GROUPS
			},
		}

	def get(self, path):
		return self.run

	def content(self, sha):
		return self.commit, self.hashes

	def pages(self, path, key):
		if key == "jobs":
			return iter(self.jobs)
		return iter([self.run])

	def tested_content(self, run_id, attempt):
		return "commit", "tree"

	lookup_requests = 0

	def start_lookup(self):
		pass

	def end_lookup(self):
		pass

	def candidates(self, group, fingerprint):
		return [{"workflow_run": {"id": 42}}]

	def evidence(self, run, **kwargs):
		return self.record


class TestVerifiedOrigins(TestCase):
	def setUp(self):
		self.api = FakeGitHub()

	def verify(self, group="unit"):
		return verify_origin(self.api, self.api.origin, group, "fingerprint", now=NOW)

	def test_success_is_verified_and_original_time_retained(self):
		self.assertEqual(self.verify()["completed_at"], NOW.isoformat())

	def test_fork_pr_merge_is_allowed_but_not_head_only(self):
		self.api.run.update(event="pull_request", head_sha="head")
		self.verify()
		self.api.commit["parents"] = [{"sha": "base"}]
		with self.assertRaises(ValueError):
			self.verify()

	def test_missing_failed_skipped_and_duplicate_matrix_jobs_are_rejected(self):
		original = deepcopy(self.api.jobs)
		for status in ("failure", "cancelled", "skipped", "neutral"):
			self.api.jobs = deepcopy(original)
			self.api.jobs[1]["conclusion"] = status
			with self.subTest(status=status), self.assertRaises(ValueError):
				self.verify()
		self.api.jobs = [*original, original[1]]
		with self.assertRaises(ValueError):
			self.verify()
		self.api.jobs = []
		with self.assertRaises(ValueError):
			self.verify()

	def test_original_age_is_checked_not_artifact_age(self):
		for delta in (timedelta(days=7, seconds=1), timedelta(seconds=-1)):
			self.api.jobs[1]["completed_at"] = (NOW - delta).isoformat()
			with self.subTest(delta=delta), self.assertRaises(ValueError):
				self.verify()

	def test_untrusted_attempt_workflow_repository_event_and_commit_fail(self):
		for key, value in (
			("run_attempt", 2),
			("path", "other.yml"),
			("status", "in_progress"),
			("conclusion", "cancelled"),
			("repository", {"full_name": "foreign/repo"}),
			("event", "schedule"),
			("head_sha", "different"),
		):
			previous = self.api.run[key]
			self.api.run[key] = value
			with self.subTest(key=key), self.assertRaises(ValueError):
				self.verify()
			self.api.run[key] = previous
		self.api.hashes["unit"] = "different"
		with self.assertRaises(ValueError):
			self.verify()

	def test_group_success_is_independent_of_other_group_failure(self):
		self.api.run["conclusion"] = "failure"
		self.verify()

	def test_no_evidence_and_api_failure_require_fresh_checks(self):
		plan = {"fingerprints": self.api.hashes, "groups": {g: {"run": False} for g in GROUPS}}
		with patch.object(self.api, "candidates", side_effect=OSError("unavailable")):
			reuse(plan, self.api)
		self.assertTrue(all(d["run"] for d in plan["groups"].values()))

	def test_force_bypasses_api_and_runs_every_group(self):
		plan = {"groups": {g: {} for g in GROUPS}}
		with patch.object(self.api, "candidates", side_effect=AssertionError("must not look up")):
			reuse(plan, self.api, force=True)
		self.assertTrue(all(d["run"] for d in plan["groups"].values()))

	def test_aggregate_rejects_skips_without_verified_origin(self):
		current = {"sha": "commit", "tree": "tree", "fingerprints": self.api.hashes}
		plan = {**current, "event": "push", "groups": {g: {"run": False} for g in GROUPS}}
		results = {g: {"result": "skipped"} for g in GROUPS}
		results["changes"] = {"result": "success"}
		with patch("scripts.ci_evidence.identity", return_value=current):
			record, failed = collect(plan, results, self.api, 43, 1)
		self.assertEqual(set(failed), set(GROUPS))
		self.assertFalse(record["origins"])

	def test_aggregate_accepts_release_metadata_skips_only_for_pull_requests(self):
		current = {"sha": "commit", "tree": "tree", "fingerprints": self.api.hashes}
		results = {g: {"result": "skipped"} for g in GROUPS}
		results["changes"] = {"result": "success"}
		for event, expected in (("pull_request", set()), ("push", set(GROUPS))):
			plan = {
				**current,
				"event": event,
				"release_only": True,
				"groups": {g: {"run": False} for g in GROUPS},
			}
			with patch("scripts.ci_evidence.identity", return_value=current):
				record, failed = collect(plan, results, self.api, 43, 1)
			self.assertEqual(set(failed), expected)
			self.assertFalse(record["origins"])

	def test_aggregate_records_only_actual_successes(self):
		current = {"sha": "commit", "tree": "tree", "fingerprints": self.api.hashes}
		plan = {**current, "event": "push", "groups": {g: {"run": True} for g in GROUPS}}
		results = {g: {"result": "success"} for g in GROUPS}
		results["changes"] = {"result": "success"}
		with patch("scripts.ci_evidence.identity", return_value=current):
			record, failed = collect(plan, results, self.api, 43, 1)
		self.assertFalse(failed)
		self.assertEqual(record["origins"]["unit"]["run_id"], 43)

	def test_aggregate_requires_the_planned_upgrade(self):
		current = {"sha": "commit", "tree": "tree", "fingerprints": self.api.hashes}
		for planned, result, expected in (
			(True, "success", []),
			(True, "failure", ["upgrade"]),
			(True, "skipped", ["upgrade"]),
			(False, "skipped", []),
			(False, "success", ["upgrade"]),
		):
			with self.subTest(planned=planned, result=result):
				plan = {
					**current,
					"event": "push",
					"upgrade": planned,
					"groups": {g: {"run": True} for g in GROUPS},
				}
				results = {g: {"result": "success"} for g in (*GROUPS, "changes")}
				results["upgrade"] = {"result": result}
				with patch("scripts.ci_evidence.identity", return_value=current):
					self.assertEqual(collect(plan, results, self.api, 43, 1)[1], expected)

	def test_successful_reuse_retains_origin_across_a_second_generation(self):
		now = datetime.now(UTC) - timedelta(hours=1)
		for job in self.api.jobs:
			job["completed_at"] = now.isoformat()
		plan = {"fingerprints": self.api.hashes.copy(), "groups": {g: {} for g in GROUPS}}
		reuse(plan, self.api)
		self.assertTrue(all(not d["run"] for d in plan["groups"].values()))
		self.assertEqual(plan["groups"]["unit"]["origin"]["completed_at"], now.isoformat())
		self.api.record["origins"] = {g: d["origin"] for g, d in plan["groups"].items()}
		reuse(plan, self.api)
		self.assertEqual(plan["groups"]["unit"]["origin"]["run_id"], 42)
		self.assertEqual(plan["groups"]["unit"]["origin"]["completed_at"], now.isoformat())

	def test_tampered_checkout_and_changed_group_inputs_are_not_reused(self):
		with patch.object(self.api, "tested_content", return_value=("different", "tree")):
			with self.assertRaisesRegex(ValueError, "runner-recorded"):
				self.verify()
		for job in self.api.jobs:
			job["completed_at"] = datetime.now(UTC).isoformat()
		hashes = self.api.hashes.copy()
		hashes["server"] = "changed"
		plan = {"fingerprints": hashes, "groups": {g: {} for g in GROUPS}}
		reuse(plan, self.api)
		self.assertTrue(plan["groups"]["server"]["run"])
		self.assertFalse(plan["groups"]["docs"]["run"])

	def test_partial_rerun_retains_successful_jobs_and_their_original_attempts(self):
		first = deepcopy(self.api.jobs)
		second = [{**job, "id": job["id"] + 100} for job in first if job["name"] in JOBS["docs"]]
		self.api.run["run_attempt"] = 2

		def pages(path, key):
			return iter(second if "/attempts/2/" in path else first)

		self.api.pages = pages
		current = {"sha": "commit", "tree": "tree", "fingerprints": self.api.hashes}
		plan = {**current, "event": "push", "groups": {g: {"run": True} for g in GROUPS}}
		results = {g: {"result": "success"} for g in GROUPS}
		results["changes"] = {"result": "success"}
		with patch("scripts.ci_evidence.identity", return_value=current):
			record, failed = collect(plan, results, self.api, 42, 2)
		self.assertFalse(failed)
		self.assertEqual(record["origins"]["unit"]["jobs"]["Unit / Python 3.11"]["attempt"], 1)
		self.assertEqual(record["origins"]["docs"]["jobs"]["Documentation"]["attempt"], 2)
		verify_origin(self.api, record["origins"]["unit"], "unit", "fingerprint", now=NOW)
		verify_origin(self.api, self.api.record["origins"]["unit"], "unit", "fingerprint", now=NOW)
		verify_origin(self.api, record["origins"]["docs"], "docs", "fingerprint", now=NOW)

	def test_early_docs_approval_does_not_wait_for_server_results(self):
		current = {"sha": "commit", "tree": "tree", "fingerprints": self.api.hashes}
		plan = {**current, "event": "push", "groups": {g: {"run": True} for g in GROUPS}}
		results = {name: {"result": "success"} for name in ("proof", "changes", "docs")}
		with patch("scripts.ci_evidence.identity", return_value=current):
			record, failed = collect(plan, results, self.api, 42, 1, groups=("docs",))
		self.assertFalse(failed)
		self.assertEqual(set(record["origins"]), {"docs"})

	def test_docs_approval_accepts_terminal_steps_when_job_status_lags(self):
		proof = next(job for job in self.api.jobs if job["name"] == PROOF_JOB)
		proof.update(
			status="in_progress",
			started_at=(NOW - timedelta(seconds=6)).isoformat(),
			steps=[
				{"name": "Record tested content", "status": "completed", "conclusion": "success"},
				{"name": "Complete job", "status": "completed", "conclusion": "success"},
			],
		)
		current = {"sha": "commit", "tree": "tree", "fingerprints": self.api.hashes}
		plan = {**current, "event": "pull_request", "groups": {g: {"run": True} for g in GROUPS}}
		results = {name: {"result": "success"} for name in ("proof", "changes", "docs")}
		with patch("scripts.ci_evidence.identity", return_value=current):
			record, failed = collect(plan, results, self.api, 42, 1, groups=("docs",))
		self.assertEqual(failed, [])
		self.assertIn("docs", record["origins"])

	def test_running_workflow_is_allowed_only_for_exact_main_documentation_source(self):
		self.api.run.update(status="in_progress", conclusion=None, head_branch="main")
		origin = self.api.record["origins"]["docs"]
		verify_origin(self.api, origin, "docs", "fingerprint", now=NOW, running_run=42)
		for changes, running in (
			({}, None),
			({}, 43),
			({"head_branch": "feature"}, 42),
			({"event": "pull_request"}, 42),
		):
			original = self.api.run.copy()
			self.api.run.update(changes)
			with self.subTest(changes=changes, running=running), self.assertRaises(ValueError):
				verify_origin(self.api, origin, "docs", "fingerprint", now=NOW, running_run=running)
			self.api.run = original
		with self.assertRaises(ValueError):
			verify_origin(self.api, self.api.origin, "unit", "fingerprint", now=NOW, running_run=42)


class TestEvidenceTransport(TestCase):
	def archive(self, files):
		stream = io.BytesIO()
		with zipfile.ZipFile(stream, "w") as archive:
			for name, content in files.items():
				archive.writestr(name, content)
		return stream.getvalue()

	def test_runner_proof_uses_only_the_dedicated_trusted_job_log(self):
		api = GitHub("owner/repo", "token")
		sha, tree = "a" * 40, "b" * 40
		proof = f"2026-12-14T12:00:00.000Z validated-commit={sha}\n2026-12-14T12:00:00.001Z validated-tree={tree}\n"
		job = {"name": PROOF_JOB, "id": 77, "status": "completed", "conclusion": "success"}
		with (
			patch.object(api, "pages", return_value=iter([job])),
			patch.object(api, "get", return_value=proof.encode()) as get,
		):
			self.assertEqual(api.tested_content(42, 1), (sha, tree))
			get.assert_called_once_with("/actions/jobs/77/logs", raw=True, max_bytes=262_144)
		with (
			patch.object(api, "pages", return_value=iter([{**job, "name": "Automation"}])),
			self.assertRaises(ValueError),
		):
			api.tested_content(42, 1)

	def test_evidence_artifact_must_match_repository_and_run_attempt(self):
		api = GitHub("owner/repo", "token")
		run = {"id": 42, "run_attempt": 1}
		record = {
			"version": VERSION,
			"repository": "owner/repo",
			"run_id": 42,
			"attempt": 1,
			"origins": {},
			"fingerprints": {},
		}
		artifact = {"id": 7, "name": "ci-evidence", "expired": False, "size_in_bytes": 100}
		with (
			patch.object(api, "pages", return_value=iter([artifact])),
			patch.object(api, "get", return_value=self.archive({"validation.json": json.dumps(record)})),
		):
			self.assertEqual(api.evidence(run), record)
		record["attempt"] = 2
		with (
			patch.object(api, "pages", return_value=iter([artifact])),
			patch.object(api, "get", return_value=self.archive({"validation.json": json.dumps(record)})),
			self.assertRaises(ValueError),
		):
			api.evidence(run)

	def test_candidate_lookup_is_one_filtered_request_without_history_scan(self):
		api = GitHub("owner/repo", "token")
		with patch.object(api, "get", return_value={"artifacts": []}) as get:
			self.assertEqual(api.candidates("unit", "a" * 64), [])
			get.assert_called_once_with("/actions/artifacts?name=ci-unit-" + "a" * 64 + "&per_page=3")

	def test_lookup_budget_stops_before_network_when_time_or_requests_are_exhausted(self):
		api = GitHub("owner/repo", "token")
		api.start_lookup()
		api.remaining_requests = 0
		with patch.object(api.opener, "open", side_effect=AssertionError("network must not run")):
			with self.assertRaises(TimeoutError):
				api.get("/test")
		api.deadline = 0
		with self.assertRaises(TimeoutError):
			api.get("/test")
		api.end_lookup()


class TestTerminalJobEvidence(TestCase):
	def setUp(self):
		self.job = {
			"status": "in_progress",
			"conclusion": "success",
			"started_at": "2026-12-15T18:20:24Z",
			"completed_at": "2026-12-15T18:20:30Z",
			"steps": [
				{"name": "Record tested content", "status": "completed", "conclusion": "success"},
				{"name": "Complete job", "status": "completed", "conclusion": "success"},
			],
		}

	def test_inconsistent_status_requires_all_terminal_facts(self):
		self.assertTrue(job_succeeded(self.job))
		for changes in (
			{"status": "queued"},
			{"conclusion": None},
			{"conclusion": "failure"},
			{"completed_at": None},
			{"completed_at": "invalid"},
			{"completed_at": "2026-12-15T18:20:23Z"},
			{"started_at": "2026-12-15T18:20:24"},
			{"steps": []},
			{"steps": self.job["steps"][:1]},
			{"steps": [{**self.job["steps"][0], "status": "in_progress"}, self.job["steps"][1]]},
			{"steps": [{**self.job["steps"][0], "conclusion": "failure"}, self.job["steps"][1]]},
		):
			with self.subTest(changes=changes):
				self.assertFalse(job_succeeded({**self.job, **changes}))

	def test_checkout_log_verification_uses_the_same_terminal_facts(self):
		api = GitHub("owner/repo", "token")
		sha, tree = "a" * 40, "b" * 40
		proof = {**self.job, "id": 77, "name": PROOF_JOB}
		log = f"2026-12-15T18:20:27Z validated-commit={sha}\n2026-12-15T18:20:27Z validated-tree={tree}\n"
		with (
			patch.object(api, "pages", return_value=iter([proof])),
			patch.object(api, "get", return_value=log.encode()),
		):
			self.assertEqual(api.tested_content(42, 1), (sha, tree))

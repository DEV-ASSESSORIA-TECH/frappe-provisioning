from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest import TestCase
from unittest.mock import patch

from scripts.ci_evidence import collect, reuse, verify_origin
from scripts.ci_plan import GROUPS, JOBS, VERSION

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
		self.origin = {"run_id": 42, "attempt": 1, "sha": "commit"}
		self.record = {"version": VERSION, "origins": dict.fromkeys(GROUPS, self.origin)}

	def get(self, path):
		return self.run

	def content(self, sha):
		return self.commit, self.hashes

	def pages(self, path, key):
		if key == "jobs":
			return iter(self.jobs)
		return iter([self.run])

	def evidence(self, run):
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
		with patch.object(self.api, "pages", side_effect=OSError("unavailable")):
			reuse(plan, self.api)
		self.assertTrue(all(d["run"] for d in plan["groups"].values()))

	def test_force_bypasses_api_and_runs_every_group(self):
		plan = {"groups": {g: {} for g in GROUPS}}
		with patch.object(self.api, "pages", side_effect=AssertionError("must not look up")):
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

	def test_aggregate_records_only_actual_successes(self):
		current = {"sha": "commit", "tree": "tree", "fingerprints": self.api.hashes}
		plan = {**current, "event": "push", "groups": {g: {"run": True} for g in GROUPS}}
		results = {g: {"result": "success"} for g in GROUPS}
		results["changes"] = {"result": "success"}
		with patch("scripts.ci_evidence.identity", return_value=current):
			record, failed = collect(plan, results, self.api, 43, 1)
		self.assertFalse(failed)
		self.assertEqual(record["origins"]["unit"]["run_id"], 43)

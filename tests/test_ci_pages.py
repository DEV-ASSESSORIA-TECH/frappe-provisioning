from unittest import TestCase
from unittest.mock import patch

from scripts.check_ci import documentation_run
from scripts.ci_pages import guard, prepare, publication_needed


class PagesAPI:
	repository = "owner/repo"
	token = "token"

	def __init__(self):
		self.current = "main"
		self.deployments = []
		self.statuses = [{"state": "success"}]
		self.hashes = {"main": "new", "old": "old"}
		self.source = {"id": 42, "event": "pull_request", "head_branch": "feature"}
		self.artifacts = [{"name": "documentation-site", "expired": False}]

	def get(self, path):
		if path == "/git/ref/heads/main":
			return {"object": {"sha": self.current}}
		if path.startswith("/deployments?"):
			return self.deployments
		if "/statuses?" in path:
			return self.statuses
		return self.source

	def content(self, sha):
		return {}, {"docs": self.hashes[sha]}

	def pages(self, path, key):
		return iter(self.artifacts)


class TestPagesContentGate(TestCase):
	def setUp(self):
		self.api = PagesAPI()

	def test_first_and_changed_documentation_publish(self):
		self.assertTrue(publication_needed(self.api, "main", "new"))
		self.api.deployments = [{"id": 1, "sha": "old"}]
		self.assertTrue(publication_needed(self.api, "main", "new"))

	def test_same_documentation_and_old_main_run_do_not_publish(self):
		self.api.deployments = [{"id": 1, "sha": "old"}]
		self.assertFalse(publication_needed(self.api, "main", "old"))
		self.assertFalse(publication_needed(self.api, "old", "old"))

	def test_failed_or_inactive_latest_state_requires_publication_even_after_success(self):
		self.api.deployments = [{"id": 1, "sha": "main"}]
		for state in ("failure", "error", "inactive"):
			self.api.statuses = [{"state": state}, {"state": "success"}]
			with self.subTest(state=state):
				self.assertTrue(publication_needed(self.api, "main", "new"))

	def test_code_only_main_advance_keeps_approved_documentation_publishable(self):
		self.api.hashes["old"] = "new"
		self.assertTrue(publication_needed(self.api, "old", "new"))
		self.api.hashes["main"] = "changed docs"
		self.assertFalse(publication_needed(self.api, "old", "new"))

	def test_guard_accepts_code_only_advance_and_rejects_new_docs(self):
		self.api.hashes["old"] = "new"
		guard(self.api, "old")
		self.api.hashes["old"] = "old"
		with self.assertRaises(ValueError):
			guard(self.api, "old")

	def test_pr_artifact_is_never_used_but_main_artifact_is(self):
		run = {"docs_fingerprint": "new", "docs_origin": {"run_id": 42}}
		with patch("scripts.ci_pages.documentation_run", return_value=run):
			self.assertEqual(prepare(self.api, "main")["artifact_run"], "")
			self.api.source.update(event="push", head_branch="main")
			self.assertEqual(prepare(self.api, "main")["artifact_run"], "42")
			self.api.artifacts[0]["expired"] = True
			self.assertEqual(prepare(self.api, "main")["artifact_run"], "")

	def test_docs_gate_accepts_successful_docs_when_other_groups_fail(self):
		run = {"id": 42, "event": "push", "head_branch": "main", "head_sha": "main", "conclusion": "failure"}
		self.api.pages = lambda path, key: iter([run])
		self.api.evidence = lambda run, **kwargs: {"sha": "main", "origins": {"docs": {"run_id": 42}}}
		with (
			patch("scripts.check_ci.GitHub", return_value=self.api),
			patch("scripts.check_ci.verify_origin", return_value={"run_id": 42}),
		):
			self.assertEqual(documentation_run("owner/repo", "main", "token")["id"], 42)

	def test_requested_ci_run_is_checked_before_whole_workflow_completes(self):
		run = {"id": 42, "event": "push", "head_branch": "main", "head_sha": "main", "status": "in_progress"}
		self.api.get = lambda path: run
		self.api.evidence = lambda run, **kwargs: {"sha": "main", "origins": {"docs": {"run_id": 42}}}
		with patch("scripts.check_ci.verify_origin", return_value={"run_id": 42}) as verify:
			self.assertEqual(
				documentation_run("owner/repo", "main", "token", run_id=42, api=self.api)["id"], 42
			)
			self.assertEqual(verify.call_args.kwargs["running_run"], 42)

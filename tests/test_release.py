import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from scripts.publish_release import publish, release_notes, tag_commit


class ReleaseAPI:
	def __init__(self):
		self.calls = []
		self.ref = None
		self.release = None
		self.pr = {
			"number": 2,
			"merged_at": "merged",
			"merge_commit_sha": "tested",
			"base": {"ref": "main"},
			"head": {"ref": "release-please--branches--main", "repo": {"full_name": "owner/repo"}},
			"labels": [{"name": "autorelease: pending"}],
		}

	def request(self, method, path, data=None, **kwargs):
		self.calls.append((method, path, deepcopy(data)))
		if method == "GET" and "/pulls?" in path:
			return [self.pr]
		if path.startswith("/git/ref/tags/"):
			return self.ref
		if path == "/git/refs" and method == "POST":
			self.ref = {"object": {"type": "commit", "sha": data["sha"]}}
			return self.ref
		if path.startswith("/releases/tags/"):
			return self.release
		if path == "/releases" and method == "POST":
			self.release = {**data, "html_url": "https://example.invalid/release"}
			return self.release
		if path.startswith("/labels/") and method == "GET":
			return None
		return {}


class TestPinnedRelease(TestCase):
	def setUp(self):
		self.root = Path(self.enterContext(TemporaryDirectory()))
		(self.root / "frappe_provisioning").mkdir()
		(self.root / "frappe_provisioning/__init__.py").write_text('__version__ = "0.1.0"')
		(self.root / ".release-please-manifest.json").write_text(json.dumps({".": "0.1.0"}))
		(self.root / "CHANGELOG.md").write_text(
			"# Changelog\n\n## [0.1.0](url)\n\n### Features\n\n* feature\n\n## 0.0.1\n\n* old"
		)
		self.api = ReleaseAPI()
		self.gate = Mock()

	def publish(self):
		return publish(
			"owner/repo", "tested", "app-token", "read-token", self.root, api=self.api, gate=self.gate
		)

	def test_release_remains_pinned_when_main_advances(self):
		self.gate.side_effect = lambda *args: setattr(self.api, "current_main", "newer-untested")
		release = self.publish()
		self.gate.assert_called_once_with("owner/repo", "tested", "read-token")
		self.assertEqual(self.api.ref["object"]["sha"], "tested")
		self.assertEqual(release["target_commitish"], "tested")
		self.assertNotIn("old", release["body"])

	def test_newly_merged_release_pr_cannot_be_published_by_an_older_ci_run(self):
		self.api.pr["merge_commit_sha"] = "newer-untested"
		self.assertIsNone(self.publish())
		self.assertFalse(any(method != "GET" for method, _, _ in self.api.calls))

	def test_ci_failure_prevents_any_publication(self):
		self.gate.side_effect = ValueError("CI not approved")
		with self.assertRaises(ValueError):
			self.publish()
		self.assertEqual(self.api.calls, [])

	def test_rerun_does_not_duplicate_tags_or_releases(self):
		self.publish()
		self.publish()
		for path in ("/git/refs", "/releases"):
			self.assertEqual(sum(method == "POST" and url == path for method, url, _ in self.api.calls), 1)

	def test_existing_tag_on_another_commit_is_never_moved(self):
		self.api.ref = {"object": {"type": "commit", "sha": "other"}}
		with self.assertRaisesRegex(ValueError, "refusing to move"):
			self.publish()
		self.assertFalse(any(method == "POST" and url == "/releases" for method, url, _ in self.api.calls))

	def test_only_merged_release_bot_branch_in_this_repository_is_eligible(self):
		for name, replacement in (
			("merged_at", None),
			("base", {"ref": "other"}),
			("head", {"ref": "feature"}),
			("labels", []),
		):
			with self.subTest(name=name):
				original = deepcopy(self.api.pr)
				self.api.pr[name] = replacement
				self.assertIsNone(self.publish())
				self.api.pr = original
		self.assertFalse(any(method != "GET" for method, _, _ in self.api.calls))

	def test_versions_and_changelog_are_checked_before_creating_a_tag(self):
		(self.root / ".release-please-manifest.json").write_text('{".":"0.2.0"}')
		with self.assertRaisesRegex(ValueError, "versions differ"):
			self.publish()
		self.assertIsNone(self.api.ref)
		with self.assertRaisesRegex(ValueError, "no changelog"):
			release_notes("## 0.0.1\nold", "0.1.0")

	def test_annotated_tags_are_peeled_before_validation(self):
		api = Mock()
		api.request.return_value = {"object": {"type": "commit", "sha": "tested"}}
		self.assertEqual(tag_commit(api, {"object": {"type": "tag", "sha": "annotated"}}), "tested")

	def test_partial_failure_after_tag_creation_can_resume(self):
		original = self.api.request
		fail = True

		def request(method, path, data=None, **kwargs):
			nonlocal fail
			if method == "POST" and path == "/releases" and fail:
				fail = False
				raise RuntimeError("temporary release API failure")
			return original(method, path, data, **kwargs)

		self.api.request = request
		with self.assertRaisesRegex(RuntimeError, "temporary"):
			self.publish()
		self.assertIsNotNone(self.api.ref)
		self.assertIsNone(self.api.release)
		self.publish()
		self.assertEqual(
			sum(method == "POST" and path == "/git/refs" for method, path, _ in self.api.calls), 1
		)

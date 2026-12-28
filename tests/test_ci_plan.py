import ast
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.ci_plan import (
	GROUPS,
	RELEASE_BRANCH,
	VERSION_MODULE,
	changes,
	domains,
	emit,
	identity,
	make_plan,
)


class TestVersionModule(TestCase):
	def test_it_only_assigns_the_version(self):
		"""Changes to this module do not run the unit and server tests, so it must not hold other code."""
		module = ast.parse(Path(__file__).resolve().parents[1].joinpath(VERSION_MODULE).read_text())
		[assignment] = module.body
		self.assertIsInstance(assignment, ast.Assign)
		self.assertEqual([target.id for target in assignment.targets], ["__version__"])
		self.assertIsInstance(assignment.value, ast.Constant)


class GitRepositoryTestCase(TestCase):
	def setUp(self):
		self.temp = self.enterContext(TemporaryDirectory())
		previous = os.getcwd()
		self.addCleanup(os.chdir, previous)
		os.chdir(self.temp)
		self.run_git("init", "-q")
		self.run_git("config", "user.name", "Test")
		self.run_git("config", "user.email", "test@example.invalid")
		self.write("docs/index.md", "first")
		self.write("frappe_provisioning/__init__.py", "first")
		self.commit()

	def run_git(self, *args):
		return subprocess.check_output(["git", *args], stderr=subprocess.STDOUT).decode().strip()

	def write(self, name, content):
		path = Path(name)
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text(content)

	def commit(self):
		self.run_git("add", ".")
		self.run_git("commit", "-qm", "test")
		return self.run_git("rev-parse", "HEAD")


class TestContentPlan(GitRepositoryTestCase):
	def test_docs_do_not_change_code_fingerprints(self):
		before = identity()
		self.write("docs/index.md", "second")
		self.commit()
		after = identity()
		self.assertNotEqual(before["tree"], after["tree"])
		for group in GROUPS:
			self.assertEqual(before["fingerprints"][group] == after["fingerprints"][group], group != "docs")
		plan = make_plan(before["sha"])
		self.assertEqual([g for g, d in plan["groups"].items() if d["run"]], ["docs"])

	def test_empty_commit_keeps_identity_and_forced_plan_runs_all(self):
		before = identity()
		self.run_git("commit", "--allow-empty", "-qm", "empty")
		after = identity()
		self.assertNotEqual(before["sha"], after["sha"])
		self.assertEqual(before["tree"], after["tree"])
		self.assertEqual(before["fingerprints"], after["fingerprints"])
		self.assertTrue(all(d["run"] for d in make_plan(before["sha"], force=True)["groups"].values()))

	def test_outputs_name_the_runs_of_reused_groups(self):
		plan = make_plan(identity()["sha"])
		plan["groups"]["server"]["origin"] = {"run_id": 42}
		output = Path("output")
		with patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}):
			os.environ.pop("GITHUB_STEP_SUMMARY", None)
			emit(plan)
		lines = output.read_text().splitlines()
		self.assertIn("server_run=42", lines)
		self.assertIn("automation_run=", lines)

	def test_unknown_workflow_and_policy_changes_affect_all(self):
		for path in ("unknown", ".github/workflows/ci.yml", "scripts/ci_plan.py", "pyproject.toml"):
			self.assertEqual(domains(path), set(GROUPS))

	def test_rename_and_deletion_include_old_paths(self):
		before = identity()["sha"]
		self.run_git("mv", "docs/index.md", "docs/moved.md")
		self.run_git("rm", "frappe_provisioning/__init__.py")
		self.commit()
		self.assertEqual(
			set(changes(before)), {"docs/index.md", "docs/moved.md", "frappe_provisioning/__init__.py"}
		)

	def test_python_change_does_not_require_docs(self):
		before = identity()["sha"]
		self.write("frappe_provisioning/__init__.py", "second")
		self.commit()
		self.assertFalse(make_plan(before)["groups"]["docs"]["run"])

	def test_merge_and_squash_commits_preserve_tree_and_fingerprints(self):
		base = identity()["sha"]
		self.run_git("checkout", "-qb", "feature")
		self.write("frappe_provisioning/__init__.py", "feature")
		feature = self.commit()
		expected = identity()
		self.run_git("checkout", "-qb", "merged", base)
		self.run_git("merge", "--no-ff", "-m", "merge", feature)
		merged = identity()
		self.run_git("checkout", "-qb", "squashed", base)
		self.run_git("merge", "--squash", feature)
		self.commit()
		squashed = identity()
		self.assertNotEqual(merged["sha"], squashed["sha"])
		for result in (merged, squashed):
			self.assertEqual(result["tree"], expected["tree"])
			self.assertEqual(result["fingerprints"], expected["fingerprints"])

	def test_rebase_with_documentation_base_change_keeps_code_fingerprints(self):
		base_branch = self.run_git("branch", "--show-current")
		self.run_git("checkout", "-qb", "feature")
		self.write("frappe_provisioning/__init__.py", "feature")
		self.commit()
		before = identity()
		self.run_git("checkout", base_branch)
		self.write("docs/index.md", "updated base")
		self.commit()
		self.run_git("checkout", "feature")
		self.run_git("rebase", base_branch)
		after = identity()
		self.assertNotEqual(before["tree"], after["tree"])
		for group in GROUPS:
			self.assertEqual(before["fingerprints"][group] == after["fingerprints"][group], group != "docs")

	def test_missing_push_or_merge_base_forces_full_validation(self):
		for event in ("push", "pull_request"):
			with self.subTest(event=event):
				plan = make_plan("1" * 40, event=event)
				self.assertTrue(plan["base_unavailable"])
				self.assertTrue(all(group["run"] for group in plan["groups"].values()))

	def test_documentation_python_invalidates_lint_without_server_tests(self):
		self.assertEqual(domains("tests/docs/test_links.py"), {"linters", "docs"})
		before = identity()
		self.write("tests/docs/test_links.py", "import unused\n")
		self.commit()
		after = identity()
		for group in GROUPS:
			self.assertEqual(
				before["fingerprints"][group] == after["fingerprints"][group],
				group not in {"docs", "linters"},
			)


class TestReleasePullRequestPlan(GitRepositoryTestCase):
	repository = "owner/repo"

	def setUp(self):
		super().setUp()
		self.write("frappe_provisioning/__init__.py", '"""App."""\n\n__version__ = "0.3.1"\n')
		self.write(".release-please-manifest.json", '{\n  ".": "0.3.1"\n}\n')
		self.write("CHANGELOG.md", "# Changelog\n")
		self.base = self.commit()

	def release(self, version="0.4.0"):
		self.write("frappe_provisioning/__init__.py", f'"""App."""\n\n__version__ = "{version}"\n')
		self.write(".release-please-manifest.json", f'{{\n  ".": "{version}"\n}}\n')
		self.write("CHANGELOG.md", f"# Changelog\n\n## {version}\n")

	def plan(self, *, head_ref=RELEASE_BRANCH, head_repository=repository, event="pull_request", force=False):
		return make_plan(
			self.base,
			force=force,
			event=event,
			head_ref=head_ref,
			head_repository=head_repository,
			repository=self.repository,
		)

	def test_release_metadata_pull_request_skips_every_group(self):
		self.release()
		self.commit()
		plan = self.plan()
		self.assertTrue(plan["release_only"])
		self.assertFalse(any(group["run"] for group in plan["groups"].values()))
		self.assertTrue(plan["upgrade"])

	def test_other_branches_forks_pushes_and_forced_runs_validate_release_content(self):
		self.release()
		self.commit()
		for options in (
			{"head_ref": "feat/release"},
			{"head_repository": "fork/repo"},
			{"head_repository": None},
			{"event": "push"},
			{"force": True},
		):
			with self.subTest(**options):
				plan = self.plan(**options)
				self.assertNotIn("release_only", plan)
				self.assertTrue(any(group["run"] for group in plan["groups"].values()))

	def test_upgrade_runs_before_the_merge(self):
		self.release()
		self.commit()
		for options, expected in (
			({}, True),
			({"force": True}, True),
			({"head_ref": "feat/release"}, False),
			({"head_repository": "fork/repo"}, False),
			({"event": "push"}, False),
			({"event": "push", "force": True}, False),
			({"event": "workflow_dispatch"}, True),
			({"event": "schedule"}, True),
		):
			with self.subTest(**options):
				self.assertEqual(self.plan(**options)["upgrade"], expected)
		self.write("scripts/check_upgrade.py", "changed = True\n")
		self.commit()
		self.assertTrue(self.plan(head_ref="feat/upgrade")["upgrade"])

	def test_merged_release_keeps_the_validation_of_unit_and_server_tests(self):
		before = identity()["fingerprints"]
		self.release()
		self.commit()
		after = identity()["fingerprints"]
		self.assertEqual({group for group in GROUPS if before[group] == after[group]}, {"unit", "server"})
		plan = self.plan(event="push")
		self.assertEqual(
			{group for group, decision in plan["groups"].items() if decision["run"]},
			{"linters", "package", "automation", "docs"},
		)

	def test_release_branch_with_other_changes_runs_affected_groups(self):
		for path, content in (
			("frappe_provisioning/__init__.py", '"""App."""\n\n__version__ = "0.4.0"\nimport os\n'),
			("frappe_provisioning/__init__.py", '"""Changed."""\n\n__version__ = "0.4.0"\n'),
			(".release-please-manifest.json", '{".": "0.4.0", "other": "1"}'),
			(".release-please-manifest.json", "not json"),
			("frappe_provisioning/api.py", "changed = True\n"),
			("pyproject.toml", "changed = true\n"),
		):
			with self.subTest(path=path, content=content):
				self.run_git("checkout", "-q", "-B", "candidate", self.base)
				self.release()
				self.write(path, content)
				self.commit()
				plan = self.plan()
				self.assertNotIn("release_only", plan)
				self.assertTrue(plan["groups"]["linters"]["run"])

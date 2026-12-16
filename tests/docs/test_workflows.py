from pathlib import Path
from unittest import TestCase

import yaml

ROOT = Path(__file__).resolve().parents[2]


def workflow(name):
	return yaml.load((ROOT / ".github/workflows" / name).read_text(), Loader=yaml.BaseLoader)


def ancestors(jobs, name):
	dependencies = jobs[name].get("needs", [])
	if isinstance(dependencies, str):
		dependencies = [dependencies]
	return set(dependencies).union(*(ancestors(jobs, dependency) for dependency in dependencies))


class TestPublicationGraph(TestCase):
	def test_documentation_dispatch_does_not_wait_for_code_jobs(self):
		jobs = workflow("ci.yml")["jobs"]
		upstream = ancestors(jobs, "publish_docs")
		self.assertIn("docs", upstream)
		self.assertIn("proof", upstream)
		self.assertTrue(
			upstream.isdisjoint({"server", "unit", "package", "automation", "linters", "required"})
		)
		self.assertIn("docs_approval", jobs["required"]["needs"])
		self.assertNotIn("publish_docs", jobs["required"]["needs"])

	def test_dispatch_runs_after_reused_docs_but_not_without_approval_or_after_cancellation(self):
		condition = workflow("ci.yml")["jobs"]["publish_docs"]["if"]
		self.assertIn("!cancelled()", condition)
		for docs in ("success", "skipped"):
			for approval, cancelled, ref, event, expected in (
				("success", False, "refs/heads/main", "push", True),
				("success", False, "refs/heads/main", "workflow_dispatch", True),
				("failure", False, "refs/heads/main", "push", False),
				("skipped", False, "refs/heads/main", "push", False),
				("success", True, "refs/heads/main", "push", False),
				("success", False, "refs/pull/1/merge", "pull_request", False),
				("success", False, "refs/heads/main", "schedule", False),
			):
				with self.subTest(docs=docs, approval=approval, cancelled=cancelled, ref=ref, event=event):
					expression = condition.replace("!cancelled()", repr(not cancelled))
					for name, value in {
						"needs.docs_approval.result": approval,
						"github.ref": ref,
						"github.event_name": event,
					}.items():
						expression = expression.replace(name, repr(value))
					expression = " ".join(expression.split()).replace("&&", " and ").replace("||", " or ")
					# Without a status function, GitHub's implicit success() propagates skipped ancestors.
					implicit_success = "cancelled()" in condition or docs == "success"
					self.assertEqual(implicit_success and eval(expression, {"__builtins__": {}}), expected)

	def test_dispatch_write_permission_is_restricted_to_main_without_repo_execution(self):
		jobs = workflow("ci.yml")["jobs"]
		for name, job in jobs.items():
			if job.get("permissions", {}).get("actions") == "write":
				self.assertEqual(name, "publish_docs")
				self.assertIn("github.ref == 'refs/heads/main'", job["if"])
				self.assertIn("github.event_name == 'push'", job["if"])
				self.assertFalse(any("uses" in step for step in job["steps"]))
		dispatch = jobs["publish_docs"]["steps"][0]
		self.assertEqual(dispatch["continue-on-error"], "true")
		self.assertIn("gh workflow run pages.yml --ref main", dispatch["run"])

	def test_pages_validates_on_trusted_main_before_optional_source_checkout(self):
		pages = workflow("pages.yml")
		self.assertNotIn("workflow_run", pages["on"])
		prepare = pages["jobs"]["prepare"]
		self.assertEqual(prepare["permissions"]["deployments"], "read")
		self.assertEqual(prepare["steps"][0]["with"]["ref"], "main")
		steps = prepare["steps"]
		gate = next(i for i, step in enumerate(steps) if step.get("id") == "ci")
		optional = next(
			i
			for i, step in enumerate(steps)
			if step.get("with", {}).get("ref") == "${{ steps.ci.outputs.source_sha }}"
		)
		self.assertLess(gate, optional)
		self.assertEqual(pages["jobs"]["deploy"]["steps"][0]["with"]["ref"], "main")


class TestPyPIPublication(TestCase):
	def test_registry_publish_consumes_the_verified_release_artifact_without_checkout(self):
		jobs = workflow("release.yml")["jobs"]
		publish = jobs["publish_pypi"]
		self.assertEqual(publish["needs"], "assets")
		self.assertEqual(publish["permissions"], {"actions": "read", "id-token": "write"})
		self.assertTrue(all("run" not in step for step in publish["steps"]))
		self.assertFalse(any("checkout" in step.get("uses", "") for step in publish["steps"]))
		self.assertEqual(jobs["assets"]["steps"][-1]["with"]["name"], publish["steps"][0]["with"]["name"])
		checks = [step.get("run", "") for step in jobs["assets"]["steps"]]
		self.assertTrue(any("scripts.check_ci" in command for command in checks))
		self.assertTrue(any("check_package.py --tag" in command for command in checks))
		for name, job in jobs.items():
			if name != "publish_pypi":
				self.assertNotIn("id-token", job.get("permissions", {}))

	def test_publication_is_automatic_when_configured_with_manual_recovery(self):
		release = workflow("release.yml")
		publish = release["jobs"]["publish_pypi"]
		self.assertIn("vars.PYPI_PUBLISH_ENABLED == 'true'", publish["if"])
		self.assertIn("github.ref == 'refs/heads/main'", publish["if"])
		self.assertIn("inputs.tag != ''", publish["if"])
		self.assertIn("inputs.publish_to == 'testpypi'", publish["if"])
		self.assertIn("inputs.publish_to == 'pypi'", publish["if"])
		self.assertEqual(release["on"]["workflow_dispatch"]["inputs"]["publish_to"]["default"], "none")
		self.assertIn("inputs.publish_to", publish["environment"]["name"])
		self.assertIn("test.pypi.org", publish["steps"][-1]["with"]["repository-url"])
		self.assertRegex(publish["steps"][-1]["uses"], r"pypa/gh-action-pypi-publish@[0-9a-f]{40}$")

	def test_release_build_and_upload_share_one_workflow_run(self):
		release = workflow("release.yml")
		self.assertNotIn("release", release["on"])
		jobs = release["jobs"]
		self.assertEqual(jobs["assets"]["needs"], "release")
		self.assertIn("needs.release.outputs.tag", jobs["assets"]["if"])
		self.assertIn("needs.release.result == 'success'", jobs["assets"]["if"])
		self.assertIn("github.event_name == 'workflow_run'", jobs["publish_pypi"]["if"])
		self.assertEqual(jobs["release"]["outputs"]["tag"], "${{ steps.published.outputs.tag }}")

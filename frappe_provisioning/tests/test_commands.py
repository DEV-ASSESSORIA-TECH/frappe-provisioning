from unittest import TestCase
from unittest.mock import Mock, patch

import frappe
from click.testing import CliRunner

from frappe_provisioning.commands import provisioning
from frappe_provisioning.engine.planner import Change, Plan
from frappe_provisioning.engine.resource import ProvisioningError, Resource, Source


class TestCommands(TestCase):
	def setUp(self):
		self.db = Mock()
		self.lifecycle = {}
		for name in ("init", "connect", "destroy"):
			self.lifecycle[name] = self.enterContext(patch(f"frappe_provisioning.commands.frappe.{name}"))
		self.enterContext(patch("frappe_provisioning.commands.frappe.db", self.db))
		self.runner = CliRunner()
		self.context = frappe._dict(sites=["disposable_test"], profile=False)

	def invoke(self, command):
		return self.runner.invoke(provisioning, [command], obj=self.context)

	def test_plan_does_not_write_and_closes_connection(self):
		with patch("frappe_provisioning.commands.engine.plan", return_value=Plan([])):
			result = self.invoke("plan")
		self.assertEqual(result.exit_code, 0, result.output)
		self.db.commit.assert_not_called()
		self.db.rollback.assert_not_called()
		self.lifecycle["init"].assert_called_once_with("disposable_test")
		self.lifecycle["connect"].assert_called_once_with()
		self.lifecycle["destroy"].assert_called_once_with()

	def test_plan_violation_returns_one(self):
		resource = Resource("memory", "validate", {}, Source("app", "test.json", 0), "missing")
		with patch(
			"frappe_provisioning.commands.engine.plan",
			return_value=Plan([Change(resource, "violation", False)]),
		):
			result = self.invoke("plan")
		self.assertEqual(result.exit_code, 1)
		self.assertIn("missing on the site", result.output)
		self.db.commit.assert_not_called()
		self.lifecycle["destroy"].assert_called_once_with()

	def test_apply_commits(self):
		with patch("frappe_provisioning.commands.engine.apply", return_value=Plan([])):
			result = self.invoke("apply")
		self.assertEqual(result.exit_code, 0, result.output)
		self.db.commit.assert_called_once_with()
		self.db.rollback.assert_not_called()
		self.lifecycle["destroy"].assert_called_once_with()

	def test_apply_rolls_back_errors(self):
		for error in (ProvisioningError("invalid plan"), RuntimeError("save failed")):
			with self.subTest(error=error):
				self.db.reset_mock()
				self.lifecycle["destroy"].reset_mock()
				with patch("frappe_provisioning.commands.engine.apply", side_effect=error):
					result = self.invoke("apply")
				self.assertNotEqual(result.exit_code, 0)
				self.db.commit.assert_not_called()
				self.db.rollback.assert_called_once_with()
				self.lifecycle["destroy"].assert_called_once_with()

	def test_plan_error_closes_connection(self):
		with patch("frappe_provisioning.commands.engine.plan", side_effect=ProvisioningError("bad manifest")):
			result = self.invoke("plan")
		self.assertEqual(result.exit_code, 1)
		self.assertIn("bad manifest", result.output)
		self.db.commit.assert_not_called()
		self.lifecycle["destroy"].assert_called_once_with()

	def test_unstable_apply_commits_and_returns_one(self):
		resource = Resource("memory", "managed", {}, Source("app", "test.json", 0), "unstable")
		check = Change(resource, "update", True, {"label": ("ACTUAL", "actual")})
		with patch("frappe_provisioning.commands.engine.apply", return_value=Plan([], unstable=[check])):
			result = self.invoke("apply")
		self.assertEqual(result.exit_code, 1)
		self.assertIn("unstable", result.output)
		self.db.commit.assert_called_once_with()
		self.db.rollback.assert_not_called()

	def test_connection_failure_closes_connection(self):
		self.lifecycle["connect"].side_effect = RuntimeError("connect failed")
		for command in ("plan", "apply"):
			with self.subTest(command=command):
				self.lifecycle["destroy"].reset_mock()
				result = self.invoke(command)
				self.assertNotEqual(result.exit_code, 0)
				self.db.rollback.assert_not_called()
				self.lifecycle["destroy"].assert_called_once_with()

from frappe.tests import UnitTestCase

from frappe_provisioning.engine import policies
from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import find_duplicates, parse_manifest
from frappe_provisioning.engine.planner import build_plan, normalize
from frappe_provisioning.engine.report import format_plan
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.tests.utils import MemoryHandler


def parse(content, handler):
	return parse_manifest(content, "app", "manifests/test.json", {handler.resource_type: handler})


def resource(name, policy="managed", **attributes):
	return {"type": "memory", "policy": policy, "spec": {"name": name, **attributes}}


class TestManifest(UnitTestCase):
	def test_valid_manifest(self):
		resources, errors = parse({"resources": [resource("a", label="A")]}, MemoryHandler())
		self.assertEqual(errors, [])
		self.assertEqual(len(resources), 1)
		self.assertEqual(resources[0].key, "a")
		self.assertEqual(str(resources[0].source), "app:manifests/test.json#0")

	def test_manifest_policy_is_the_default_for_its_resources(self):
		entry = {"type": "memory", "spec": {"name": "a"}}
		resources, errors = parse({"policy": "default", "resources": [entry]}, MemoryHandler())
		self.assertEqual(errors, [])
		self.assertEqual(resources[0].policy, "default")

	def test_resource_without_policy_is_invalid(self):
		_, errors = parse({"resources": [{"type": "memory", "spec": {"name": "a"}}]}, MemoryHandler())
		self.assertEqual(errors, ["app:manifests/test.json#0: missing policy"])

	def test_errors_are_collected(self):
		content = {
			"extra": 1,
			"resources": [
				{"type": "unknown", "policy": "managed", "spec": {}},
				resource("a", policy="unknown"),
				{"type": "memory", "policy": "managed", "spec": {}},
				"not an object",
			],
		}
		_, errors = parse(content, MemoryHandler())
		self.assertEqual(
			errors,
			[
				"app:manifests/test.json: unknown attribute 'extra'",
				"app:manifests/test.json#0: unknown resource type 'unknown'",
				"app:manifests/test.json#1: unknown policy 'unknown'",
				"app:manifests/test.json#2: missing required attribute 'name'",
				"app:manifests/test.json#3: a resource must be a JSON object",
			],
		)

	def test_resources_must_be_a_list(self):
		_, errors = parse({"resources": {}}, MemoryHandler())
		self.assertEqual(errors, ["app:manifests/test.json: 'resources' must be a list"])

	def test_identity_must_be_a_string(self):
		_, errors = parse({"resources": [resource(1)]}, MemoryHandler())
		self.assertEqual(errors, ["app:manifests/test.json#0: attribute 'name' must be a string"])

	def test_duplicate_resources(self):
		resources, _ = parse({"resources": [resource("a"), resource("a")]}, MemoryHandler())
		self.assertEqual(
			find_duplicates(resources),
			["app:manifests/test.json#1: memory a is already declared at app:manifests/test.json#0"],
		)


class TestPlan(UnitTestCase):
	def plan(self, entries, existing=None):
		handler = MemoryHandler(existing)
		resources, errors = parse({"resources": entries}, handler)
		self.assertEqual(errors, [])
		return build_plan(resources, {"memory": handler}), handler

	def test_missing_resource_is_created_by_default_and_managed(self):
		plan, _ = self.plan([resource("a", "default"), resource("b", "managed")])
		self.assertEqual([c.action for c in plan.changes], [policies.CREATE, policies.CREATE])

	def test_default_never_updates(self):
		plan, _ = self.plan([resource("a", "default", label="New")], {"a": {"label": "Old"}})
		self.assertEqual(plan.changes[0].action, policies.UNCHANGED)

	def test_managed_updates_only_differences(self):
		plan, _ = self.plan(
			[resource("a", label="New", hidden=1)], {"a": {"name": "a", "label": "Old", "hidden": "1"}}
		)
		change = plan.changes[0]
		self.assertEqual(change.action, policies.UPDATE)
		self.assertEqual(change.differences, {"label": ("Old", "New")})

	def test_managed_unchanged(self):
		plan, _ = self.plan([resource("a", label="A")], {"a": {"label": "A"}})
		self.assertEqual(plan.changes[0].action, policies.UNCHANGED)

	def test_validate_reports_missing_and_different_resources(self):
		plan, _ = self.plan(
			[
				resource("a", "validate", label="A"),
				resource("b", "validate", label="B"),
				resource("c", "validate", label="C"),
			],
			{"b": {"label": "Other"}, "c": {"label": "C"}},
		)
		self.assertEqual(
			[c.action for c in plan.changes], [policies.VIOLATION, policies.VIOLATION, policies.UNCHANGED]
		)

	def test_normalize(self):
		self.assertEqual(normalize(None), normalize(""))
		self.assertEqual(normalize(True), normalize("1"))
		self.assertEqual(normalize(0), normalize("0"))
		self.assertEqual(normalize(2.0), normalize(2))
		self.assertNotEqual(normalize(0), normalize(None))


class TestExecute(UnitTestCase):
	def test_writes_creates_and_updates(self):
		handler = MemoryHandler({"b": {"label": "Old"}, "c": {"label": "C"}})
		resources, _ = parse(
			{"resources": [resource("a", label="A"), resource("b", label="New"), resource("c", label="C")]},
			handler,
		)
		execute(build_plan(resources, {"memory": handler}), {"memory": handler})
		self.assertEqual(handler.calls, [("create", "a"), ("update", "b")])
		self.assertEqual(handler.store["b"], {"label": "New"})

	def test_violation_writes_nothing(self):
		handler = MemoryHandler()
		resources, _ = parse({"resources": [resource("a"), resource("b", "validate")]}, handler)
		with self.assertRaises(ProvisioningError):
			execute(build_plan(resources, {"memory": handler}), {"memory": handler})
		self.assertEqual(handler.calls, [])

	def test_unstable_resources(self):
		handler = MemoryHandler(on_save=lambda record: {**record, "label": record["label"].upper()})
		resources, _ = parse({"resources": [resource("a", label="a"), resource("b", label="B")]}, handler)
		plan = build_plan(resources, {"memory": handler})
		execute(plan, {"memory": handler})
		self.assertEqual([str(change.resource) for change in plan.unstable], ["memory a"])
		self.assertEqual(plan.unstable[0].differences, {"label": ("A", "a")})

	def test_apply_twice_is_idempotent(self):
		handler = MemoryHandler()
		resources, _ = parse({"resources": [resource("a", label="A")]}, handler)
		execute(build_plan(resources, {"memory": handler}), {"memory": handler})
		second = build_plan(resources, {"memory": handler})
		self.assertEqual(second.writes, [])


class TestReport(UnitTestCase):
	def test_format_plan(self):
		handler = MemoryHandler({"b": {"label": "Old"}, "c": {"label": "C"}, "d": {"label": "D"}})
		resources, _ = parse(
			{
				"resources": [
					resource("a", label="A"),
					resource("b", label="New"),
					resource("c", label="C"),
					resource("e", "validate"),
				]
			},
			handler,
		)
		self.assertEqual(
			format_plan(build_plan(resources, {"memory": handler})),
			"\n".join(
				[
					"+ create memory a (app:manifests/test.json#0)",
					"~ update memory b (app:manifests/test.json#1)",
					"    label: 'Old' -> 'New'",
					"! violation memory e (app:manifests/test.json#3)",
					"    missing on the site",
					"Plan: 1 to create, 1 to update, 1 unchanged, 1 violations.",
				]
			),
		)

	def test_format_unstable(self):
		handler = MemoryHandler(on_save=lambda record: {**record, "label": "changed"})
		resources, _ = parse({"resources": [resource("a", label="A")]}, handler)
		plan = build_plan(resources, {"memory": handler})
		execute(plan, {"memory": handler})
		self.assertEqual(
			format_plan(plan).splitlines()[1:],
			[
				"? unstable memory a (app:manifests/test.json#0): the site changed the value on save",
				"    label: 'changed' -> 'A'",
				"Plan: 1 to create, 0 to update, 0 unchanged, 0 violations, 1 unstable.",
			],
		)

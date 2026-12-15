from unittest import TestCase
from unittest.mock import Mock

from frappe_provisioning.engine.executor import execute
from frappe_provisioning.engine.manifest import parse_manifest
from frappe_provisioning.engine.planner import build_plan
from frappe_provisioning.engine.report import format_plan
from frappe_provisioning.engine.resource import ProvisioningError, Resource, Source
from frappe_provisioning.tests.utils import MemoryHandler


def declaration(name, *, app="app", path="test.json", kind="memory", requires=(), policy="managed", **spec):
	return Resource(kind, policy, {"name": name, **spec}, Source(app, path, 0), name, name, tuple(requires))


class TestDependencies(TestCase):
	def setUp(self):
		self.handler = MemoryHandler()
		self.handlers = {"memory": self.handler}

	def plan(self, resources):
		return build_plan(resources, self.handlers)

	def test_same_type_dependencies_override_declaration_order(self):
		plan = self.plan([declaration("child", requires=["parent"]), declaration("parent")])
		self.assertEqual([c.resource.id for c in plan.changes], ["parent", "child"])

	def test_cross_manifest_and_app_dependencies(self):
		plan = self.plan(
			[
				declaration("child", path="child.json", requires=["base:parent"]),
				declaration("parent", app="base", path="parent.json"),
			]
		)
		self.assertEqual([c.resource.source.app for c in plan.changes], ["base", "app"])

	def test_ids_are_app_scoped(self):
		other = declaration("other_record", app="other")
		other.id = "a"
		self.assertEqual(len(self.plan([declaration("a"), other]).changes), 2)

	def test_duplicate_ids_across_resource_types_fail_before_reads(self):
		other = MemoryHandler()
		other.resource_type = "other"
		self.handlers["other"] = other
		second = declaration("different_record", kind="other")
		second.id = "a"
		self.handler.read = Mock()
		other.read = Mock()
		with self.assertRaisesRegex(ProvisioningError, "already declared"):
			self.plan([declaration("a"), second])
		self.handler.read.assert_not_called()
		other.read.assert_not_called()

	def test_handler_priority_breaks_ties_and_dependencies_override_it(self):
		other = MemoryHandler()
		other.resource_type = "other"
		other.order = 1
		self.handlers["other"] = other
		plan = self.plan(
			[
				declaration("first"),
				declaration("last", kind="other", requires=["first"]),
				declaration("independent", kind="other"),
				declaration("second"),
			]
		)
		self.assertEqual([c.resource.id for c in plan.changes], ["independent", "first", "last", "second"])

	def test_legacy_order_without_ids(self):
		first = declaration("b")
		second = declaration("a")
		first.id = second.id = None
		self.assertEqual([c.resource.key for c in self.plan([first, second]).changes], ["b", "a"])

	def test_invalid_graph_does_not_read_or_write(self):
		cases = [
			([declaration("a", requires=["missing"])], "does not exist"),
			([declaration("a", requires=["a"])], "itself"),
			([declaration("a"), declaration("b", requires=["a", "app:a"])], "repeated"),
			([declaration("a"), declaration("a", path="other.json")], "already declared"),
			([declaration("a", requires=["b"]), declaration("b", requires=["a"])], "cycle"),
			([declaration("a", kind="unknown")], "unknown resource type"),
		]
		self.handler.read = Mock()
		for resources, error in cases:
			with self.subTest(error=error):
				with self.assertRaisesRegex(ProvisioningError, error):
					self.plan(resources)
		self.handler.read.assert_not_called()
		self.assertEqual(self.handler.calls, [])

	def test_cycle_error_includes_path_and_sources(self):
		with self.assertRaises(ProvisioningError) as raised:
			self.plan(
				[
					declaration("a", requires=["b"]),
					declaration("b", requires=["c"]),
					declaration("c", requires=["a"]),
				]
			)
		message = str(raised.exception)
		self.assertIn("app:a (app:test.json#0) -> app:b", message)
		self.assertIn("app:c (app:test.json#0) -> app:a", message)

	def test_deep_cycle_does_not_depend_on_python_recursion_limit(self):
		resources = [declaration(f"r{i}", requires=[f"r{(i + 1) % 1500}"]) for i in range(1500)]
		with self.assertRaisesRegex(ProvisioningError, "dependency cycle"):
			self.plan(resources)

	def test_resources_without_explicit_ids_cannot_be_targets(self):
		target = declaration("a")
		target.id = None
		with self.assertRaisesRegex(ProvisioningError, "does not exist"):
			self.plan([target, declaration("b", requires=["a"])])

	def test_unchanged_dependency_is_available_during_stability_check(self):
		self.handler.store["a"] = {"name": "a"}
		plan = self.plan([declaration("b", requires=["a"]), declaration("a")])
		execute(plan, self.handlers)
		self.assertEqual(self.handler.calls, [("create", "b")])
		self.assertEqual(plan.unstable, [])
		self.assertEqual(self.plan([declaration("b", requires=["a"]), declaration("a")]).writes, [])

	def test_execution_keeps_contiguous_batches(self):
		events = []

		class RecordingHandler(MemoryHandler):
			def apply_changes(self, changes):
				events.append((self.resource_type, [c.resource.id for c in changes]))
				super().apply_changes(changes)

		first, other = RecordingHandler(), RecordingHandler()
		other.resource_type = "other"
		self.handlers = {"memory": first, "other": other}
		resources = [
			declaration("a"),
			declaration("b", kind="other", requires=["a"]),
			declaration("c", requires=["b"]),
		]
		execute(self.plan(resources), self.handlers)
		self.assertEqual(events, [("memory", ["a"]), ("other", ["b"]), ("memory", ["c"])])

	def test_violation_on_dependency_blocks_all_writes(self):
		plan = self.plan([declaration("a", policy="validate"), declaration("b", requires=["a"])])
		with self.assertRaises(ProvisioningError):
			execute(plan, self.handlers)
		self.assertEqual(self.handler.calls, [])

	def test_report_includes_qualified_id(self):
		self.assertIn("[app:a]", format_plan(self.plan([declaration("a")])))

	def test_manifest_metadata_validation(self):
		for attributes in (
			{"id": None},
			{"id": "a:b"},
			{"id": "á"},
			{"id": " a"},
			{"id": []},
			{"id": {}},
			{"depends_on": "a"},
			{"depends_on": None},
			{"depends_on": [None]},
			{"depends_on": [{}]},
			{"depends_on": ["a:b:c"]},
			{"type": []},
			{"policy": {}},
		):
			with self.subTest(attributes=attributes):
				entry = {"type": "memory", "policy": "managed", "spec": {"name": "a"}, **attributes}
				resources, errors = parse_manifest({"resources": [entry]}, "app", "test.json", self.handlers)
				self.assertEqual(resources, [])
				self.assertTrue(errors)

	def test_manifest_parses_optional_metadata(self):
		resources, errors = parse_manifest(
			{
				"policy": "managed",
				"resources": [
					{"type": "memory", "id": "A-1._", "depends_on": ["other:a"], "spec": {"name": "a"}}
				],
			},
			"app",
			"test.json",
			self.handlers,
		)
		self.assertEqual(errors, [])
		self.assertEqual(resources[0].id, "A-1._")
		self.assertEqual(resources[0].depends_on, ("other:a",))


class TestPlanningEffects(TestCase):
	def test_only_dependency_ancestors_are_visible_and_diamonds_are_deduplicated(self):
		seen = []

		class ScopedHandler(MemoryHandler):
			def for_plan(self, effects):
				seen.append(tuple(effects))
				return self

			def planning_effect(self, change):
				return change.resource.id

		handler = ScopedHandler()
		build_plan(
			[
				declaration("root"),
				declaration("unrelated"),
				declaration("left", requires=["root"]),
				declaration("right", requires=["root"]),
				declaration("leaf", requires=["left", "right"]),
			],
			{"memory": handler},
		)
		self.assertEqual(seen, [(), (), ("root",), ("root",), ("root", "left", "right")])

	def test_effects_do_not_leak_between_plans(self):
		handler = MemoryHandler()
		handler.for_plan = Mock(return_value=handler)
		handler.planning_effect = Mock(return_value="schema")
		resources = [declaration("root"), declaration("leaf", requires=["root"])]
		build_plan(resources, {"memory": handler})
		build_plan([declaration("independent")], {"memory": handler})
		self.assertEqual(handler.for_plan.call_args.args, ([],))

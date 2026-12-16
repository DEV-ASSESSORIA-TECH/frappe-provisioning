import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipIf
from unittest.mock import patch

from frappe_provisioning.api import (
	ExternalSource,
	ManifestSource,
	Provisioner,
	format_json_report,
	load_external_source,
)
from frappe_provisioning.engine.discovery import configured_sources, select_consumers
from frappe_provisioning.engine.external import SourceGroup
from frappe_provisioning.engine.manifest import source_files
from frappe_provisioning.engine.provenance import clean_revision_error, git_revision
from frappe_provisioning.engine.report import format_plan, format_sources
from frappe_provisioning.engine.resource import ProvisioningError
from frappe_provisioning.tests.utils import MemoryHandler

INSTALLED = ("frappe", "frappe_provisioning", "consumer_app")


def manifest(*names):
	return json.dumps(
		{
			"policy": "managed",
			"resources": [{"type": "memory", "id": name, "spec": {"name": name}} for name in names],
		}
	)


class SourceTestCase(TestCase):
	def setUp(self):
		self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
		self.descriptor = {
			"format_version": 1,
			"name": "production",
			"groups": [{"path": "shared"}, {"path": "consumer_app", "requires_apps": ["consumer_app"]}],
		}
		self.write("shared/roles.json", manifest("role"))
		self.write("consumer_app/notes/note.json", manifest("note"))
		self.write("consumer_app/tasks/todo.json", manifest("todo"))
		self.save()

	def write(self, relative, text):
		path = self.root / relative
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text(text)
		return path

	def save(self):
		self.write("provisioning.json", json.dumps(self.descriptor))

	def load(self, installed=INSTALLED, reserved=()):
		return load_external_source(str(self.root), installed_apps=installed, reserved_names=reserved)


class TestDescriptor(SourceTestCase):
	def test_valid_descriptor_reads_groups_recursively_in_path_order(self):
		source = self.load()
		self.assertEqual(source.name, "production")
		self.assertEqual(source.root, self.root)
		files = source_files(source.manifest_source())
		self.assertEqual(
			[file.relative_to(self.root).as_posix() for file in files],
			["shared/roles.json", "consumer_app/notes/note.json", "consumer_app/tasks/todo.json"],
		)
		self.assertTrue(source.manifest_source().recursive)

	def test_hidden_entries_and_links_to_directories_are_not_read(self):
		self.write("consumer_app/.drafts/draft.json", "not json")
		self.write("consumer_app/.ignored.json", "not json")
		outside = Path(self.enterContext(TemporaryDirectory()))
		(outside / "other.json").write_text(manifest("other"))
		(self.root / "consumer_app" / "linked").symlink_to(outside, target_is_directory=True)
		files = source_files(self.load().manifest_source())
		self.assertEqual(len(files), 3)

	def test_linked_files_cannot_escape_the_source(self):
		outside = Path(self.enterContext(TemporaryDirectory())) / "outside.json"
		outside.write_text(manifest("outside"))
		(self.root / "consumer_app" / "escape.json").symlink_to(outside)
		with self.assertRaisesRegex(ProvisioningError, "outside"):
			self.load()

	def test_missing_required_app_fails_or_skips_on_request(self):
		with self.assertRaisesRegex(ProvisioningError, "requires apps that are not installed: consumer_app"):
			self.load(installed=("frappe",))
		self.descriptor["groups"][1]["when_missing"] = "skip"
		self.save()
		source = self.load(installed=("frappe",))
		self.assertEqual([group.path for group in source.active_groups], ["shared"])
		self.assertEqual(source.groups[1].missing_apps, ("consumer_app",))
		self.assertEqual(
			source.describe()["groups"][1],
			{
				"path": "consumer_app",
				"status": "skipped",
				"requires_apps": ["consumer_app"],
				"missing_apps": ["consumer_app"],
			},
		)

	def test_every_descriptor_error_is_reported_at_once(self):
		self.descriptor.update(
			format_version=2,
			name="Bad-Name",
			extra=True,
			document_doctypes=["Role", "Role"],
			require_clean_git="yes",
		)
		self.descriptor["groups"] = [
			{"path": "../outside"},
			{"path": "/absolute"},
			{"path": "."},
			{"path": "provisioning.json"},
			{"path": "missing"},
			{"path": "shared", "when_missing": "skip"},
			{"path": "consumer_app", "requires_apps": "consumer_app"},
			"text",
		]
		self.save()
		with self.assertRaises(ProvisioningError) as raised:
			self.load()
		message = str(raised.exception)
		for expected in (
			"unknown attribute 'extra'",
			"format_version must be 1",
			"name must start",
			"must not repeat a DocType",
			"require_clean_git must be a boolean",
			"groups[0]: path '../outside' is outside the source",
			"groups[1]: path '/absolute' must be relative",
			"groups[2]: path '.' must name a directory or file below the source root",
			"groups[3]: path 'provisioning.json' is the source descriptor",
			"groups[4]: path 'missing' does not exist",
			"groups[5]: when_missing requires requires_apps",
			"groups[6]: requires_apps must be a list",
			"groups[7]: a group must be a JSON object",
		):
			self.assertIn(expected, message)

	def test_overlapping_and_empty_groups_fail(self):
		self.descriptor["groups"] = [{"path": "consumer_app"}, {"path": "consumer_app/tasks"}]
		self.save()
		with self.assertRaisesRegex(ProvisioningError, "overlap"):
			self.load()
		(self.root / "empty").mkdir()
		self.descriptor["groups"] = [{"path": "empty"}]
		self.save()
		with self.assertRaisesRegex(ProvisioningError, "contains no manifests"):
			self.load()

	def test_names_of_apps_cannot_be_taken(self):
		for name, reserved in (
			("consumer_app", ()),
			("frappe_provisioning", ()),
			("future_app", ("future_app",)),
		):
			self.descriptor["name"] = name
			self.save()
			with self.subTest(name=name), self.assertRaisesRegex(ProvisioningError, "is an app name"):
				self.load(reserved=reserved)

	def test_path_and_descriptor_requirements(self):
		for path, expected in (
			("relative/path", "must be absolute"),
			(str(self.root / "missing"), "is not a directory"),
			("", "non-empty string"),
		):
			with self.subTest(path=path), self.assertRaisesRegex(ProvisioningError, expected):
				load_external_source(path, installed_apps=INSTALLED)
		(self.root / "provisioning.json").write_text("{")
		with self.assertRaisesRegex(ProvisioningError, "invalid JSON"):
			self.load()
		(self.root / "provisioning.json").unlink()
		with self.assertRaisesRegex(ProvisioningError, "has no provisioning.json"):
			self.load()


class TestEmbeddedExternalSources(SourceTestCase):
	def test_sources_follow_explicit_manifests_and_own_their_resources(self):
		app = Path(self.enterContext(TemporaryDirectory()))
		(app / "base.json").write_text(manifest("base"))
		self.write(
			"shared/roles.json",
			json.dumps(
				{
					"policy": "managed",
					"resources": [
						{
							"type": "memory",
							"id": "role",
							"depends_on": ["consumer:base"],
							"spec": {"name": "role"},
						}
					],
				}
			),
		)
		handler = MemoryHandler()
		provisioner = Provisioner(
			manifests=[ManifestSource("consumer", app, ("base.json",))],
			handlers={"memory": handler},
			sources=[self.load()],
		)
		with patch("frappe_provisioning.engine.provenance.shutil.which", return_value=None):
			plan = provisioner.apply()
		self.assertEqual(
			[(change.resource.source.app, change.resource.id) for change in plan.changes],
			[
				("consumer", "base"),
				("production", "role"),
				("production", "note"),
				("production", "todo"),
			],
		)
		self.assertEqual(set(handler.store), {"base", "role", "note", "todo"})
		self.assertEqual(plan.sources[0]["revision"], {"vcs": None, "reason": "git_unavailable"})
		report = json.loads(format_json_report(plan, operation="apply"))
		self.assertEqual(report["sources"][0]["name"], "production")
		self.assertIn("Source production: " + str(self.root) + " without Git revision", format_plan(plan))

	def test_source_names_must_be_unique_consumers(self):
		source = self.load()
		for manifests, sources in (
			([ManifestSource("production", self.root, ())], [source]),
			([], [source, source]),
		):
			with (
				self.subTest(sources=len(sources)),
				self.assertRaisesRegex(ProvisioningError, "already a consumer"),
			):
				Provisioner(manifests=manifests, handlers={"memory": MemoryHandler()}, sources=sources)
		with self.assertRaisesRegex(ProvisioningError, "ExternalSource"):
			Provisioner(manifests=[], handlers={}, sources=[self.root])

	def test_required_clean_checkout_blocks_planning(self):
		source = self.load()
		strict = ExternalSource(source.name, source.root, source.groups, require_clean_git=True)
		provisioner = Provisioner(manifests=[], handlers={"memory": MemoryHandler()}, sources=[strict])
		with patch("frappe_provisioning.engine.provenance.shutil.which", return_value=None):
			with self.assertRaisesRegex(ProvisioningError, "revision is unknown"):
				provisioner.plan()

	def test_skipped_groups_are_reported(self):
		source = ExternalSource(
			"production",
			self.root,
			(
				SourceGroup("shared"),
				SourceGroup("consumer_app", ("consumer_app",), "skip", ("consumer_app",)),
			),
		)
		with patch("frappe_provisioning.engine.provenance.shutil.which", return_value=None):
			plan = Provisioner(manifests=[], handlers={"memory": MemoryHandler()}, sources=[source]).plan()
		self.assertEqual(len(plan.changes), 1)
		self.assertIn("    skipped consumer_app: missing consumer_app", format_plan(plan))
		listing = format_sources([source.describe({"vcs": None, "reason": "not_a_repository"}, files=True)])
		self.assertEqual(
			listing.splitlines()[1:],
			["    shared: 1 manifest(s)", "    consumer_app: skipped, missing consumer_app"],
		)


@skipIf(shutil.which("git") is None, "git is not installed")
class TestGitProvenance(SourceTestCase):
	def git(self, *arguments, cwd=None):
		environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
		environment.update(
			GIT_AUTHOR_NAME="Test",
			GIT_AUTHOR_EMAIL="test@example.invalid",
			GIT_COMMITTER_NAME="Test",
			GIT_COMMITTER_EMAIL="test@example.invalid",
		)
		subprocess.run(
			[
				"git",
				"-c",
				"init.defaultBranch=main",
				"-c",
				"commit.gpgsign=false",
				"-c",
				"tag.gpgsign=false",
				*arguments,
			],
			cwd=cwd or self.root,
			check=True,
			capture_output=True,
			env=environment,
		)

	def test_outside_a_repository(self):
		self.assertEqual(git_revision(self.root), {"vcs": None, "reason": "not_a_repository"})

	def test_commit_tags_and_uncommitted_changes_below_the_source(self):
		self.git("init")
		self.assertEqual(git_revision(self.root), {"vcs": "git", "commit": None, "tags": [], "dirty": True})
		self.git("add", ".")
		self.git("commit", "-m", "configuration")
		self.git("tag", "v1.0.0")
		revision = git_revision(self.root)
		self.assertRegex(revision["commit"], r"^[0-9a-f]{40}$")
		self.assertEqual((revision["tags"], revision["dirty"]), (["v1.0.0"], False))
		self.assertIsNone(clean_revision_error("production", revision))
		self.write("consumer_app/tasks/todo.json", manifest("todo", "reminder"))
		revision = git_revision(self.root)
		self.assertTrue(revision["dirty"])
		self.assertIn("uncommitted changes", clean_revision_error("production", revision))

	def test_changes_outside_the_source_directory_are_ignored(self):
		repository = Path(self.enterContext(TemporaryDirectory())).resolve()
		source = repository / "production"
		shutil.copytree(self.root, source)
		self.git("init", cwd=repository)
		self.git("add", ".", cwd=repository)
		self.git("commit", "-m", "configuration", cwd=repository)
		(repository / "README.md").write_text("notes")
		self.assertFalse(git_revision(source)["dirty"])

	def test_inherited_git_variables_do_not_redirect_reads(self):
		self.git("init")
		other = Path(self.enterContext(TemporaryDirectory()))
		with patch.dict(os.environ, {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}):
			self.assertEqual(git_revision(self.root)["vcs"], "git")

	def test_ignored_manifest_blocks_strict_plan_and_apply(self):
		self.descriptor["require_clean_git"] = True
		self.save()
		self.write(".gitignore", "shared/local.json\n")
		self.git("init")
		self.git("add", ".")
		self.git("commit", "-m", "configuration")
		self.write("shared/local.json", manifest("local"))
		provisioner = Provisioner(manifests=[], handlers={"memory": MemoryHandler()}, sources=[self.load()])
		for operation in (provisioner.plan, provisioner.apply):
			with self.subTest(operation=operation.__name__):
				with self.assertRaisesRegex(ProvisioningError, "uncommitted changes"):
					operation()
		self.assertEqual(provisioner.handlers["memory"].store, {})

	def test_ignored_descriptor_is_not_a_committed_source(self):
		self.write(".gitignore", "provisioning.json\n")
		self.git("init")
		self.git("add", ".")
		self.git("commit", "-m", "configuration")
		source = self.load()
		self.assertTrue(git_revision(source.root, files=source.revision_files())["dirty"])

	def test_ignored_link_target_is_checked_even_when_the_link_is_tracked(self):
		self.write(".gitignore", ".values/\n")
		target = self.write(".values/role.json", manifest("linked"))
		link = self.root / "shared" / "linked.json"
		try:
			link.symlink_to(os.path.relpath(target, link.parent))
		except (OSError, NotImplementedError):
			self.skipTest("symbolic links are not available")
		self.git("init")
		self.git("add", ".")
		self.git("commit", "-m", "configuration")
		source = self.load()
		self.assertTrue(git_revision(source.root, files=source.revision_files())["dirty"])

	def test_committed_source_allows_unrelated_ignored_files(self):
		self.write(".gitignore", "cache/\n")
		self.git("init")
		self.git("add", ".")
		self.git("commit", "-m", "configuration")
		self.write("cache/unrelated.json", "not a manifest")
		source = self.load()
		self.assertFalse(git_revision(source.root, files=source.revision_files())["dirty"])

	def test_tracking_uses_literal_paths(self):
		self.write(".gitignore", "shared/[[]local].json\n")
		self.write("shared/l.json", manifest("tracked"))
		self.git("init")
		self.git("add", ".")
		self.git("commit", "-m", "configuration")
		self.write("shared/[local].json", manifest("untracked"))
		source = self.load()
		self.assertTrue(git_revision(source.root, files=source.revision_files())["dirty"])


class TestConsumerSelection(SourceTestCase):
	def setUp(self):
		super().setUp()
		self.site = SimpleNamespace(
			conf={"provisioning_sources": [{"path": str(self.root)}]},
			get_installed_apps=lambda: list(INSTALLED),
			get_all_apps=lambda **kwargs: list(INSTALLED),
		)
		self.enterContext(patch.dict(sys.modules, {"frappe": self.site}))

	def test_app_selection_does_not_validate_unselected_groups(self):
		self.descriptor["groups"] = [{"path": "missing", "requires_apps": ["absent_app"]}]
		self.save()
		with patch("frappe_provisioning.engine.external.parse_group") as parse_group:
			apps, sources = select_consumers(("consumer_app",))
			parse_group.assert_not_called()
		self.assertEqual(apps, ["consumer_app"])
		self.assertEqual(sources, [])

	def test_source_selection_ignores_other_sources_group_errors(self):
		other = self.root / "other"
		self.write(
			"other/provisioning.json",
			json.dumps(
				{
					"format_version": 1,
					"name": "other_environment",
					"groups": [{"path": "missing", "requires_apps": ["absent_app"]}],
				}
			),
		)
		self.site.conf["provisioning_sources"].append({"path": str(other)})
		apps, sources = select_consumers(("production",))
		self.assertEqual(apps, [])
		self.assertEqual([source.name for source in sources], ["production"])
		with self.assertRaisesRegex(ProvisioningError, "does not exist"):
			select_consumers(("other_environment",))

	def test_selected_and_all_consumers_still_validate_app_requirements(self):
		self.descriptor["groups"] = [{"path": "shared", "requires_apps": ["absent_app"]}]
		self.save()
		for requested in [(), ("production",)]:
			with self.subTest(requested=requested):
				with self.assertRaisesRegex(ProvisioningError, "requires apps"):
					select_consumers(requested)

	def test_duplicate_names_remain_errors_for_app_only_selection(self):
		self.site.conf["provisioning_sources"] *= 2
		with self.assertRaisesRegex(ProvisioningError, "declares source 'production' twice"):
			select_consumers(("consumer_app",))

	def test_bench_names_remain_reserved_for_unselected_sources(self):
		self.site.get_all_apps = lambda **kwargs: [*INSTALLED, "production"]
		with self.assertRaisesRegex(ProvisioningError, "is an app name"):
			select_consumers(("consumer_app",))

	def test_unknown_selection_is_reported_without_loading_unselected_groups(self):
		self.descriptor["groups"] = [{"path": "missing"}]
		self.save()
		with self.assertRaisesRegex(ProvisioningError, "not installed or configured as sources: unknown"):
			select_consumers(("unknown",))

	def test_source_order_follows_configuration_not_selection(self):
		other = self.root / "other"
		self.write("other/shared/roles.json", manifest("other"))
		self.write(
			"other/provisioning.json",
			json.dumps({"format_version": 1, "name": "other_environment", "groups": [{"path": "shared"}]}),
		)
		self.site.conf["provisioning_sources"].append({"path": str(other)})
		sources = configured_sources(requested=("other_environment", "production"))
		self.assertEqual([source.name for source in sources], ["production", "other_environment"])

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.check_docs import validate


class TestDocumentationChecks(TestCase):
	def setUp(self):
		self.root = Path(self.enterContext(TemporaryDirectory()))
		(self.root / "docs/pt-br").mkdir(parents=True)
		for path in ("docs/index.md", "docs/pt-br/index.md"):
			(self.root / path).write_text("# Heading\n")
		(self.root / "README.md").write_text("# Readme\n\n[Guide](docs/index.md#heading)\n")

	def test_root_links_and_generated_changelog_are_validated(self):
		(self.root / "CHANGELOG.md").write_text("# Changelog\n")
		self.assertNotIn(self.root / "CHANGELOG.md", validate(self.root))
		(self.root / "CHANGELOG.md").write_text("[Broken](missing.md)\n")
		with self.assertRaisesRegex(ValueError, "missing local target"):
			validate(self.root)

	def test_missing_anchor_translation_and_conflict_fail(self):
		readme = self.root / "README.md"
		for content, message in (
			("[Guide](docs/index.md#missing)", "missing anchor"),
			("<<<<<<< conflict", "merge conflict"),
		):
			readme.write_text(content)
			with self.subTest(content=content), self.assertRaisesRegex(ValueError, message):
				validate(self.root)
		readme.write_text("# Readme\n")
		(self.root / "docs/pt-br/index.md").unlink()
		with self.assertRaisesRegex(ValueError, "translation coverage"):
			validate(self.root)

	def test_code_examples_are_not_treated_as_links(self):
		(self.root / "README.md").write_text("```python\n[example](not-a-file)\n```\n")
		validate(self.root)

	def test_titled_examples_preserve_following_heading_anchors(self):
		(self.root / "docs/index.md").write_text(
			'# Heading\n\n```python title="hooks.py"\n[example](not-a-file)\n```\n\n## After example\n'
		)
		(self.root / "README.md").write_text("[Guide](docs/index.md#after-example)\n")
		validate(self.root)

	def test_links_inside_cards_and_details_are_checked(self):
		for tag in ("div", "details"):
			with self.subTest(tag=tag):
				(self.root / "docs/index.md").write_text(
					f"<{tag} markdown>\n\n[Broken](missing.md)\n\n</{tag}>\n"
				)
				with self.assertRaisesRegex(ValueError, "missing local target"):
					validate(self.root)

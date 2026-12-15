from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.check_test_results import check


class TestNativeTestResults(TestCase):
	def test_missing_empty_failed_and_all_skipped_reports_fail(self):
		with TemporaryDirectory() as directory:
			path = Path(directory) / "results.xml"
			with self.assertRaises(FileNotFoundError):
				check(path)
			for text in (
				"<testsuites/>",
				'<testsuite tests="1"><testcase><error>native error</error></testcase></testsuite>',
				"<testsuite><testcase><failure/></testcase></testsuite>",
				'<testsuite failures="1"><testcase/></testsuite>',
				"<testsuite><testcase><skipped/></testcase></testsuite>",
			):
				path.write_text(text)
				with self.subTest(text=text), self.assertRaises(ValueError):
					check(path)
			path.write_text(
				'<testsuites><testsuite tests="1"><testcase name="native"/></testsuite></testsuites>'
			)
			check(path)

	def test_native_verifier_invalidates_server_evidence(self):
		from scripts.ci_plan import domains

		self.assertIn("server", domains("scripts/check_test_results.py"))

	def test_all_concatenated_frappe_categories_are_verified(self):
		with TemporaryDirectory() as directory:
			path = Path(directory) / "results.xml"
			ok = '<?xml version="1.0"?><testsuites><testsuite><testcase/></testsuite></testsuites>'
			path.write_text(ok + ok)
			check(path)
			path.write_text(
				ok + '<?xml version="1.0"?><testsuite><testcase><failure/></testcase></testsuite>'
			)
			with self.assertRaises(ValueError):
				check(path)

import contextlib
import functools
import http.server
import io
import json
import tempfile
import threading
import urllib.error
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from scripts.check_ci import successful_run
from scripts.check_package import source_version
from scripts.check_site import check_site


class TestPublicationGate(TestCase):
	def run_data(self, **changes):
		return {
			"id": 42,
			"head_sha": "abc",
			"head_branch": "main",
			"event": "push",
			"conclusion": "success",
			**changes,
		}

	def check(self, runs):
		response = io.BytesIO(json.dumps({"workflow_runs": runs}).encode())
		with patch("urllib.request.urlopen", return_value=response):
			return successful_run("owner/repo", "abc", "test-token")

	def test_exact_successful_main_run_is_required(self):
		self.assertEqual(self.check([self.run_data()])["id"], 42)

	def test_other_commits_branches_and_untrusted_events_are_rejected(self):
		for changes in (
			{"head_sha": "other"},
			{"head_branch": "feature"},
			{"event": "pull_request"},
			{"event": "schedule"},
			{"conclusion": "failure"},
		):
			with self.subTest(changes=changes), self.assertRaises(ValueError):
				self.check([self.run_data(**changes)])

	def test_package_version_uses_assignment_instead_of_importing_app(self):
		self.assertEqual(source_version('__version__ = "0.1.0"\nraise RuntimeError()'), "0.1.0")


class TestSiteVerification(TestCase):
	def setUp(self):
		self.directory = self.enterContext(tempfile.TemporaryDirectory())
		self.root = Path(self.directory)
		handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=self.directory)
		self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
		self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
		self.thread.start()
		self.url = f"http://127.0.0.1:{self.server.server_port}/"

	def tearDown(self):
		self.server.shutdown()
		self.server.server_close()
		self.thread.join()

	def test_html_css_script_and_image_are_checked(self):
		(self.root / "index.html").write_text(
			'<link href="style.css" rel="stylesheet"><script src="app.js"></script>'
		)
		(self.root / "style.css").write_text('body { background: url("icon.svg"); }')
		(self.root / "app.js").write_text("")
		(self.root / "icon.svg").write_text("<svg/>")
		output = io.StringIO()
		with contextlib.redirect_stdout(output):
			check_site(self.url)
		self.assertIn("Verified 4 pages and assets", output.getvalue())

	def test_missing_asset_fails_even_when_html_is_ok(self):
		(self.root / "index.html").write_text('<script src="missing.js"></script>')
		with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(urllib.error.HTTPError):
			check_site(self.url)

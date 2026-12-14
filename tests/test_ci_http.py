import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest import TestCase

from scripts.ci_evidence import GitHub, SafeRedirect


class TestCredentialRedirects(TestCase):
	def test_cross_origin_download_drops_credentials(self):
		received = []

		class Target(BaseHTTPRequestHandler):
			def do_GET(self):
				received.append(self.headers.get("Authorization"))
				self.send_response(200)
				self.end_headers()
				self.wfile.write(b"artifact")

			def log_message(self, *args):
				pass

		target = ThreadingHTTPServer(("127.0.0.1", 0), Target)

		class Redirect(Target):
			def do_GET(self):
				self.send_response(302)
				self.send_header("Location", f"http://localhost:{target.server_port}/artifact")
				self.end_headers()

		origin = ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
		servers = [origin, target]
		threads = [Thread(target=server.serve_forever, daemon=True) for server in servers]
		for thread in threads:
			thread.start()
		try:
			request = urllib.request.Request(
				f"http://127.0.0.1:{origin.server_port}/api", headers={"Authorization": "Bearer sentinel"}
			)
			with GitHub("owner/repo", "sentinel").opener.open(request, timeout=5) as response:
				self.assertEqual(response.read(), b"artifact")
			self.assertEqual(received, [None])
		finally:
			for server in servers:
				server.shutdown()
				server.server_close()
			for thread in threads:
				thread.join()

	def test_same_origin_keeps_credentials_and_downgrade_is_rejected(self):
		request = urllib.request.Request(
			"https://api.github.com/old", headers={"Authorization": "Bearer sentinel"}
		)
		redirected = SafeRedirect().redirect_request(
			request, None, 302, "Found", {}, "https://api.github.com/new"
		)
		self.assertEqual(redirected.get_header("Authorization"), "Bearer sentinel")
		with self.assertRaises(urllib.error.HTTPError) as rejected:
			SafeRedirect().redirect_request(request, None, 302, "Found", {}, "http://api.github.com/new")
		rejected.exception.close()

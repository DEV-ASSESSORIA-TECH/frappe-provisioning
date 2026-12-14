"""Check published HTML pages and their same-site assets over HTTP."""

import argparse
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from html.parser import HTMLParser


class Links(HTMLParser):
	def __init__(self):
		super().__init__()
		self.urls = []

	def handle_starttag(self, tag, attrs):
		values = dict(attrs)
		for name in ("src", "href", "poster"):
			if value := values.get(name):
				self.urls.append((value, tag == "a"))
		if value := values.get("srcset"):
			self.urls.extend((part.strip().split()[0], False) for part in value.split(",") if part.strip())


def check_site(base, attempts=1):
	base = base.rstrip("/") + "/"
	pending = deque([base])
	seen = set()
	while pending:
		url = pending.popleft()
		if url in seen:
			continue
		seen.add(url)
		if len(seen) > 1000:
			raise ValueError("site exceeds the 1000 URL verification limit")
		for attempt in range(attempts):
			try:
				with urllib.request.urlopen(url, timeout=30) as response:
					if response.status != 200:
						raise ValueError(f"{url}: HTTP {response.status}")
					body = response.read()
					content_type = response.headers.get_content_type()
				break
			except (urllib.error.URLError, TimeoutError) as error:
				if isinstance(error, urllib.error.HTTPError):
					error.close()
				if attempt + 1 == attempts:
					raise
				time.sleep(5)
		print(f"OK {url}")
		links = []
		if content_type == "text/html":
			parser = Links()
			parser.feed(body.decode("utf-8"))
			links = parser.urls
		elif content_type == "text/css":
			links = [
				(value, False)
				for value in re.findall(r"url\(\s*['\"]?([^)'\"]+)['\"]?\s*\)", body.decode("utf-8"))
			]
		for link, navigation in links:
			target = urllib.parse.urldefrag(urllib.parse.urljoin(url, link))[0]
			same_origin = urllib.parse.urlsplit(target)[:2] == urllib.parse.urlsplit(base)[:2]
			if same_origin and (not navigation or target.startswith(base)) and target not in seen:
				pending.append(target)
	if len(seen) < 2:
		raise ValueError("no referenced pages or assets were checked")
	print(f"Verified {len(seen)} pages and assets")


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("url")
	parser.add_argument("--retry", type=int, default=1)
	args = parser.parse_args()
	check_site(args.url, max(args.retry, 1))

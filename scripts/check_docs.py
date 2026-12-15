"""Check Markdown formatting, translations and repository-local links."""

import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


class References(HTMLParser):
	def __init__(self, html):
		super().__init__()
		self.links = []
		self.anchors = set()
		self.feed(html)

	def handle_starttag(self, tag, attributes):
		values = dict(attributes)
		if anchor := values.get("id"):
			self.anchors.add(anchor)
		for attribute in ("href", "src"):
			if link := values.get(attribute):
				self.links.append(link)


def validate(root):
	import markdown

	root = root.resolve()
	docs = root / "docs"
	english = {p.relative_to(docs) for p in docs.rglob("*.md") if "pt-br" not in p.relative_to(docs).parts}
	portuguese = {p.relative_to(docs / "pt-br") for p in (docs / "pt-br").rglob("*.md")}
	errors = []
	if english != portuguese:
		errors.append(
			f"translation coverage differs: missing={english - portuguese}, extra={portuguese - english}"
		)
	files = sorted([*root.glob("*.md"), *docs.rglob("*.md")])
	rendered = {}
	for path in files:
		content = path.read_text(encoding="utf-8")
		if any(line.startswith(("<<<<<<<", ">>>>>>>")) for line in content.splitlines()):
			errors.append(f"{path.relative_to(root)}: unresolved merge conflict")
		rendered[path.resolve()] = References(
			markdown.markdown(
				content, extensions=["pymdownx.superfences", "tables", "toc", "attr_list", "md_in_html"]
			)
		)
	for path, references in rendered.items():
		for link in references.links:
			parsed = urlsplit(link)
			if parsed.scheme or parsed.netloc or parsed.path.startswith("/"):
				continue
			target = (path.parent / unquote(parsed.path)).resolve() if parsed.path else path
			if target.is_dir():
				target /= "index.md"
			if not target.is_relative_to(root) or not target.is_file():
				errors.append(f"{path.relative_to(root)}: missing local target {link}")
			elif (
				parsed.fragment
				and target in rendered
				and unquote(parsed.fragment) not in rendered[target].anchors
			):
				errors.append(f"{path.relative_to(root)}: missing anchor {link}")
	if errors:
		raise ValueError("invalid documentation:\n" + "\n".join(errors))
	return [path for path in files if path.name != "CHANGELOG.md"]


def check(root):
	files = validate(root)
	subprocess.run([sys.executable, "-m", "mdformat", "--check", *(str(path) for path in files)], check=True)


if __name__ == "__main__":
	check(Path(__file__).resolve().parents[1])

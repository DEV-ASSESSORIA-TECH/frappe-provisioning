"""Publish a merged release PR at its exact, CI-verified commit."""

import argparse
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from scripts.check_ci import successful_run
from scripts.check_package import source_version


class GitHub:
	def __init__(self, repository, token):
		self.base = f"https://api.github.com/repos/{repository}"
		self.token = token

	def request(self, method, path, data=None, *, missing=False):
		request = urllib.request.Request(
			self.base + path,
			data=json.dumps(data).encode() if data is not None else None,
			method=method,
			headers={
				"Authorization": f"Bearer {self.token}",
				"Accept": "application/vnd.github+json",
				"X-GitHub-Api-Version": "2022-11-28",
				"Content-Type": "application/json",
			},
		)
		try:
			with urllib.request.urlopen(request, timeout=30) as response:
				return None if response.status == 204 else json.load(response)
		except urllib.error.HTTPError as error:
			code = error.code
			error.close()
			if missing and code == 404:
				return None
			raise


def release_pr(pulls, repository, sha):
	matches = [
		pr
		for pr in pulls
		if pr.get("merged_at")
		and pr.get("merge_commit_sha") == sha
		and pr.get("base", {}).get("ref") == "main"
		and pr.get("head", {}).get("ref") == "release-please--branches--main"
		and pr.get("head", {}).get("repo", {}).get("full_name") == repository
		and {label["name"] for label in pr.get("labels", [])}
		& {"autorelease: pending", "autorelease: tagged"}
	]
	if len(matches) > 1:
		raise ValueError("multiple release PRs resolve to this commit")
	return matches[0] if matches else None


def release_notes(changelog, version):
	pattern = rf"(?m)^##\s+\[?{re.escape(version)}(?:\]|\s|$)"
	match = re.search(pattern, changelog)
	if not match:
		raise ValueError(f"no changelog section for {version}")
	section = changelog[match.start() :]
	next_heading = re.search(r"(?m)^##\s+", section[match.end() - match.start() :])
	if next_heading:
		section = section[: match.end() - match.start() + next_heading.start()]
	return section.strip()


def tag_commit(api, ref):
	obj = ref["object"]
	for _ in range(10):
		if obj["type"] == "commit":
			return obj["sha"]
		if obj["type"] != "tag":
			break
		obj = api.request("GET", f"/git/tags/{obj['sha']}")["object"]
	raise ValueError("release tag does not resolve to a commit")


def ensure_tag(api, tag, sha):
	path = "/git/ref/tags/" + urllib.parse.quote(tag, safe="")
	ref = api.request("GET", path, missing=True)
	if ref is None:
		try:
			ref = api.request("POST", "/git/refs", {"ref": f"refs/tags/{tag}", "sha": sha})
		except urllib.error.HTTPError as error:
			if error.code != 422:
				raise
			ref = api.request("GET", path)
	if tag_commit(api, ref) != sha:
		raise ValueError(f"tag {tag} already points to another commit; refusing to move it")


def publish(repository, sha, token, ci_token, root, *, api=None, gate=successful_run):
	gate(repository, sha, ci_token)
	api = api or GitHub(repository, token)
	pulls = api.request("GET", f"/commits/{sha}/pulls?per_page=100")
	pr = release_pr(pulls, repository, sha)
	if pr is None:
		return None
	version = source_version((root / "frappe_provisioning/__init__.py").read_text())
	if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?", version):
		raise ValueError("unsupported release version")
	if json.loads((root / ".release-please-manifest.json").read_text()).get(".") != version:
		raise ValueError("source and release manifest versions differ")
	body = release_notes((root / "CHANGELOG.md").read_text(), version)
	tag = f"v{version}"
	ensure_tag(api, tag, sha)
	path = "/releases/tags/" + urllib.parse.quote(tag, safe="")
	release = api.request("GET", path, missing=True)
	if release is None:
		try:
			release = api.request(
				"POST",
				"/releases",
				{
					"tag_name": tag,
					"target_commitish": sha,
					"name": tag,
					"body": body,
					"draft": False,
					"prerelease": bool(re.search(r"(?:a|b|rc)\d+$", version)),
				},
			)
		except urllib.error.HTTPError as error:
			if error.code != 422:
				raise
			release = api.request("GET", path)
	if release.get("draft") or release.get("tag_name") != tag:
		raise ValueError("existing release is a draft or has an unexpected tag")
	if api.request("GET", "/labels/autorelease%3A%20tagged", missing=True) is None:
		api.request("POST", "/labels", {"name": "autorelease: tagged", "color": "ededed"})
	api.request("POST", f"/issues/{pr['number']}/labels", {"labels": ["autorelease: tagged"]})
	api.request("DELETE", f"/issues/{pr['number']}/labels/autorelease%3A%20pending", missing=True)
	return release


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("sha")
	args = parser.parse_args()
	result = publish(
		os.environ["GITHUB_REPOSITORY"],
		args.sha,
		os.environ["GH_TOKEN"],
		os.environ["CI_TOKEN"],
		Path(__file__).resolve().parents[1],
	)
	print(result["html_url"] if result else "No merged release PR at this verified commit")

	if output := os.environ.get("GITHUB_OUTPUT"):
		with open(output, "a", encoding="utf-8") as stream:
			stream.write(f"tag={result['tag_name'] if result else ''}\n")

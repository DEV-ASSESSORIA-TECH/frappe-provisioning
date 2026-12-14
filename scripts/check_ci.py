"""Require a successful CI run for an exact commit before publication."""

import argparse
import json
import os
import urllib.request
import zipfile
import zlib

from scripts.ci_evidence import GitHub, verify_origin


def successful_run(repository, sha, token):
	url = (
		f"https://api.github.com/repos/{repository}/actions/workflows/ci.yml/runs?head_sha={sha}&per_page=100"
	)
	request = urllib.request.Request(
		url,
		headers={
			"Authorization": f"Bearer {token}",
			"Accept": "application/vnd.github+json",
			"X-GitHub-Api-Version": "2022-11-28",
		},
	)
	with urllib.request.urlopen(request, timeout=30) as response:
		runs = json.load(response)["workflow_runs"]
	for run in runs:
		if (
			run["head_sha"] == sha
			and run["head_branch"] == "main"
			and run["event"] in ("push", "workflow_dispatch")
			and run["conclusion"] == "success"
		):
			return run
	raise ValueError(f"No successful main CI run for {sha}")


def documentation_run(repository, sha, token, *, run_id=None, api=None):
	api = api or GitHub(repository, token)
	_, hashes = api.content(sha)
	runs = (
		[api.get(f"/actions/runs/{run_id}")]
		if run_id
		else api.pages(f"/actions/workflows/ci.yml/runs?head_sha={sha}&status=completed", "workflow_runs")
	)
	for run in runs:
		if (
			run["head_sha"] != sha
			or run["head_branch"] != "main"
			or run["event"] not in {"push", "workflow_dispatch"}
		):
			continue
		try:
			record = api.evidence(run, group="docs")
			if record["sha"] != sha:
				continue
			origin = verify_origin(api, record["origins"]["docs"], "docs", hashes["docs"], running_run=run_id)
			return {**run, "docs_fingerprint": hashes["docs"], "docs_origin": origin}
		except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, RuntimeError, zlib.error):
			continue
	raise ValueError(f"No verified documentation validation for main commit {sha}")


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("sha")
	parser.add_argument("--group", choices=["docs"])
	args = parser.parse_args()
	gate = documentation_run if args.group == "docs" else successful_run
	run = gate(os.environ["GITHUB_REPOSITORY"], args.sha, os.environ["GH_TOKEN"])
	print(run["html_url"])
	if output := os.environ.get("GITHUB_OUTPUT"):
		with open(output, "a") as stream:
			stream.write(f"run_id={run['id']}\n")

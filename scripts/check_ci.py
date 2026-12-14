"""Require a successful CI run for an exact commit before publication."""

import argparse
import json
import os
import urllib.request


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


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("sha")
	args = parser.parse_args()
	run = successful_run(os.environ["GITHUB_REPOSITORY"], args.sha, os.environ["GH_TOKEN"])
	print(run["html_url"])
	if output := os.environ.get("GITHUB_OUTPUT"):
		with open(output, "a") as stream:
			stream.write(f"run_id={run['id']}\n")

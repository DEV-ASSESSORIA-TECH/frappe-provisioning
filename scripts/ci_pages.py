"""Publish changed documentation from trusted main content only."""

import argparse
import os
from pathlib import Path

from scripts.check_ci import documentation_run
from scripts.ci_evidence import GitHub


def publication_needed(api, sha, fingerprint):
	current = api.get("/git/ref/heads/main")["object"]["sha"]
	_, current_hashes = api.content(current)
	if current_hashes["docs"] != fingerprint:
		return False
	for page in range(1, 11):
		deployments = api.get(f"/deployments?environment=github-pages&per_page=100&page={page}")
		for deployment in deployments:
			statuses = api.get(f"/deployments/{deployment['id']}/statuses?per_page=100")
			if not statuses:
				continue
			if statuses[0]["state"] != "success":
				return True
			_, hashes = api.content(deployment["sha"])
			return hashes["docs"] != fingerprint
		if len(deployments) < 100:
			return True
	raise ValueError("deployment history exceeds verification limit")


def prepare(api, sha, *, run_id=None):
	run = documentation_run(api.repository, sha, api.token, run_id=run_id, api=api)
	fingerprint = run["docs_fingerprint"]
	publish = publication_needed(api, sha, fingerprint)
	origin = run["docs_origin"]
	source = api.get(f"/actions/runs/{origin['run_id']}")
	artifact_run = ""
	if publish and source["event"] in {"push", "workflow_dispatch"} and source["head_branch"] == "main":
		artifacts = api.pages(f"/actions/runs/{source['id']}/artifacts", "artifacts")
		if any(a["name"] == "documentation-site" and not a["expired"] for a in artifacts):
			artifact_run = str(source["id"])
	return {
		"publish": str(publish).lower(),
		"source_sha": sha,
		"artifact_run": artifact_run,
		"docs_fingerprint": fingerprint,
	}


def guard(api, sha):
	current = api.get("/git/ref/heads/main")["object"]["sha"]
	_, expected = api.content(sha)
	_, actual = api.content(current)
	if actual["docs"] != expected["docs"]:
		raise ValueError("newer main documentation supersedes this deployment")


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("sha")
	parser.add_argument("--guard", action="store_true")
	parser.add_argument("--run-id", type=int)
	args = parser.parse_args()
	api = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"])
	if args.guard:
		guard(api, args.sha)
	else:
		values = prepare(api, args.sha, run_id=args.run_id)
		print(values)
		with Path(os.environ["GITHUB_OUTPUT"]).open("a") as stream:
			stream.writelines(f"{key}={value}\n" for key, value in values.items())

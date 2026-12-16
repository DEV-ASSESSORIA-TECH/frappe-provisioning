"""Local Git provenance of a source directory: no network, no hooks, no repository changes."""

import os
import shutil
import subprocess
from pathlib import Path

GIT_TIMEOUT = 10


def git(root: Path, *arguments):
	# Inherited GIT_* variables could point Git at another repository or configuration.
	environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
	environment.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", LC_ALL="C")
	return subprocess.run(
		["git", "-c", "core.fsmonitor=false", "-C", str(root), *arguments],
		capture_output=True,
		text=True,
		timeout=GIT_TIMEOUT,
		env=environment,
		stdin=subprocess.DEVNULL,
		check=False,
	)


def unavailable(reason):
	return {"vcs": None, "reason": reason}


def git_revision(root, *, files=()) -> dict:
	"""Describe the checkout containing `root`: commit, tags at HEAD and uncommitted changes below it.

	Returns `{"vcs": None, "reason": ...}` when the revision cannot be read; never raises for Git.
	"""
	if shutil.which("git") is None:
		return unavailable("git_unavailable")
	try:
		inside = git(root, "rev-parse", "--is-inside-work-tree")
		if inside.returncode != 0 or inside.stdout.strip() != "true":
			untrusted = "dubious ownership" in inside.stderr or "safe.directory" in inside.stderr
			return unavailable("untrusted_repository" if untrusted else "not_a_repository")
		head = git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
		commit = head.stdout.strip() if head.returncode == 0 and head.stdout.strip() else None
		tags = []
		if commit is not None:
			listed = git(root, "tag", "--points-at", "HEAD")
			if listed.returncode != 0:
				return unavailable("git_failed")
			tags = sorted(listed.stdout.split())
		status = git(root, "status", "--porcelain", "--untracked-files=normal", "--", ".")
		if status.returncode != 0:
			return unavailable("git_failed")
		dirty = bool(status.stdout.strip())
		if files and not dirty:
			tracked = git(root, "ls-files", "--error-unmatch", "--", *(f":(literal){file}" for file in files))
			if tracked.returncode not in (0, 1):
				return unavailable("git_failed")
			dirty = tracked.returncode == 1
	except (OSError, subprocess.SubprocessError):
		return unavailable("git_failed")
	return {"vcs": "git", "commit": commit, "tags": tags, "dirty": dirty}


def clean_revision_error(name, revision):
	"""Return why a source that requires a clean Git checkout cannot be used, or None."""
	if revision.get("vcs") != "git":
		return f"source '{name}' requires a clean Git checkout, but its revision is unknown ({revision['reason']})"
	if revision["commit"] is None:
		return f"source '{name}' requires a clean Git checkout, but it has no commit"
	if revision["dirty"]:
		return f"source '{name}' requires a clean Git checkout, but it has uncommitted changes"
	return None

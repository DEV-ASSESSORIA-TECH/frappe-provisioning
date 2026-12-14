# Automation

## CI

`CI` runs for pull requests, pushes to `main`, manual dispatches and weekly upstream checks.

- Linters: pre-commit and Ruff.
- Unit: standalone engine tests on Python 3.11 and 3.14.
- Server: all test categories and JUnit reports on disposable Bench/site on both [compatibility baselines](compatibility.md#ci-baselines).
- Package: wheel/sdist build, Twine validation and package content/version checks.
- Documentation: manual translation coverage and strict Zensical builds, including internal links and anchors in both languages.
- Required checks: fails if any preceding validation fails, is cancelled or is skipped.

CI database containers use an isolated test network without TLS; the runner's MariaDB client disables TLS for these disposable databases. JUnit reports use absolute Bench log paths because Frappe changes the working directory. Server failures preserve logs for seven days. Scheduled runs follow upstream branches; other runs use pinned Frappe tags. Actions are pinned to commit SHAs.

Dependabot opens weekly Actions and Python dependency PRs. Patch/minor updates are grouped; major updates remain separate. It does not update the Frappe tags installed by Bench.

## Documentation

Navigation groups pages under User guide and Development without changing page URLs. The header offers system, light and dark themes. Both configurations use native Zensical navigation, palette and Mermaid SVG support.

`docs/` is the canonical English source; `docs/pt-br/` contains its manual Brazilian Portuguese translation. The header language selector links to English at the existing site root and Portuguese at `/pt-br/`. Documentation dependencies are in `requirements/docs.txt`.

```bash
python -m pip install -r requirements/docs.txt
zensical serve
zensical build --clean --strict
zensical build --config-file zensical.pt-br.toml --clean --strict
```

The English configuration excludes `docs/pt-br/`. The Portuguese configuration uses that directory as its source and writes to `site/pt-br/`. Build English before Portuguese to assemble the complete `site/` artifact. Preview Portuguese with `zensical serve --config-file zensical.pt-br.toml`.

The Pages workflow downloads the documentation artifact from successful CI for the exact current `main` commit. It publishes to [GitHub Pages](https://dev-assessoria-tech.github.io/frappe-provisioning/) and checks published HTML, linked pages, stylesheets, scripts and other same-site assets over HTTP.

Artifact preparation and publication run in separate jobs; only publication has Pages write and OIDC permissions. This follows the multi-job Pages pattern and avoids the immediate artifact lookup affected by [deploy-pages issue 451](https://github.com/actions/deploy-pages/issues/451).

Manual dispatch requires a successful main CI run whose artifact is still available. An expired artifact requires rerunning CI.

## Releases

Release-please manages a release PR using Conventional Commits, the release manifest and Python package version. The maintainer merges this PR after required checks pass. Release-please only manages the PR; a separate publisher verifies its merge commit against successful main CI and creates the tag and GitHub Release at that exact SHA. Advancing main cannot change the published commit. Existing tags must match that SHA and are never moved.

The manifest starts at `0.0.1`. Pre-1.0 features increment the minor version, including the initial `0.1.0` feature release. Release-please updates `frappe_provisioning/__init__.py` and the changelog; Flit reads the version dynamically.

A published release triggers package builds from the tag. Publication requires successful main CI for that exact commit, matching tag/package versions, and validated wheel/sdist contents. Reruns replace the same named assets rather than creating another release.

Use the Release workflow's manual `tag` input to rebuild an existing release's assets. Leave it empty to update the release PR. Release publication does not upload to PyPI.

## Repository configuration

Activation requires:

1. Pages source: **GitHub Actions**.
1. A GitHub App installed only on this repository, with **Contents: read/write** and **Pull requests: read/write**. It needs no Actions write permission.
1. Repository variable `RELEASE_APP_ID` and secret `RELEASE_APP_PRIVATE_KEY`.
1. A main branch rule requiring **Required checks** with up-to-date validation. Administrators retain bypass for the maintainer's direct-main workflow; release PRs use manual merge.
1. Actions enabled, including the actions referenced by the workflows.

The release App allows its PR and release events to trigger workflows. Missing App configuration fails with an explicit message. CI does not receive App credentials.

Deployment and App activation status are tracked in the [roadmap](roadmap.md#compatibility-and-infrastructure). Secrets never belong in manifests, logs or source control.

Content classification selects code and documentation jobs independently. The required aggregate checks every selected job. Manual `force_full` and scheduled runs execute every group. Markdown formatting, translation coverage and strict builds validate documentation.

Validation evidence is stored in Actions artifacts. Reuse checks immutable Git content, workflow identity, original run attempts and successful jobs through the GitHub API. Results expire seven days after the original job; reuse never renews them. Missing or unverifiable evidence runs fresh checks. Scheduled upstream runs bypass reuse and cannot serve as pinned-baseline evidence.

Pages requires verified documentation jobs for the exact main commit, even when other CI groups fail. Deployment compares the documentation fingerprint with the last successful deployment and rejects superseded main content. Only artifacts built on main are reused; PR-only validation causes a fresh build from main without repeating lint. Releases retain successful exact-main CI approval and rebuild packages at the tag.

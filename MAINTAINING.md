# Maintaining

## CI

`CI` handles pull requests, main pushes, manual dispatches and weekly upstream checks. A lightweight planner and the stable `Required checks` aggregate run for every event; expensive jobs are conditional.

| Group         | Checks                                                                                                            |
| ------------- | ----------------------------------------------------------------------------------------------------------------- |
| Linters       | Pre-commit and Ruff                                                                                               |
| Unit          | Pure engine tests on Python 3.11 and 3.14                                                                         |
| Server        | Wheel-only embedded consumer, installed-app suite and CLI on both [baselines](docs/compatibility.md#ci-baselines) |
| Automation    | Standalone script and public API tests                                                                            |
| Package       | Wheel/sdist build, metadata, contents and versions                                                                |
| Documentation | Markdown formatting, translation coverage and strict English/pt-BR builds with link and anchor checks             |

### Selection and identity

The planner records the Git tree actually checked out and fingerprints each group's paths, modes and blobs, including its tools and shared workflow configuration. PR classification uses the complete diff against the merge-base; pushes use the previous/current interval. PR validation uses the tested merge result rather than assuming the PR head equals the final merge.

Documentation-only changes reuse equivalent code checks. Code-only changes reuse equivalent documentation checks and do not publish an unchanged site. Unknown paths and shared CI policy changes invalidate every group. Version changes invalidate package/code groups; README belongs to documentation during normal validation. Release packages always rebuild with the current README.

Unavailable diff bases force fresh validation of all groups instead of failing planning. Python files under documentation and its tests invalidate Python lint as well as documentation checks; prose-only edits do not invalidate server tests.

### Verified reuse

Actions artifacts contain the plan and validation evidence: repository, tested commit/tree, fingerprints, original run attempts and originating jobs. GitHub API verification checks immutable Git inputs, workflow identity and every required successful matrix job. Reuse is allowed across commits, PRs, squash/rebase merges and forks when inputs match.

Results expire seven days after the original job. Reuse does not renew timestamps or treat skipped jobs as executed. Missing, expired or unverifiable evidence schedules fresh checks; the first run establishes the baseline. Failed jobs never authorize reuse. A successful documentation job remains usable when another group fails.

`Required checks` accepts executed successes or verified origins and rejects unsupported skips. The workflow summary explains decisions and links their origins. A small planning/approval run remains necessary even when no tests need repeating.

Weekly runs follow upstream branches, bypass reuse and do not serve as pinned-baseline evidence. Manual `force_full` runs every group without reuse. Dependabot handles declared Actions and Python dependencies; it does not update pinned Frappe baselines.

Reuse authenticates the checkout through the small log of a dedicated job that executes no repository code. An artifact claiming a different merge SHA or tree is rejected even if its parent commit matches the PR head.

Artifact and log redirects strip credentials when changing origin. HTTPS downloads cannot downgrade to HTTP.

Evidence records each matrix job ID and its executed attempt. Partial reruns retain successful jobs from earlier attempts without renewing their timestamps; newer failed executions supersede older successes.

Evidence lookup uses artifact names containing the group fingerprint, with at most three candidates per group. A lookup has a 30-second, 40-request budget; unavailable evidence runs fresh checks and reports the fallback reason.

Contract tests exercise indexed lookup, per-job attempts, rejected stale failures and early documentation publication through the real evidence parser with a simulated REST transport and immutable Git inputs.

A job with a stale `in_progress` status is accepted only when GitHub reports success, ordered completion timestamps, every step completed and a successful `Complete job` step. An actually running or unsuccessful job remains invalid.

## Documentation

English pages live in `docs/`; manual Portuguese translations mirror them in `docs/pt-br/`. Both navigation files preserve existing URLs. Build English before Portuguese to assemble `site/` and `site/pt-br/`.

```bash
python -m pip install -r requirements/docs.txt
python -m scripts.check_docs
zensical build --clean --strict
zensical build --config-file zensical.pt-br.toml --clean --strict
```

Pages starts from a main-only dispatch after documentation approval, without waiting for server jobs or the complete CI workflow. It requires verified checks for the approved main source commit. It compares the site fingerprint with the last successful deployment and publishes only changes. Artifacts built on main may be reused; PR-only validation causes a trusted main build without repeating lint. Expired artifacts also require rebuilding.

Preparation and deployment use separate jobs; only deployment receives Pages write and OIDC permissions. A final guard rejects documentation superseded on main. Publication checks HTML, linked pages, stylesheets, scripts and same-site assets over HTTP.

Generated `CHANGELOG.md` is checked for local links and merge conflicts, but excluded from Markdown formatting because release-please owns its format. Repository-root Markdown links and translation coverage are checked alongside the documentation pages.

Only the latest deployment status establishes success; failed or inactive deployments require a new publication even when their history contains success. The preparation job requests Deployments read permission, including for private repositories.

A code-only advance of main does not discard an approved documentation publication when its fingerprint still matches. Dispatch failures report a warning and can be retried manually; publication failures remain visible in the separate Pages workflow and do not change code-validation results.

Manual publication accepts `source_sha` and `validation_run_id` to retry an approved source. An empty source selects current main.

## Releases

Release-please maintains a release PR from Conventional Commits, the release manifest and Python version. The maintainer merges it after required checks. The publisher verifies that exact main commit and creates its tag and GitHub Release; tags pointing elsewhere are never moved.

Exact-commit main approval may incorporate content-equivalent validated PR jobs. Release assets are rebuilt from the tag and checked for version and package contents. Tag creation, package verification and PyPI upload run as dependent jobs in one workflow execution, using the same verified distributions. A merged release PR and successful CI on its final main commit trigger this sequence without a manual dispatch. A manual existing `tag` rebuilds its assets; an empty tag updates the release PR. Reruns replace same-named assets.

Flit reads the version from `frappe_provisioning/__init__.py`. Before 1.0, features increment the minor version. Release-please updates the version, release manifest and changelog.

## PyPI distribution

PyPI distribution is optional and disabled for automatic releases unless `PYPI_PUBLISH_ENABLED=true` is set in repository variables. The project name is `frappe-provisioning` (`frappe_provisioning` is the equivalent normalized package name). Frappe remains installed and managed by Bench, not as a PyPI runtime dependency.

The release assets job builds once from the exact CI-approved tag, checks version/metadata/content, uploads to GitHub and stores those same distributions as an Actions artifact. A separate publisher downloads only that artifact: it has no checkout or build step and is the only release job with `id-token: write`. The official PyPA action uses OIDC and produces attestations; no PyPI password or long-lived token is configured.

### Registry setup

1. Create/verify the maintainer's PyPI account and configure two-factor authentication. Personal or organization ownership does not change the GitHub publisher identity. An existing personal project can be transferred to an approved organization using PyPI's project controls.
1. Create a GitHub environment named `pypi`, with deployment branch/tag rules for trusted main releases. The release PR is the human approval gate; no additional environment reviewer is required. Create `testpypi` separately if testing that registry.
1. In PyPI account Publishing, add a pending publisher for a project that does not exist, or configure Publishing on the existing project:

| Field             | Value                 |
| ----------------- | --------------------- |
| Project name      | `frappe-provisioning` |
| GitHub owner      | `DEV-ASSESSORIA-TECH` |
| Repository        | `frappe-provisioning` |
| Workflow filename | `release.yml`         |
| Environment       | `pypi`                |

TestPyPI has its own account/project/publisher configuration at `test.pypi.org`; use the `testpypi` environment there. A pending publisher does not reserve the name. See [creating a publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) and [organization project transfer](https://docs.pypi.org/organization-accounts/actions/project-actions/#transfer-a-project).

### Publish verified distributions

Use a release tag that contains this publishing configuration; existing tags are not rewritten. Merging a release PR triggers production publication after successful CI on the final main commit; no routine manual dispatch is required.

For a manual run, choose **Release**, branch **main**, an existing tag and `publish_to=testpypi` or `pypi`. Default `none` rebuilds GitHub assets without publishing to a registry. The selected environment must permit the trusted main workflow. TestPyPI must never be used as a fallback upload destination for a failed production publish.

After configuring the production publisher, set `PYPI_PUBLISH_ENABLED=true` to publish subsequent merged release PRs automatically after final main CI approval through the `pypi` environment. Existing versions are immutable: a repeated registry upload fails instead of silently replacing or skipping files. Inspect the existing distribution and publish another version if a change is needed.

After a version exists on the selected registry, verify installation in a disposable compatible Bench environment using that exact version and the embedded consumer checks. Installing the package alone does not register the coordinating app or run provisioning.

## Repository configuration

1. Pages source: **GitHub Actions**.
1. Release GitHub App restricted to this repository, with Contents and Pull requests read/write.
1. `RELEASE_APP_ID` variable and `RELEASE_APP_PRIVATE_KEY` secret.
1. Main branch protection requiring **Required checks** with up-to-date validation.
1. Actions enabled. Workflow actions remain pinned by commit SHA.

Validation jobs use read-only Contents/Actions access. A main-only job with Actions write permission dispatches Pages; it executes no repository code. PR code and artifacts are never executed in privileged publication jobs. GitHub workflow behavior is verified through Actions runs in addition to local tests.

## Documentation appearance

Both language configurations use the approved symbol for the header and favicon. The shared stylesheet lives in `docs/assets/stylesheets/brand.css`; Portuguese pages load it from the English site assets. Navigation uses expanded native groups with nested indentation.

# Repository automation

This page summarizes this repository's checks and publications. To automate provisioning in your own app, see [CI/CD Integration](ci-cd-integration.md).

## CI

Pull requests and main pushes run a lightweight change classifier and a final **Required checks** gate. Code checks cover lint, unit tests, packages and Frappe v15/v16 integration; documentation checks cover formatting, translations, links and both language builds.

Only affected groups run. Equivalent content can reuse successful checks verified through the GitHub API for up to seven days; missing or unverifiable evidence runs fresh checks. Weekly checks and manual `force_full` runs validate every group.

CI also verifies the JUnit report: errors, failures, a missing report or no executed cases fail even when the native command returns exit code 0.

### Upgrade check

The **Upgrade** job provisions a site with the last published version, migrates it to the new one, and compares the provisioned documents, custom fields, ownership and history. The new version must also find nothing to write. It runs on the release pull request, on pull requests that change the check, weekly and on manual runs. A main push does not repeat it, so wait for its approval before merging a release.

### Test coverage

The Frappe v15 and v16 jobs and the tests that run without Frappe measure the coverage of the Python code, and the **Coverage** job reports it to [Codecov](https://codecov.io/gh/DEV-ASSESSORIA-TECH/frappe-provisioning), which shows it in a pull request comment. It is informative and never fails the CI. Reused tests contribute the coverage of the run that executed them, so a main push reports it even when no test runs again. Weekly runs do not report it.

Uploads use no token: the repository is public and the organization does not require one. The settings are shared by the organization's repositories and live in Codecov (Settings → Global YAML), not in a `codecov.yml`.

## Releases and PyPI

Conventional Commits feed an automated release PR with the version and changelog. Merging that PR triggers CI on the final main commit, followed by one release workflow: tag and GitHub Release creation, package build and verification, then PyPI publication. Every main push updates the release PR, so its upgrade check covers the current code. Apart from that check, the release PR skips every validation group when it changes only the changelog, the release manifest version and the `__version__` assignment; any other change validates as usual. The final main commit validates the package before Release can publish; unit and server tests run again only when no equivalent validation from the last seven days exists, since the version assignment does not affect them.

GitHub and PyPI receive the same verified wheel and source distribution. PyPI uses Trusted Publishing, without a stored API token. An unsuccessful check blocks publication; existing tags are never moved. Manual dispatch supports recovery of an existing release.

## Documentation

Documentation approval triggers the site publication independently of server tests. An unchanged site is not redeployed, and an older build cannot replace newer documentation. Publication verifies pages and referenced assets over HTTP.

English and Portuguese sources are maintained together. Existing page URLs remain stable.

## Follow execution

See [GitHub Actions](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/actions) for check results and publication logs, and [Releases](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/releases) for published versions and packages.

Documentation publication accepts verified checks reused from a PR even when the build job is skipped. It still requires successful documentation approval on main and does not dispatch after cancellation.

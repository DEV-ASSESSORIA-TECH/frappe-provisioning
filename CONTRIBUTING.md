# Contributing

This page is the single source of the project's conventions.

## Report a problem or suggest an improvement

Use the [issue chooser](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/issues/new/choose) for bug reports and feature requests. Search existing issues and the [documentation](https://dev-assessoria-tech.github.io/frappe-provisioning/) first. General questions can use a blank issue.

Include the affected versions, adoption mode and a minimal reproduction when reporting a bug. Remove credentials, personal data and private site information from logs and examples. Security vulnerabilities follow [SECURITY.md](SECURITY.md), not public issues.

## Submit a pull request

1. Fork the repository and create a focused branch from the current `main`.
1. Make the change, add relevant tests and update English/Portuguese documentation when public behavior changes.
1. Run the [relevant checks](#standalone-checks) and record their results.
1. Open a PR against `main` with a Conventional Commit title. Complete the PR template and link a related issue when applicable.

Small fixes can go straight to a PR. An issue is useful for discussing the scope of larger behavior changes before implementation.

## Development setup

```bash
bench get-app https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
cd apps/frappe_provisioning
pre-commit install
```

## Scope

- The app depends on Frappe only. It never imports, references or assumes any other app.
- Code, tests, documentation and examples contain no business domain, product or country specific rules.
- Examples and tests use Frappe core DocTypes (`ToDo`, `Note`, `User`, ...).
- Anything specific to a consumer app lives in that app, registered through hooks or explicit API inputs.

## Language

English is used for code, comments, docstrings, canonical documentation, commit messages, file and directory names. User-facing strings are written in English inside `_()`.

`docs/pt-br/` contains a manually maintained Brazilian Portuguese translation. Translate prose and navigation; preserve identifiers, commands and code examples.

## Naming

Follow Frappe conventions:

- DocTypes: Title Case, singular (`Provisioning Run`).
- Fields, Python modules, functions and variables: `snake_case`.
- Classes: `PascalCase`.
- Documentation files: lowercase with hyphens (`manifest-format.md`), except the standard root files (`README.md`, `CONTRIBUTING.md`, ...).

Use the terms in [concepts](docs/concepts.md). Add a term there before using it in code.

## Code style

Enforced by pre-commit:

- Python: ruff and ruff-format, tab indentation, line length 110.
- JSON (DocType schemas): one-space indentation, as written by Frappe.

## Tests

- Pure tests extend `unittest.TestCase`; integration tests import the shared base from `frappe_provisioning.tests.integration`.
- Every Python behaviour change comes with a test.
- Run them with:

```bash
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app frappe_provisioning --test-category all
```

On Frappe v16, `--test-category all` explicitly selects all test categories. Omit that option on v15.

## Git

- Maintainer commits go directly to `main`.
- External contributions arrive as pull requests against `main`.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): description`.
  - Types: `feat`, `fix`, `docs`, `refactor`, `perf`, `test`, `chore`, `ci`.
  - Scope: the area changed (`engine`, `handlers`, `docs`, ...). Optional.

### Branch names

Working branches use `type/short-english-description`: one slash, lowercase English and hyphen-separated words describing the intended change.

| Prefix      | Purpose                         | Example                       |
| ----------- | ------------------------------- | ----------------------------- |
| `feat/`     | Functionality                   | `feat/export-manifests`       |
| `fix/`      | Bug fix, including urgent fixes | `fix/schema-read-permissions` |
| `docs/`     | Documentation                   | `docs/improve-quick-start`    |
| `refactor/` | Code restructuring              | `refactor/manifest-loading`   |
| `perf/`     | Performance                     | `perf/reduce-planner-memory`  |
| `test/`     | Tests                           | `test/embedded-permissions`   |
| `ci/`       | Automation                      | `ci/selective-validation`     |
| `chore/`    | Maintenance                     | `chore/update-dependencies`   |

Use `fix/` for urgent corrections; there is no separate `hotfix/` workflow. Prefixes identify the change type, never its author or tool. AI, assistant and IDE prefixes such as `codex/`, `claude/` and `cursor/` are prohibited.

This convention applies to working branches. The default `main` branch and release-please's generated release branches retain their established names.

## Documentation

Documentation describes the project as it is now.

- Present tense. No dates, no history, no plans: no "today", "we added", "new", "now", "previously", "will".
- History lives in `git log` only.
- A feature that does not exist appears only in [roadmap](docs/roadmap.md). The roadmap lists every feature with its status, updated in the same commit that implements or changes it. A feature becomes Done only after the maintainer confirms it.
- Documentation changes in the same commit as the behaviour it describes. What is no longer true is deleted, not marked obsolete.
- Each fact lives in one place. Elsewhere, link to it.
- Short: lists, tables and examples over paragraphs.
- English pages stay in `docs/`; matching manual translations stay in `docs/pt-br/` with the same relative paths.
- Update the Portuguese translation in the same commit as its English source. CI checks page coverage and builds both languages with strict link validation.

## Standalone checks

```bash
python -m unittest discover -s tests
python -m unittest frappe_provisioning.tests.test_engine frappe_provisioning.tests.test_dependencies frappe_provisioning.tests.test_comparison frappe_provisioning.tests.test_child_tables
python -m pip install -r requirements/ci.txt
python -m unittest discover -s tests/schemas
pre-commit run --all-files
python -m build
python -m twine check dist/*
python scripts/check_package.py
```

Integration tests require a disposable site. They create records and schema and can commit during cleanup. Never run them on an operational site.

See [compatibility](docs/compatibility.md) and [automation](docs/automation.md) for CI, documentation and releases.

Server CI first installs the built wheel and a disposable consumer fixture on a fresh site, without registering the Provisioning app in the Bench or site. It checks hook selection, documents, Singles, child-table strategies, permissions and idempotence. The ordinary installed-app suite and CLI run afterwards on a separate disposable site. Never run `scripts/check_embedded.py` on an operational site.

The schema suite covers read-only metadata projection, explicit and transitive dependencies, new scalar and table fields, Singles, policy preservation, permission levels and DDL defaults. The wheel-only consumer fixture also provisions a Custom Field before each dependent parent or Single. Test cleanup removes orphaned columns with the native `delete_fields` API, confined to disposable fixture DocTypes.

Safety integration tests force a real MariaDB conversion failure using an orphaned Data column containing nonnumeric data, then attempt an Int Custom Field after a document write. They verify persisted metadata/data after CLI rollback, the unchanged physical column, retained execution state and truthful diagnostics. Native save side effects also verify final validate rollback and managed-instability commit. Wheel-only validation repeats the failed-DDL scenario through the embedded API without registering the Provisioning app. These tests must run only on disposable sites.

Automation acceptance tests use independent MariaDB connections/processes to check contention, bounded waits, nested ownership, release after exceptions/connection termination, database isolation and retention through commit and real DDL. Both the app suite and wheel-only consumer exercise export, explicit lock, apply, JSON reports and convergence. JSON Schema validation runs separately with the development-only validator from `requirements/ci.txt`; the engine never resolves remote schemas. Run these checks only on disposable sites.

Ownership integration tests use isolated state transactions and explicit transaction callbacks. They cover all native types, administrative adoption, conflicting consumers, independent-process reservation races and uncertainty after a real failed DDL conversion. Wheel-only checks use a durable external test backend. Tests clean only their own fixture records and claims; operational sites must never run them.

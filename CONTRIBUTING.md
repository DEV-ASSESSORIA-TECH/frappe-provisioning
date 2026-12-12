# Contributing

This file is the single source of the project's conventions.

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
- Anything specific to a consumer app lives in that app, registered through hooks.

## Language

English everywhere: code, comments, docstrings, documentation, commit messages, file and directory names. User-facing strings are written in English inside `_()`.

## Naming

Follow Frappe conventions:

- DocTypes: Title Case, singular (`Provisioning Run`).
- Fields, Python modules, functions and variables: `snake_case`.
- Classes: `PascalCase`.
- Documentation files: lowercase with hyphens (`manifest-format.md`), except the standard root files (`README.md`, `CONTRIBUTING.md`, ...).

Use the terms in [docs/concepts.md](docs/concepts.md). Add a term there before using it in code.

## Code style

Enforced by pre-commit:

- Python: ruff and ruff-format, tab indentation, line length 110.
- JSON (DocType schemas): one-space indentation, as written by Frappe.

## Tests

- Server tests extend `frappe.tests.IntegrationTestCase`.
- Every Python behaviour change comes with a test.
- Run them with:

```bash
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app frappe_provisioning
```

## Git

- Commits go directly to `main`.
- External contributions arrive as pull requests against `main`.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): description`.
  - Types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`.
  - Scope: the area changed (`engine`, `handlers`, `docs`, ...). Optional.

## Documentation

Documentation describes the project as it is now.

- Present tense. No dates, no history, no plans: no "today", "we added", "new", "now", "previously", "will".
- History lives in `git log` only.
- A feature that does not exist appears only in [docs/roadmap.md](docs/roadmap.md). The roadmap lists every feature with its status, updated in the same commit that implements or changes it. A feature becomes Done only after the maintainer confirms it.
- Documentation changes in the same commit as the behaviour it describes. What is no longer true is deleted, not marked obsolete.
- Each fact lives in one place. Elsewhere, link to it.
- Short: lists, tables and examples over paragraphs.

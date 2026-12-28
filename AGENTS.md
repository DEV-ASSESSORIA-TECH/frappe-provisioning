# Frappe Provisioning Agent Guide

Frappe Provisioning is a Python library with an optional Frappe app for declarative configuration provisioning. Consumer apps use hooks or explicit manifest sources; the same engine plans and applies them. See the status in [README.md](README.md).

Conventions are in [CONTRIBUTING.md](CONTRIBUTING.md). Terms are in [docs/concepts.md](docs/concepts.md). Follow both.

## Repository map

- `frappe_provisioning/api.py`: public embedded API; caller-owned context and transactions.

- `frappe_provisioning/hooks.py`: app hooks; registers the shipped handlers.

- `frappe_provisioning/commands.py`: bench commands.

- `frappe_provisioning/engine/`: manifests, handler registry, policies, planner and executor. See `docs/architecture.md`.

- `frappe_provisioning/handlers/`: shipped handlers, registered in `hooks.py`. See `docs/resource-types.md`.

- `frappe_provisioning/provisioning/`: the app's single Frappe module.

- `frappe_provisioning/tests/`: tests; `utils.py` has `MemoryHandler`, a handler without database access. Tests that create custom fields delete them and commit in `tearDown`, because the schema change already committed.

- `frappe_provisioning/patches.txt`: data migrations, run on `bench migrate`.

- `docs/concepts.md`: terms and how they relate.

- `docs/architecture.md`: engine flow, modules, rules, handler interface.

- `docs/manifest-format.md`: manifest structure, policies and validation.

- `docs/resource-types.md`: shipped resource types.

- `docs/roadmap.md`: every feature and its status; the only place where unimplemented features appear. Never set a feature to Done: only the maintainer confirms it.

- `.github/workflows/ci.yml`: linters, unit tests, Frappe v15/v16 integration, upgrade from the last published version (`scripts/check_upgrade.py`), package and documentation checks.

## Rules

- **Independence.** Import only `frappe` and the standard library. Never reference another app, by import, name or example.
- **Domain neutrality.** No business, product or country specific logic or vocabulary.
- **Explicit integration.** Consumers use hooks through `Provisioner.from_apps()` or explicit sources and handlers. Never add a special case for a consumer app.
- **Use the framework.** Use Frappe APIs. Do not monkey-patch Frappe.
- **Branch names.** When creating a working branch, follow `type/short-english-description` with one slash and a lowercase English kebab-case description. Allowed prefixes are `feat/`, `fix/`, `docs/`, `refactor/`, `perf/`, `test/`, `ci/` and `chore/`; use `fix/` for urgent fixes. Never use AI, model, assistant, IDE or agent names as prefixes: `codex/`, `claude/`, `cursor/` and similar names are explicitly prohibited, including when suggested by a tool default. See [branch conventions](CONTRIBUTING.md#branch-names).
- **Documentation is current truth.** Update it in the same change as the behaviour. See the documentation rules in CONTRIBUTING.md.

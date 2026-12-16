# Compatibility

The app targets Frappe majors 15 and 16 with one code line. Frappe is installed by Bench, not pip dependencies of this app.

## CI baselines

| Frappe tag  | Python | Node | MariaDB |
| ----------- | ------ | ---- | ------- |
| `v15.130.1` | 3.11   | 22   | 10.6    |
| `v16.65.0`  | 3.14   | 24   | 11.8    |

These are the minimum verified patches for each major. Clean installation, the complete server suite and the plan/apply commands pass on both baselines in disposable environments.

Package metadata limits the major range to `>=15.130.1,<17`; it does not express the separate v16 baseline. Earlier patches within these majors are not verified by this matrix. Python code targets 3.11 or newer; each Frappe version retains its own runtime requirements.

## Runtime and tests

Runtime imports are limited to Frappe and the standard library. Documentation and build tools are separate development requirements.

The same v15/v16 matrix validates the wheel-only embedded installation and the installed app. Both use the same native handlers. Python-only API tests with in-memory handlers require no Frappe installation.

## Automation acceptance checks

The disposable app suite and wheel-only consumer cover native export, locked apply, versioned reports and convergence on Frappe v15/v16. Independent processes verify contention, waiting, release after failure/connection termination and retention through real DDL. Structural schema validation runs in the package job with a development-only validator. See the [test commands](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/blob/main/CONTRIBUTING.md#tests).

## Persistent ownership checks

Installed-app integration verifies native state permissions, isolation of the caller context, commit/rollback reconciliation, explicit adoption and all four native resource types through real schema changes. Wheel-only fixtures repeat the flow with a durable external SQLite test backend, without registering the Provisioning app. Only disposable sites may run these checks.

## Durable history checks

App and wheel-only fixtures verify independent history transactions after resource rollback, sanitized native errors, pre-plan failures, cursor pagination and process termination. The wheel consumer supplies an external history-capable backend without registering the app. Failed real DDL retains completed-batch diagnostics and a conservative schema warning; history never implies complete rollback.

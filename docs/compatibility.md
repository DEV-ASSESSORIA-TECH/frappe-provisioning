# Compatibility

The app targets Frappe majors 15 and 16 with one code line. Frappe is installed by Bench, not pip dependencies of this app.

## CI baselines

| Frappe tag  | Python | Node | MariaDB |
| ----------- | ------ | ---- | ------- |
| `v15.130.1` | 3.11   | 22   | 10.6    |
| `v16.65.0`  | 3.14   | 24   | 11.8    |

These are the minimum verified patches for each major. Clean installation, the complete server suite and the plan/apply commands pass on both baselines in disposable environments. Remote workflow execution and publication status are separate: see the [roadmap](roadmap.md#compatibility-and-infrastructure).

Package metadata limits the major range to `>=15.130.1,<17`; it does not express the separate v16 baseline. Earlier patches within these majors are not verified by this matrix. Python code targets 3.11 or newer; each Frappe version retains its own runtime requirements.

The weekly CI run follows `version-15` and `version-16` and prints the checked-out commits. It does not change the pinned baselines.

## Runtime and tests

Runtime imports are limited to Frappe and the standard library. Documentation and build tools are separate development requirements.

Pure engine tests use `unittest.TestCase`. Integration tests use the Frappe test base selected in the shared integration utility for the installed major.

The same v15/v16 matrix validates the wheel-only embedded installation and the installed app. Both use the same native handlers. Python-only API tests with in-memory handlers require no Frappe installation.

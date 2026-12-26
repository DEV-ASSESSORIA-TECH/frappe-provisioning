<p align="center">
  <img src="https://raw.githubusercontent.com/DEV-ASSESSORIA-TECH/frappe-provisioning/main/docs/assets/brand/wordmark.svg" alt="Frappe Provisioning — Configuration as Code for Frappe" width="760">
</p>

<p align="center">
  <a href="https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/releases"><img src="https://img.shields.io/github/v/release/DEV-ASSESSORIA-TECH/frappe-provisioning" alt="Release"></a>
  <a href="https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/actions/workflows/ci.yml"><img src="https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://codecov.io/gh/DEV-ASSESSORIA-TECH/frappe-provisioning"><img src="https://codecov.io/gh/DEV-ASSESSORIA-TECH/frappe-provisioning/graph/badge.svg?branch=main" alt="Test coverage"></a>
  <a href="https://dev-assessoria-tech.github.io/frappe-provisioning/compatibility/"><img src="https://img.shields.io/badge/Frappe-v15%20%7C%20v16-3B82F6" alt="Frappe v15 and v16"></a>
  <a href="https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-10B981" alt="Apache 2.0 license"></a>
  <a href="https://frappegems.com/gems/apps/DEV-ASSESSORIA-TECH/frappe-provisioning"><img src="https://frappegems.com/api/method/frappe_gems.seo.badge?app=DEV-ASSESSORIA-TECH%2Ffrappe-provisioning" alt="Listed on Frappe Gems"></a>
</p>

Declare your Frappe configuration in JSON. Preview changes, apply them through native Frappe APIs, and detect drift when the site changes.

Use it as a **Python library** inside your app or install the **coordinating Frappe app**. Both use the same manifests and provisioning engine.

[Documentation](https://dev-assessoria-tech.github.io/frappe-provisioning/) · [Português (Brasil)](https://dev-assessoria-tech.github.io/frappe-provisioning/pt-br/) · [Python API](https://dev-assessoria-tech.github.io/frappe-provisioning/api/) · [Roadmap](https://dev-assessoria-tech.github.io/frappe-provisioning/roadmap/)

[Quick Start](https://dev-assessoria-tech.github.io/frappe-provisioning/quick-start/) · [Recipes](https://dev-assessoria-tech.github.io/frappe-provisioning/recipes/) · [Troubleshooting](https://dev-assessoria-tech.github.io/frappe-provisioning/troubleshooting/) · [CI/CD Integration](https://dev-assessoria-tech.github.io/frappe-provisioning/ci-cd-integration/)

## See it work

![Real Frappe CLI: declare, plan, apply, reconcile, validate, manage child tables and use the embedded library](https://raw.githubusercontent.com/DEV-ASSESSORIA-TECH/frappe-provisioning/main/docs/assets/demo/provisioning.gif)

## What you can manage

- **Custom Fields and Property Setters**, including dependent documents planned against the declared schema.
- **Documents and Singles**, with explicit DocType admission and native permissions.
- **Child tables**, with `replace`, `merge` or `append` strategies.
- **Selected fields**, while preserving attributes you do not declare.
- **Dependencies between resources**, with app-scoped IDs and validation before execution.
- **External sources**, such as a configuration repository per environment, with recursive groups, app requirements and recorded Git revisions. See [external sources](https://dev-assessoria-tech.github.io/frappe-provisioning/external-sources/).

Choose how each resource behaves:

| Policy     | Behavior                                                    |
| ---------- | ----------------------------------------------------------- |
| `default`  | Create when missing; preserve an existing record.           |
| `managed`  | Create when missing; reconcile declared attributes.         |
| `validate` | Report missing or different values; violations block apply. |

Stable applies are idempotent: the next plan has no writes. The engine also checks resources after apply and reports instability or final validation violations.

## Quick start

In an existing [compatible Frappe Bench](https://dev-assessoria-tech.github.io/frappe-provisioning/compatibility/), install the coordinating app:

```bash
bench get-app --branch v0.6.0 https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
```

In your installed consumer app, create `<consumer_app>/manifests/review.json` inside its Python package:

```json
{
  "policy": "managed",
  "resources": [
    {
      "type": "custom_field",
      "spec": {
        "dt": "ToDo",
        "fieldname": "custom_review_note",
        "fieldtype": "Small Text",
        "label": "Review Note"
      }
    }
  ]
}
```

Register the directory in the consumer's `hooks.py`:

```python
provisioning_manifests = ["manifests"]
```

Preview and apply:

```bash
bench --site <site> provisioning plan
bench --site <site> provisioning apply
bench --site <site> provisioning plan
```

The field is created through Frappe. The final plan reports no writes when the site matches the manifest. Start on a development site: applying schema changes retains MariaDB's transaction limits.

## App or embedded library?

|              | Coordinating app                                                                         | Embedded library                                                                       |
| ------------ | ---------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| Installation | Register Provisioning in the Bench and install it on the site.                           | Install the Python package as a consumer dependency; no Provisioning app registration. |
| Scope        | Collect manifests from all installed consumers.                                          | Select consumers or provide explicit sources and handlers.                             |
| Invocation   | `bench --site <site> provisioning plan` / `apply`.                                       | `Provisioner.from_apps("consumer_app")`.                                               |
| Transactions | The CLI commits on success and requests rollback on error, subject to native DDL limits. | The caller owns connections, commits and rollbacks.                                    |

For embedded use, pin the library in the consumer's Python dependencies:

```toml
[project]
dependencies = [
    "frappe_provisioning @ git+https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning.git@v0.6.0",
]
```

Within the consumer's initialized, connected Frappe site context:

```python
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
result = provisioner.apply()
```

Both paths use the same manifest above. The consumer decides when to call the library and whether to commit. Do not add `frappe_provisioning` to `required_apps` for embedded use. [Installation and coordination](https://dev-assessoria-tech.github.io/frappe-provisioning/) · [Explicit configuration and API](https://dev-assessoria-tech.github.io/frappe-provisioning/api/).

## When to use it

Provisioning complements Frappe fixtures and patches when you want a repeatable plan/apply workflow, explicit dependencies, partial field management and reconciliation policies for application configuration.

Fixtures remain useful for distributing records; patches remain useful for procedural migrations. Choose the mechanism that fits the change.

## Compatibility and limits

- Frappe **v15 and v16**, on the [verified baselines](https://dev-assessoria-tech.github.io/frappe-provisioning/compatibility/); Python 3.11 or newer, subject to each Frappe version's runtime requirements.
- Pre-1.0: review release notes and pin a compatible version.
- Native Frappe handlers require a connected Frappe environment. This is not a standalone database configuration tool.
- Without a state store, `managed` updates matching records. [Opt-in ownership](https://dev-assessoria-tech.github.io/frappe-provisioning/api/#opt-in-ownership) identifies the responsible consumer and requires explicit adoption of existing managed records.
- MariaDB DDL may commit metadata and preceding writes even when apply fails. Rollback covers only the open transaction; partial-execution diagnostics do not guarantee atomicity.
- Installation and migration do not automatically apply manifests. Choose one coordinator for each resource set.

See [execution and transaction rules](https://dev-assessoria-tech.github.io/frappe-provisioning/architecture/#rules), the [resource reference](https://dev-assessoria-tech.github.io/frappe-provisioning/resource-types/) and [planned capabilities](https://dev-assessoria-tech.github.io/frappe-provisioning/roadmap/).

## Documentation and contributing

[Manifest format](https://dev-assessoria-tech.github.io/frappe-provisioning/manifest-format/) · [Concepts](https://dev-assessoria-tech.github.io/frappe-provisioning/concepts/) · [Architecture and custom handlers](https://dev-assessoria-tech.github.io/frappe-provisioning/architecture/) · [Development guide](https://dev-assessoria-tech.github.io/frappe-provisioning/development/)

Bug reports and focused contributions are welcome. Include the Frappe version, a minimal manifest and the plan or error output, with sensitive values removed.

## Maintainer and credits

**Primary maintainer:** [Guilherme Garcia (@GUILHERME-GARCIATECH)](https://github.com/GUILHERME-GARCIATECH).

[Project organization](https://github.com/DEV-ASSESSORIA-TECH) · [Contributors](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/graphs/contributors)

[Security policy](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/blob/main/SECURITY.md) · [Code of conduct](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/blob/main/CODE_OF_CONDUCT.md) · [Apache License 2.0](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/blob/main/LICENSE)

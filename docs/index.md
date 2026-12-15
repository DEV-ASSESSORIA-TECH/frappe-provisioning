# Frappe Provisioning

Declarative configuration provisioning for Frappe applications. One Python package offers a library and an optional coordinating Frappe app.

English is the canonical source. A [Brazilian Portuguese translation](https://dev-assessoria-tech.github.io/frappe-provisioning/pt-br/) is maintained manually.

Start with the [Quick Start](quick-start.md), explore [recipes](recipes.md), diagnose failures with [troubleshooting](troubleshooting.md), or automate a consumer with [CI/CD Integration](ci-cd-integration.md).

## Installation

Choose who coordinates provisioning. Both modes use the same manifests, policies and native handlers.

### Coordinating app

```bash
bench get-app --branch v0.3.0 https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
```

Consumers only declare hooks. The app's commands collect declarations from all installed consumers.

### Embedded library

Declare the package in the consumer's Python dependencies; Bench installs it in the shared Python environment. A Git dependency is supported without a PyPI publication:

```toml
[project]
dependencies = [
    "frappe_provisioning @ git+https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning.git@v0.3.0",
]
```

Use a compatible pinned tag or commit in deployments. Release assets also provide wheels. The [release automation](automation.md#pypi-distribution) describes optional PyPI publication. Until the selected version is published there, install from Git or a release wheel.

Do not add `frappe_provisioning` to `required_apps` or run `install-app` for embedded use. Native handlers require an existing [compatible Frappe environment](compatibility.md). All consumers in a Bench share the installed Python package version and must have compatible dependency constraints.

## Usage

In the consumer's `hooks.py`:

```python
provisioning_manifests = ["manifests"]
provisioning_document_doctypes = ["ToDo"]
```

The admission hook is needed only for document and singleton resources and grants no native permissions. Add JSON files following the [manifest format](manifest-format.md).

### Coordinating app commands

```bash
bench --site <site> provisioning plan
bench --site <site> provisioning apply
```

Planning writes nothing. The apply command commits on success and rolls back on error, subject to MariaDB [schema transaction limits](architecture.md#rules).

### Embedded invocation

Inside the consumer's initialized, connected Frappe site context:

```python
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
result = provisioner.apply()
```

The consumer chooses when to call this code and whether to commit or roll back. The library never manages site connections or transactions. Installation and migration do not automatically apply provisioning.

Choose one coordinator for each resource set. Selected consumers do not implicitly include other apps; dependencies outside the selection fail. See the [Python API](api.md) for explicit sources, handlers and admission.

## References

- [Concepts](concepts.md)
- [Resource types](resource-types.md)
- [Development and tests](development.md)
- [Automation](automation.md)
- [Roadmap](roadmap.md)

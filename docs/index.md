# Frappe Provisioning

Declarative configuration provisioning for Frappe apps.

English is the canonical source. A [Brazilian Portuguese translation](https://dev-assessoria-tech.github.io/frappe-provisioning/pt-br/) is maintained manually.

Consumer apps declare JSON manifests through hooks. The engine compares them with the site, reports a plan and applies changes through registered handlers.

- [Manifest format and policies](manifest-format.md)
- [Shipped resource types](resource-types.md)
- [Compatibility](compatibility.md)
- [Development and tests](development.md)
- [Automation and releases](automation.md)
- [Feature status](roadmap.md)

## Installation

```bash
bench get-app https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
```

## Usage

In a consumer app's `hooks.py`:

```python
provisioning_manifests = ["manifests"]
```

For the site:

```bash
bench --site <site> provisioning plan
bench --site <site> provisioning apply
```

Planning writes nothing. Applying commits on success; MariaDB schema changes have [transaction limits](architecture.md#rules).

# Frappe Provisioning

Declarative configuration provisioning for Frappe apps.

Its purpose: apps describe the configuration they need (custom fields, property setters, documents) in manifests, and Frappe Provisioning plans the changes, applies them idempotently and records which resources it manages.

## Status

The engine plans and applies manifests through bench commands and a Python API. Shipped resource types: `custom_field`, `property_setter`. Planned features are in [docs/roadmap.md](docs/roadmap.md).

## Requirements

- Frappe v16
- Python 3.14

## Installation

```bash
bench get-app https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
```

## Usage

In the consumer app's `hooks.py`:

```python
provisioning_manifests = ["manifests"]
```

Then, for a site:

```bash
bench --site <site> provisioning plan   # show changes; exit status 1 on violations
bench --site <site> provisioning apply  # apply and commit
```

## Documentation

- [CONTRIBUTING.md](CONTRIBUTING.md): development setup and conventions
- [docs/concepts.md](docs/concepts.md): terms and how they relate
- [docs/architecture.md](docs/architecture.md): how the engine works and how to write a handler
- [docs/manifest-format.md](docs/manifest-format.md): manifest structure, policies and validation
- [docs/resource-types.md](docs/resource-types.md): shipped resource types and their specs
- [docs/roadmap.md](docs/roadmap.md): planned features
- [SECURITY.md](SECURITY.md): reporting vulnerabilities
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md): community standards

## License

[Apache License 2.0](LICENSE)

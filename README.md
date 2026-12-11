# Frappe Provisioning

Declarative configuration provisioning for Frappe apps.

Its purpose: apps describe the configuration they need (custom fields, property setters, documents) in manifests, and Frappe Provisioning plans the changes, applies them idempotently and records which resources it manages.

## Status

The provisioning engine is not implemented. The app installs on a site and does nothing else. Planned features are in [docs/roadmap.md](docs/roadmap.md).

## Requirements

- Frappe v16
- Python 3.14

## Installation

```bash
bench get-app https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
```

## Documentation

- [CONTRIBUTING.md](CONTRIBUTING.md): development setup and conventions
- [docs/concepts.md](docs/concepts.md): terms and how they relate
- [docs/roadmap.md](docs/roadmap.md): planned features
- [SECURITY.md](SECURITY.md): reporting vulnerabilities
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md): community standards

## License

[Apache License 2.0](LICENSE)

# Frappe Provisioning

Declarative configuration provisioning for Frappe apps.

Consumer apps declare manifests through hooks. The engine plans changes and applies them idempotently, with optional resource IDs and explicit dependencies.

## Status

Shipped resource types: `custom_field`, `property_setter`, `document`, `singleton`. See the [roadmap](docs/roadmap.md) for implementation and verification status.

## Getting started

- [Installation and usage](docs/index.md)
- [Frappe compatibility and verified baselines](docs/compatibility.md)
- [Development and contribution guide](CONTRIBUTING.md)

## Documentation

[Português (Brasil)](docs/pt-br/index.md)

[Documentation site](https://dev-assessoria-tech.github.io/frappe-provisioning/) · [Publication and activation](docs/automation.md)

- [Concepts](docs/concepts.md)
- [Manifest format and policies](docs/manifest-format.md)
- [Resource types](docs/resource-types.md)
- [Architecture and handler API](docs/architecture.md)
- [Roadmap](docs/roadmap.md)
- [Security policy](SECURITY.md)
- [Code of conduct](CODE_OF_CONDUCT.md)

## License

[Apache License 2.0](LICENSE)

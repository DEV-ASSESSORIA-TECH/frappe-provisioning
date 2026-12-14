# Frappe Provisioning

Declarative configuration provisioning for Frappe applications, available as a Python library and an optional coordinating Frappe app.

Consumers declare JSON manifests. The same engine plans changes and applies them idempotently through native handlers, with resource IDs and explicit dependencies.

| Adoption         | Integration                                                                                                        |
| ---------------- | ------------------------------------------------------------------------------------------------------------------ |
| Coordinating app | Install the app and use `bench provisioning plan` / `apply` for all installed consumers.                           |
| Embedded library | Declare a Python dependency and call `Provisioner.from_apps("consumer_app")` within the consumer's Frappe context. |

The embedded mode does not require installing Provisioning as another app on the site. Native handlers still require Frappe. The caller selects the invocation and owns library transactions.

## Status

Shipped resource types: `custom_field`, `property_setter`, `document`, `singleton`. Documents and Singles support child-table `replace`, `merge` and `append`. See the [roadmap](docs/roadmap.md) for verification status and planned features.

## Getting started

- [Choose an adoption path](docs/index.md)
- [Python API and explicit configuration](docs/api.md)
- [Frappe compatibility](docs/compatibility.md)
- [Development and contribution guide](CONTRIBUTING.md)

## Documentation

[Português (Brasil)](docs/pt-br/index.md)

[Documentation site](https://dev-assessoria-tech.github.io/frappe-provisioning/) · [Automation and publication](docs/automation.md)

- [Concepts](docs/concepts.md)
- [Manifest format and policies](docs/manifest-format.md)
- [Resource types](docs/resource-types.md)
- [Architecture and handler API](docs/architecture.md)
- [Security policy](SECURITY.md)
- [Code of conduct](CODE_OF_CONDUCT.md)

## License

[Apache License 2.0](LICENSE)

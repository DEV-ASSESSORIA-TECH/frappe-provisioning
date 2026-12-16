<div class="fp-hero">
<svg xmlns="http://www.w3.org/2000/svg" width="880" height="200" viewBox="0 0 880 200" role="img" aria-labelledby="title desc">
  <title id="title">Frappe Provisioning</title>
  <desc id="desc">Two diverging states align in a continuous blue-to-green transition. Configuration as Code for Frappe.</desc>
  <defs>
    <linearGradient id="state" x1="0" x2="1"><stop offset=".36" stop-color="#3B82F6"/><stop offset=".83" stop-color="#10B981"/></linearGradient>
    <style>
      .name { fill: #172033; }
      .tagline { fill: #526176; }
      @media (prefers-color-scheme: dark) { .name { fill: #F1F5F9; } .tagline { fill: #94A3B8; } }
    </style>
  </defs>
  <g transform="translate(20 20) scale(1.25)" fill="none">
    <path d="M16 24H40L74 48H112 M16 104H40L74 80H112" stroke="url(#state)" stroke-width="15" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <g font-family="Inter, Arial, sans-serif">
    <text class="name" x="218" y="97" font-size="54" font-weight="700" letter-spacing="-1.8">Frappe Provisioning</text>
    <text class="tagline" x="220" y="140" font-size="24" font-weight="400">Configuration as Code for Frappe.</text>
  </g>
</svg>
</div>

# Declare. Preview. Apply.

Frappe configuration in JSON, with change previews, native API application and drift detection.

## Installation

Choose who coordinates provisioning. Both modes use the same manifests, policies and native handlers.

<div class="grid fp-paths" markdown>

<div class="card" markdown>

**Coordinating app**

Use Bench commands to collect manifests from installed consumers.

[Install and use the app on this page](#coordinating-app)

</div>

<div class="card" markdown>

**Embedded library**

Call the API in your app and choose its scope, execution timing and transaction.

[Embed the library on this page](#embedded-library)

</div>

</div>

Need a complete example? The [Quick Start](quick-start.md) walks through a manifest, planning, application and verification.

### Coordinating app

```bash
bench get-app --branch v0.6.0 https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
```

Consumers only declare hooks. The app's commands collect declarations from all installed consumers and from the [external sources](external-sources.md) listed in the site configuration.

### Embedded library

Declare the package in the consumer's Python dependencies; Bench installs it in the shared Python environment. A Git dependency is supported without a PyPI publication:

```toml
[project]
dependencies = [
    "frappe_provisioning @ git+https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning.git@v0.6.0",
]
```

Use a compatible pinned tag or commit in deployments. Release assets also provide wheels. Until the selected version is published there, install from Git or a release wheel.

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

The consumer chooses when to call this code and whether to commit or roll back. The library never manages the consumer connection or its resource transaction; an explicitly enabled state backend owns separate state transactions. Installation and migration do not automatically apply provisioning.

Choose one coordinator for each resource set. Selected consumers do not implicitly include other apps; dependencies outside the selection fail. See the [Python API](api.md) for explicit sources, handlers and admission.

## Explore the guides

<div class="grid" markdown>

<div class="card" markdown>

**Recipes**

Examples of fields, properties, documents and child tables.

[Browse practical manifests](recipes.md)

</div>

<div class="card" markdown>

**Troubleshooting**

Permissions, dependencies, drift and partial failures.

[Investigate a problem](troubleshooting.md)

</div>

<div class="card" markdown>

**CI/CD Integration**

Automate plan and apply in your consumer app's pipeline.

[Integrate your pipeline](ci-cd-integration.md)

</div>

<div class="card" markdown>

**Python API**

Consumer selection, explicit sources and execution control.

[Read the API reference](api.md)

</div>

<div class="card" markdown>

**External sources**

Manifests from a configuration repository, organized by environment and app.

[Organize a configuration repository](external-sources.md)

</div>

</div>

## References

[Concepts](concepts.md) · [Resource types](resource-types.md) · [Compatibility](compatibility.md) · [Roadmap](roadmap.md)

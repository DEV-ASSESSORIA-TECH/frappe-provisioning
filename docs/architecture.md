# Architecture

## Flow

```
hooks of installed apps
  ├─ provisioning_handlers ──▶ registry ──▶ one handler per resource type
  └─ provisioning_manifests ─▶ manifest ──▶ resources (validated, keyed)
                                               │
                                     planner ◀─┘  handler.read + policy
                                        │
                                       plan ──▶ executor ──▶ handler.create / handler.update
```

## Modules

| Module | Responsibility |
|---|---|
| `engine/resource.py` | `Resource`, `Source`, `ProvisioningError`. |
| `engine/handler.py` | `Handler` base class. |
| `engine/registry.py` | Builds the handlers from the `provisioning_handlers` hook. |
| `engine/manifest.py` | Finds, parses and validates manifests. |
| `engine/policies.py` | One function per policy: (exists, differences) → action. |
| `engine/dependencies.py` | Validates declaration IDs and dependencies; topologically orders resources. |
| `engine/planner.py` | Builds the plan. Writes nothing. |
| `engine/executor.py` | Applies the plan's creates and updates. |
| `engine/report.py` | Text report of a plan. |
| `engine/__init__.py` | Public API: `plan()` and `apply()`. |
| `commands.py` | `bench provisioning plan` and `bench provisioning apply`. |
| `handlers/` | Shipped handlers, registered through this app's own `provisioning_handlers` hook. |

## Python API

```python
from frappe_provisioning import engine

plan = engine.plan()  # compares manifests with the site
plan = engine.apply()  # plans and applies; the caller commits
```

## Rules

- **Order.** The complete dependency graph is validated before handler reads. Dependencies take precedence; ready resources use handler `order`, type and declaration position as tie-breakers. See [manifest dependencies](manifest-format.md#resource-ids-and-dependencies).
- **Violations block.** A plan with any violation applies nothing.
- **Transactions.** The engine never commits. The caller commits or rolls back; `bench provisioning apply` commits on success and rolls back on error. Schema changes made by a failed apply stay, because they commit on MariaDB.
- **Stability check.** After writing, the executor compares written resources again in the validated order, without rebuilding a partial dependency graph. A resource that still differs is *unstable*: the site changed a declared value on save (for example, Frappe turns `translatable` off for numeric fields). Unstable resources are reported and make `bench provisioning apply` exit with status 1; their manifest must be fixed.
- **Connections.** The CLI closes its context even when connection setup fails; rollback runs only after a successful connection.
- **Idempotence.** Applying a stable plan, then planning again, gives a plan with no writes.

## Handlers

A handler subclasses `frappe_provisioning.engine.handler.Handler`:

| Member | Purpose |
|---|---|
| `resource_type` | Name used in manifests. |
| `order` | Position of this resource type when applying. |
| `identity_fields` | Spec attributes that identify the resource; never compared or updated. Must be non-empty strings. |
| `optional_identity_fields` | Identity fields a spec may leave out. |
| `validate(spec)` | Errors in the spec. |
| `key(spec)` | Identity of the resource. |
| `read(spec)` | Current values of the compared attributes, or `None` if missing. |
| `create(spec)` | Create the resource. |
| `update(spec, changes)` | Write the differing attributes. |
| `apply_changes(changes)` | Write a contiguous batch of this type. Dependencies can split a type into multiple calls. The base calls `create` and `update`. |

Handlers are registered in `hooks.py`:

```python
provisioning_handlers = {"my_type": "my_app.provisioning.MyTypeHandler"}
```

A resource type registered by two apps, or a path that cannot be imported, is an error.

`frappe_provisioning.engine.handler.non_scalar_errors(spec)` reports attributes that are not a string, number, boolean or null.

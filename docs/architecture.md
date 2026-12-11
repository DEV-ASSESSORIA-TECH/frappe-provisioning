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

- **Order.** Resources are applied by handler `order`, then by resource type, then in declaration order.
- **Violations block.** A plan with any violation applies nothing.
- **Transactions.** The engine never commits. The caller commits or rolls back; `bench provisioning apply` commits on success and rolls back on error. Schema changes made by a failed apply stay, because they commit on MariaDB.
- **Idempotence.** Applying a plan, then planning again, gives a plan with no writes.

## Handlers

A handler subclasses `frappe_provisioning.engine.handler.Handler`:

| Member | Purpose |
|---|---|
| `resource_type` | Name used in manifests. |
| `order` | Position of this resource type when applying. |
| `identity_fields` | Spec attributes that identify the resource; never compared or updated. |
| `validate(spec)` | Errors in the spec. |
| `key(spec)` | Identity of the resource. |
| `read(spec)` | Current values of the compared attributes, or `None` if missing. |
| `create(spec)` | Create the resource. |
| `update(spec, changes)` | Write the differing attributes. |

Handlers are registered in `hooks.py`:

```python
provisioning_handlers = {"my_type": "my_app.provisioning.MyTypeHandler"}
```

A resource type registered by two apps is an error.

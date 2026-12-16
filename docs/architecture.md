# Architecture

## Flow

### Preparation and planning

```mermaid
%%{init: {"flowchart": {"curve": "basis", "rankSpacing": 20, "nodeSpacing": 24, "padding": 10, "wrappingWidth": 96, "minNodeWidth": 64}, "themeVariables": {"fontFamily": "Inter, Arial, sans-serif", "fontSize": "16px"}}}%%
flowchart LR
    accTitle: Inputs and planning
    accDescr: Hooks or explicit sources supply manifests and handlers; validated resources feed the planner.
    inputs("Inputs"):::input --> resources("Validation"):::process --> plan("Plan"):::output
    classDef input stroke:#3b82f6,stroke-width:1.5px
    classDef process stroke-width:1.25px
    classDef output stroke:#10b981,stroke-width:1.5px
```

Discovery adapts hooks and the site's external sources to explicit sources and registrations. The registry selects one handler per type; the loader reads manifests, validates resources and resolves keys. The planner combines `read`, `compare` and the policy without writing.

### Application and verification

```mermaid
%%{init: {"flowchart": {"curve": "basis", "rankSpacing": 20, "nodeSpacing": 24, "padding": 10, "wrappingWidth": 96, "minNodeWidth": 64}, "themeVariables": {"fontFamily": "Inter, Arial, sans-serif", "fontSize": "16px"}}}%%
flowchart LR
    accTitle: Execution of the recalculated plan
    accDescr: The executor writes dependency-ordered batches and checks final policies.
    plan("Plan"):::input --> writes("Writes"):::process --> verify("Verify"):::output
    classDef input stroke:#3b82f6,stroke-width:1.5px
    classDef process stroke-width:1.25px
    classDef output stroke:#10b981,stroke-width:1.5px
```

The executor calls `create` and `update` in batches. [Final verification](#final-policy-verification) rereads resources and records violations and instability.

## Modules

| Module                        | Responsibility                                                                           |
| ----------------------------- | ---------------------------------------------------------------------------------------- |
| `api.py`                      | Public `Provisioner`, `ManifestSource` and `default_handlers`.                           |
| `engine/discovery.py`         | Selected installed-app hooks and configured external sources adapted to explicit inputs. |
| `engine/external.py`          | External source descriptors, groups and app requirements.                                |
| `engine/provenance.py`        | Read-only local Git revision of a source directory.                                      |
| `engine/resource.py`          | `Resource`, `Source`, `ProvisioningError`.                                               |
| `engine/comparison.py`        | Scalar compatibility and opt-in structured JSON comparison.                              |
| `engine/handler.py`           | `Handler` base class.                                                                    |
| `engine/registry.py`          | Builds the handlers from the `provisioning_handlers` hook.                               |
| `engine/manifest.py`          | Finds, parses and validates manifests.                                                   |
| `engine/policies.py`          | One function per policy: (exists, differences) → action.                                 |
| `engine/dependencies.py`      | Validates declaration IDs and dependencies; topologically orders resources.              |
| `engine/planner.py`           | Builds the plan. Writes nothing.                                                         |
| `engine/executor.py`          | Applies the plan's creates and updates.                                                  |
| `engine/report.py`            | Text report of a plan.                                                                   |
| `engine/__init__.py`          | Compatible all-consumer facades: `plan()` and `apply()`.                                 |
| `commands.py`                 | `bench provisioning` commands: plan, apply, sources, adopt, recover, history and export. |
| `handlers/document_fields.py` | Shared scalar field validation, normalization and serialization.                         |
| `handlers/child_tables.py`    | Pure row identity validation and table reconciliation.                                   |
| `handlers/`                   | Shipped handlers, registered through this app's own `provisioning_handlers` hook.        |

## Python API

```python title="consumer_app/provisioning.py"
from frappe_provisioning import engine

plan = engine.plan()  # compares manifests with the site
plan = engine.apply()  # plans and applies; the caller commits
```

## Rules

- **Order.** The complete dependency graph is validated before handler reads. Dependencies take precedence; ready resources use handler `order`, type and declaration position as tie-breakers. See [manifest dependencies](manifest-format.md#resource-ids-and-dependencies).
- **Violations block.** A plan with any violation applies nothing.
- **Transactions.** The engine does not call commit or rollback on the consumer connection. Enabled state backends own separate state transactions. Native schema operations can commit; see [execution diagnostics](api.md#execution-diagnostics) for partial failures and CLI rollback limits.
- **Stability check.** See [final policy verification](#final-policy-verification) for post-apply checks and CLI failure behavior.
- **Connections.** The CLI closes its context even when connection setup fails; rollback runs only after a successful connection.
- **Idempotence.** Applying a stable plan, then planning again, gives a plan with no writes.

## Handlers

A handler subclasses `frappe_provisioning.engine.handler.Handler`:

| Member                                     | Purpose                                                                                                                                                           |
| ------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `resource_type`                            | Name used in manifests.                                                                                                                                           |
| `order`                                    | Position of this resource type when applying.                                                                                                                     |
| `identity_fields`                          | Spec attributes that identify the resource; never compared or updated. The base validation requires non-empty strings; handlers can define structured identities. |
| `optional_identity_fields`                 | Identity fields a spec may leave out.                                                                                                                             |
| `validate(spec)`                           | Errors in the spec.                                                                                                                                               |
| `key(spec)`                                | Identity of the resource.                                                                                                                                         |
| `changes_schema`                           | Whether writes of this type change metadata; later batches are reread after them. The base is `False`.                                                            |
| `for_plan(effects, cache=)`                | Reader scoped to effects from explicit dependency ancestors. `cache` is shared by the readers of one plan. The base returns the same handler.                     |
| `planning_effect(change)`                  | Optional description of a schema write; the base returns `None`.                                                                                                  |
| `check_write(change)`                      | Raise if a planned create or update cannot be written. Reads only; runs while planning and again before each batch. The base accepts every write.                 |
| `read(spec)`                               | Current values of the compared attributes, or `None` if missing.                                                                                                  |
| `export(selector, fields=..., tables=...)` | Export a selected, authorized spec. Optional; the base rejects export without affecting plan/apply.                                                               |
| `resolved_identity(spec, current)`         | Optional physical target identity; duplicate targets fail before writes.                                                                                          |
| `compare(spec, current)`                   | Field → (current, desired) differences; called for existing resources during planning and stability checks.                                                       |
| `compare_missing(spec)`                    | Optional creation differences; the base returns an empty mapping.                                                                                                 |
| `create(spec)`                             | Create the resource.                                                                                                                                              |
| `update(spec, changes)`                    | Write the differing attributes.                                                                                                                                   |
| `apply_changes(changes)`                   | Write a contiguous batch of this type. Dependencies can split a type into multiple calls. The base calls `create` and `update`.                                   |

Handlers are registered in `hooks.py`:

```python title="consumer_app/hooks.py"
provisioning_handlers = {"my_type": "my_app.provisioning.MyTypeHandler"}
```

A resource type registered by two apps, or a path that cannot be imported, is an error.

`frappe_provisioning.engine.handler.non_scalar_errors(spec)` reports attributes that are not a string, number, boolean or null.

## Comparison

The base `Handler.compare(spec, current)` compares `compared_fields(spec)` using scalar normalization: null and an absent field equal an empty string, booleans equal 0/1, and integral floats equal integers before conversion to text. The shipped handlers retain these rules.

A handler can override `compare` and use `structured_diff(spec, current, fields)` from `engine.comparison`:

- Only selected top-level fields are compared; undeclared fields are ignored.
- Each selected JSON value is complete. Object key order is irrelevant; the complete key set matters. Lists retain order and length. There is no implicit deep merge.
- Numbers 1 and 1.0 are equal. Strings, numbers and booleans are distinct.
- An absent current field uses the `MISSING` sentinel, displayed as `<missing>`. Absence, null and an empty string differ.
- Inputs must contain JSON values with string object keys and finite numbers. JSON decimal literals retain Decimal precision; dates require normalization by the handler.
- Differences retain whole field values as `field: (current, desired)`; the base executor sends desired values to `update`. Nested paths are not patches.

Schema checks validate types and row keys without building table operations. Full table reconciliation runs for planning, apply-time rereading and post-write verification. Comparison changes no input and performs no writes. The same handler method governs planning and post-write stability.

Installed-app discovery adapts hooks to explicit manifest sources and handler declarations. The source loader reads files within each permitted root and shares validation, decimal parsing and duplicate detection with the legacy installed-app loader. Registry construction accepts declarations independently of Frappe discovery.

The public [Python API](api.md) supports selected consumer hooks and explicit manifest sources. Legacy engine calls coordinate all installed consumers through the same orchestration. DocType admission belongs to each freshly constructed handler instance.

## Planning metadata

`handlers/schema.py` contains immutable effect envelopes and per-resource metadata overlays. Native handlers describe planned Custom Field and Property Setter writes. The planner deduplicates transitive effects in execution order and passes them only to descendants. Document and Singleton readers use independent scoped copies; cached Frappe metadata and registered handlers are unchanged. One plan reads stored Property Setters once per DocType. Overlays live only in the current reader and include effects for their DocType; unrelated effects do not allocate overlays. An overlay reflects planned fields only through `get_field`; members that list fields raise `AttributeError`. Numeric reads use the stored schema, avoiding queries against future columns.

After the first write by a handler with `changes_schema`, the executor rereads later batches against native metadata. A handler that changes schema declares `changes_schema` even without `planning_effect`. Runs without schema writes keep the ordinary read path. See [schema-aware dependencies](manifest-format.md#schema-aware-dependencies) for transactional limits.

Projected Custom Field attributes use native DocField storage coercion, so numeric flags declared as strings follow the same rules as apply. Property Setter values retain their explicit or inferred native property type.

## Final policy verification

After all batches, the executor rereads every `managed` and `validate` resource, including initially unchanged ones, and written `default` resources. Managed differences enter `Plan.unstable`, as do resources created by this apply that differ or disappeared, whatever their policy. `default` resources that already existed are not compared. Final validate failures enter `Plan.final_violations` and raise `ProvisioningError`; initial `Plan.violations` is preserved. The CLI requests rollback instead of its final commit for these failures. Ordinary instability retains commit and exit code 1. Verification does not provide isolation against later concurrent changes.

Dependency ancestry uses shared nodes with direct parent edges, a resource effect and an optional violation. An iterative traversal materializes and deduplicates only the current resource context in execution order. No transitive maps or global cache of overlay prefixes are retained; context traversal time can still grow with the number of reachable ancestors.

## Persistent ownership boundary

The optional observer checks ownership during planning and again before each batch, reserving all initial writes before execution. State uses an isolated backend transaction; resource writes remain in the caller transaction. Batch completion records physical identity evidence, while transaction callbacks settle reservations only after the caller commits or rolls back. Failed batches do not establish ownership of possibly partial writes. Handler identities and native permissions remain mandatory.

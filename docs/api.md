# Python API

Frappe Provisioning is a library with an optional coordinating Frappe app. Native handlers require an initialized, connected Frappe site. The caller owns connection lifecycle, permissions and transactions.

## Selected consumer hooks

```python title="consumer_app/provisioning.py"
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
result = provisioner.apply()
```

Selection reads only the selected installed apps, in installation order. No arguments selects all installed apps. Native handlers are always available, even when the Provisioning app is not installed. Identical handler paths consolidate; conflicting implementations fail. Missing dependencies outside the selection fail before handler reads.

`plan()` writes nothing. `apply()` reloads manifests and builds a fresh plan; it does not manage connections or call commit/rollback itself. The return type is `Plan`, including violations and unstable resources. Violations block apply. MariaDB schema changes retain native implicit-commit limits.

## Explicit configuration

```python title="consumer_app/provisioning.py"
from pathlib import Path
from frappe_provisioning.api import ManifestSource, Provisioner, default_handlers

provisioner = Provisioner(
    manifests=[ManifestSource("consumer_app", Path(__file__).parent, ("manifests",))],
    handlers=default_handlers(admitted_doctypes=["ToDo"]),
)
```

`ManifestSource(app, root, paths)` identifies a consumer namespace, a permitted root and relative JSON files or directories. Directory JSON files load in name order. Paths and symlinks cannot escape the root; reads recheck this boundary. Explicit configuration does not discover hooks.

`default_handlers()` returns fresh custom-field, property-setter, document and singleton handlers. Explicit DocType admission defaults to empty and grants no native permissions. Custom handlers can be supplied as instances keyed by resource type.

Document handlers accept `admitted_doctypes=` and expose `set_admitted_doctypes()` for factory configuration. A legacy no-argument constructor retains hook-based admission. Factories configure fresh instances, including subclasses with no-argument constructors.

## Explicit export

`export_resources(selection, policy=..., handlers=...)` returns an in-memory manifest without writing files, site data or transactions. The policy is required: `managed`, `default` or `validate`. Explicit handlers avoid global discovery.

Selections contain `resources`. Each entry specifies `type`, `selector` and `fields`; local `id` and `depends_on` are optional. Invalid dependencies fail before reads. Output preserves selection order; explicit dependencies govern application.

```python
from frappe_provisioning.api import export_resources

selection = {"resources": [{
    "type": "document",
    "selector": {"doctype": "ToDo", "identity": {"name": "review-task"}},
    "fields": ["description"],
}]}
manifest = export_resources(selection, policy="managed", handlers=handlers)
```

A handler can implement `export(selector, fields=..., tables=...)` and return its spec. The default implementation rejects export without affecting plan/apply. Credential fields and values are rejected; arbitrary text, code and JSON require human review before sharing or versioning.

## Coordination

The app's Bench commands and `engine.plan()` / `engine.apply()` coordinate every installed consumer. Embedded consumers choose their own invocation and scope. Choose one coordinator for a resource set; installing the app does not automatically execute provisioning. Overlapping explicit calls remain the caller's responsibility.

## Execution diagnostics

`Provisioner.last_plan` is the plan of the latest apply attempt. It is reset before planning, stays `None` if planning fails, and remains available when execution raises. Exceptions keep their native types. A successful apply returns this same plan; calling `plan()` alone does not replace it.

| Plan field         | How to interpret it                                                                                             |
| ------------------ | --------------------------------------------------------------------------------------------------------------- |
| `violations`       | Initial planning violations; final verification does not replace this result.                                   |
| `writes`           | Creates and updates proposed by the plan.                                                                       |
| `unstable`         | Resources with unexpected differences after apply.                                                              |
| `final_violations` | `validate` failures found after writes.                                                                         |
| `applied`          | `None` before execution; then an initially empty list, updated after each completed batch. Not proof of commit. |
| `execution`        | `None` before execution; then an `ExecutionState`, also exported by `frappe_provisioning.api`.                  |

### Execution state

| Field              | Values and meaning                                                                               |
| ------------------ | ------------------------------------------------------------------------------------------------ |
| `status`           | `running`, `completed` or `failed`. `completed` means execution ended; still inspect `unstable`. |
| `stage`            | `preflight`, `apply` or `verify`.                                                                |
| `current_batch`    | Resources in the active stage. If a batch fails internally, its individual writes are unknown.   |
| `schema_attempted` | Conservative indication of a write attempt by a schema-changing handler.                         |

Completed batches remain in `applied` when a later batch fails. The failed batch remains identified in `current_batch`, without claiming all or none of its resources were written.

<div class="admonition warning" markdown>
<p class="admonition-title">Applied does not mean committed</p>

The CLI reports completed batches, the failure stage and the current batch. Rollback affects only the open transaction. After schema attempts, metadata and preceding writes may remain committed even when DDL fails. The library adds no commit, rollback or compensation and preserves dependency order. Native hooks and external handlers may also commit; a false `schema_attempted` is not a guarantee of atomicity.

</div>

<div class="admonition tip" markdown>
<p class="admonition-title">Continue from here</p>

See [CI/CD Integration](ci-cd-integration.md#embedded-only-consumers) for a wrapper with explicit transactions, or [troubleshooting](troubleshooting.md) to investigate failures.

</div>

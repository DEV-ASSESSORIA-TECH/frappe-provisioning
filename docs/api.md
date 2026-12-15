# Python API

Frappe Provisioning is a library with an optional coordinating Frappe app. Native handlers require an initialized, connected Frappe site. The caller owns connection lifecycle, permissions and transactions.

## Selected consumer hooks

```python
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
result = provisioner.apply()
```

Selection reads only the selected installed apps, in installation order. No arguments selects all installed apps. Native handlers are always available, even when the Provisioning app is not installed. Identical handler paths consolidate; conflicting implementations fail. Missing dependencies outside the selection fail before handler reads.

`plan()` writes nothing. `apply()` reloads manifests and builds a fresh plan; it does not manage connections or call commit/rollback itself. The return type is `Plan`, including violations and unstable resources. Violations block apply. MariaDB schema changes retain native implicit-commit limits.

## Explicit configuration

```python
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

## Coordination

The app's Bench commands and `engine.plan()` / `engine.apply()` coordinate every installed consumer. Embedded consumers choose their own invocation and scope. Choose one coordinator for a resource set; installing the app does not automatically execute provisioning. Overlapping explicit calls remain the caller's responsibility.

## Execution diagnostics

`Provisioner.last_plan` is the plan of the latest apply attempt. It is reset before planning, stays `None` if planning fails, and remains available when execution raises. Exceptions keep their native types. A successful apply returns this same plan; calling `plan()` alone does not replace it.

Before execution, `Plan.execution` and `Plan.applied` are `None`. Execution initializes `applied` to an empty list and updates it after each completed batch. `Plan.execution` is an `ExecutionState`, also exported by `frappe_provisioning.api`: `status` is running/completed/failed, `stage` is preflight/apply/verify, `current_batch` identifies resources at that stage, and `schema_attempted` conservatively records attempts by schema-changing handlers. Completed means execution finished; inspect `unstable` for drift.

`applied` describes completed writes, not confirmed commits. If a batch fails internally, its individual writes are unknown: earlier batches remain in `applied`, and the failed batch remains identified without claiming all or none of it was written. `final_violations` records validate-policy failures after writes; initial `violations` stays unchanged.

The CLI reports completed batches, the failure stage and the current batch. Rollback affects only the open transaction. After schema attempts, metadata and preceding writes may remain committed even when DDL fails. The library adds no commit, rollback or compensation and preserves dependency order. Native hooks and external handlers may also commit; a false `schema_attempted` is not a guarantee of atomicity.

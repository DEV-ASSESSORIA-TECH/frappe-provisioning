# Python API

Frappe Provisioning is a library with an optional coordinating Frappe app. Native handlers require an initialized, connected Frappe site. The caller owns connection lifecycle, permissions and transactions.

## Selected consumer hooks

```python title="consumer_app/provisioning.py"
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
result = provisioner.apply()
```

Selection reads only the selected installed apps, in installation order, then the selected [external sources](external-sources.md) of the site's `provisioning_sources`, in their listed order. Names may be apps or source names; no arguments selects all installed apps and all configured sources. Native handlers are always available, even when the Provisioning app is not installed. Identical handler paths consolidate; conflicting implementations fail. Missing dependencies outside the selection fail before handler reads.

`plan()` writes nothing. `apply()` reloads manifests and builds a fresh plan; it does not manage the consumer connection or call commit/rollback on it. An enabled state backend manages only its separate connection and state transactions. The return type is `Plan`, including violations and unstable resources. Violations block apply. MariaDB schema changes retain native implicit-commit limits.

## Explicit configuration

```python title="consumer_app/provisioning.py"
from pathlib import Path
from frappe_provisioning.api import ManifestSource, Provisioner, default_handlers

provisioner = Provisioner(
    manifests=[ManifestSource("consumer_app", Path(__file__).parent, ("manifests",))],
    handlers=default_handlers(admitted_doctypes=["ToDo"]),
)
```

`ManifestSource(app, root, paths, recursive=False)` identifies a consumer namespace, a permitted root and relative JSON files or directories. Directory JSON files load in name order; with `recursive=True`, visible subdirectories load too, ordered by relative path. Paths and symlinks cannot escape the root; reads recheck this boundary. Explicit configuration does not discover hooks.

`default_handlers()` returns fresh custom-field, property-setter, document and singleton handlers. Explicit DocType admission defaults to empty and grants no native permissions. Custom handlers can be supplied as instances keyed by resource type.

Document handlers accept `admitted_doctypes=` and expose `set_admitted_doctypes()` for factory configuration. A legacy no-argument constructor retains hook-based admission. Factories configure fresh instances, including subclasses with no-argument constructors.

## External sources

```python title="consumer_app/provisioning.py"
import frappe
from frappe_provisioning.api import Provisioner, default_handlers, load_external_source

source = load_external_source(
    "/srv/provisioning/production",
    installed_apps=frappe.get_installed_apps(),
    reserved_names=frappe.get_all_apps(with_internal_apps=True),
)
provisioner = Provisioner(
    manifests=[],
    handlers=default_handlers(admitted_doctypes=source.document_doctypes),
    sources=[source],
)
```

`load_external_source(path, installed_apps=..., reserved_names=())` reads and validates the `provisioning.json` descriptor of an absolute directory and returns an `ExternalSource`. Every descriptor error is reported at once. `installed_apps` decides which groups are active; installed apps, `reserved_names`, `frappe` and `frappe_provisioning` cannot be the source name.

`Provisioner(..., sources=[...])` reads each source after the explicit `manifests`, under the source name. Admission stays explicit. Each `plan()` reads the Git revision of every source and enforces `require_clean_git`; `describe_sources()` returns the same descriptions. See [external sources](external-sources.md) for the descriptor and conventions.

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

Omitting `handlers` uses fresh instances of the four native handlers. Selection admits its DocTypes for export reads only, without hooks and without changing plan/apply admission.

| Type              | Selector                                      | Minimum fields                             |
| ----------------- | --------------------------------------------- | ------------------------------------------ |
| `custom_field`    | `dt`, `fieldname`                             | `fieldtype`                                |
| `property_setter` | `doc_type`, `property`, optional `field_name` | `value`, `property_type`                   |
| `document`        | `doctype`, `identity` by name or fields       | Explicit `fields`, including an empty list |
| `singleton`       | `doctype`                                     | Explicit `fields`, including an empty list |

`tables` maps table names to `strategy`, `key` and `fields`. Keys are included in rows and checked for uniqueness. Control fields, Password, read-only fields and known credentials are rejected, including sensitive keys in JSON values. An invalid selection fails entirely without a partial manifest.

Export does not automatically include prerequisites or linked records. IDs and dependencies are local to the file; retain explicit Custom Field dependencies on resources that use them. Names and identities must suit the destination site. The `default` policy preserves logically existing Singles; use `managed` when their values must converge.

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

The CLI reports completed batches, the failure stage and the current batch. Rollback affects only the open transaction. After schema attempts, metadata and preceding writes may remain committed even when DDL fails. The library adds no commit, rollback or compensation to the resource transaction and preserves dependency order. Native hooks and external handlers may also commit; a false `schema_attempted` is not a guarantee of atomicity.

</div>

<div class="admonition tip" markdown>
<p class="admonition-title">Continue from here</p>

See [CI/CD Integration](ci-cd-integration.md#embedded-only-consumers) for a wrapper with explicit transactions, or [troubleshooting](troubleshooting.md) to investigate failures.

</div>

## Machine-readable reports

`format_json_report(plan, operation="plan")` returns a versioned JSON string. The CLI accepts `plan --format json` and `apply --format json`; stdout contains one document and auxiliary output goes to stderr. Text remains the default, with unchanged exit codes.

Values and physical record identities are omitted by default. `--include-values` (or `include_values=True`) includes authorized comparison values, with known credential names redacted recursively. Missing values use `{"present": false}`; JSON null uses `{"present": true, "value": null}`. Decimals retain their precision. Review arbitrary text and code before sharing reports.

Reports include declaration locations, initial/final violations, instability, completed batches and partial execution state. `sources` describes the external sources read, with their groups and [Git revisions](external-sources.md#git-revisions); it is empty without external sources. Completed writes do not establish committed transactions; DDL may already have committed preceding writes. Native exception messages, SQL and tracebacks are excluded. On failure, the CLI also writes the Provisioning error message to stderr; for other exceptions it writes only the exception type. Python operations still raise their original exceptions; use `provisioner.last_plan` to report a failed apply.

Schema defaults are filtered conservatively: Custom Field defaults without an explicit field type and Property Setters for `default` remain redacted even with values enabled. This avoids exposing Password defaults when the report no longer has a live metadata context.

## Offline JSON schemas

`get_schema("manifest")`, `get_schema("selection")`, `get_schema("report")`, `get_schema("source")` (external source descriptor) and `get_schema("sources")` (`bench provisioning sources --format json`) return independent Draft 2020-12 dictionaries (`version=1`). The canonical JSON files ship in wheel/sdist under `frappe_provisioning/schemas/` and are available from the [raw repository](https://raw.githubusercontent.com/DEV-ASSESSORIA-TECH/frappe-provisioning/main/frappe_provisioning/schemas/manifest-v1.schema.json). Replace `manifest` with `selection`, `report`, `source` or `sources` for the other schemas; pin a reviewed Git ref when needed.

Schemas check native resource structure and preserve a generic envelope for external handlers. DocType existence, permissions, dependency resolution, table key relationships and handler rules remain runtime checks. A validator is optional tooling, not a runtime dependency.

## Execution lock

The CLI acquires a MariaDB advisory lock before discovery and planning on `apply`, retaining it through commit or rollback. `--lock-timeout 0` fails immediately when occupied; a finite non-negative timeout permits waiting. Negative or non-finite values are usage errors, rejected before connecting. `plan` and export remain unlocked reads.

The library opts in explicitly:

```python
from frappe_provisioning.api import Provisioner, execution_lock

with execution_lock(timeout=0):
    try:
        provisioner = Provisioner.from_apps("consumer_app")
        result = provisioner.apply()
        frappe.db.commit()
    except BaseException:
        frappe.db.rollback()
        raise
```

Enter before provisioning reads, in an appropriate consumer-owned transaction. The context does not connect, reset transactions, change isolation, commit or roll back. Its name derives from the connected database, shared across consumers and site aliases. MariaDB commits (including DDL) do not release it. Nested contexts release only their own acquisition; connection termination also releases native locks. Unsupported backends, acquisition and release failures fail explicitly.

This is cooperative serialization, not protection against other writers or concurrent changes after verification. MariaDB DDL rollback limits still apply. See [MariaDB GET_LOCK](https://mariadb.com/docs/server/reference/sql-functions/secondary-functions/miscellaneous-functions/get_lock).

## Persistent storage contract

`StateStore` in `frappe_provisioning.state` defines bulk claim reads, atomic reservations and run-scoped settlement. A backend is shared by every consumer of the same site and owns independent state transactions. It must reject conflicting owners atomically and must never commit or roll back the provisioning connection. Claim keys are opaque digests; declaration values are not stored.

The optional app ships `FrappeStateStore` and the restricted `Provisioning Ownership` DocType. Ordinary app installation/migration installs this schema; provisioning never creates it implicitly. The backend initializes an isolated Frappe context with the original user and site, using native permissions and its own connection. Access is restricted to System Managers. A custom library backend must implement the same contract without registering the app.

## Opt-in ownership

Persistence is disabled by default. Set `provisioning_state_backend` to `"frappe"` in the site configuration to use the installed app backend, or pass `store=custom_store` to `Provisioner` / `Provisioner.from_apps()`. An explicit `store=None` disables discovery for that instance. Unknown or unavailable backends fail closed.

Ownership belongs to `Source.app` and covers the whole parent record and its child tables. Managed existing resources require explicit adoption even when unchanged; new managed/default resources acquire ownership only after transaction settlement. Existing default resources remain untouched and unclaimed; validate only reads. Another consumer cannot manage an owned record. Removing or moving a declaration never silently deletes resources or transfers ownership.

The library requires `execution_lock()` before tracked apply reads and through the caller's commit/rollback. Planning never writes state. The CLI supplies that boundary automatically. Native transaction callbacks reconcile reservations after commit/rollback, accounting for DDL that persisted earlier writes. Failed batches and interrupted attempts remain unresolved; explicit administrative adoption is required when ownership cannot be proven. The persistent backend does not commit the consumer connection.

External handlers opt into `ownership_identity(spec)`, `check_adoption(spec)` and `check_recovery(spec)`; they remain compatible without a store. Identities must include a stable logical digest, a physical digest when present, and an incarnation token that changes if the record is replaced. Declaration IDs and file paths are not ownership keys.

When the future physical name is known, the identity also supplies a candidate digest so an absent record cannot be recreated over another consumer’s retained ownership.

An owner may recreate its missing record, retaining the same ownership while updating the incarnation token only after settlement. Failed schema batches stay uncertain even when the record was previously owned.

## History storage capability

`HistoryStore` is an optional public capability alongside `StateStore`. It provides durable run creation, sequential event append, pending-outcome reads and paginated `list_runs()` / `get_run()` queries. `provisioner.history_enabled` indicates backend support; `provisioner.history` rejects unsupported backends explicitly. The native backend uses restricted `Provisioning Run` and `Provisioning Run Event` DocTypes, with independent state transactions. Events are separate records; listing summaries does not load full result payloads. Read queries never recover or modify runs.

If settlement fails while the original provisioning exception is still being handled, the callback adds a sanitized note to that same exception. A settlement failure after a rollback without that active original error is raised explicitly. A settlement failure after a commit is never raised from `commit()`, because the resource changes are already durable: `provisioner.settlement_error` holds it, the affected claims stay reserved and need explicit adoption, and the CLI reports the committed changes with exit status 1.

Within one apply, batches whose ownership keys are already reserved by the same run reuse those reservations instead of reading and writing the state again; the execution lock keeps them stable.

### Recorded execution and transaction outcomes

With a history-capable store, confirmed `apply`, `adopt` and `recover` record the actor, consumers, ordered batch observations and sanitized failures. `last_run_id` identifies the attempt, including failures before a plan exists. `plan`, export and adoption/recovery previews never create history. Backends implementing only `StateStore` remain supported without history.

Apply records `completed` or `failed` independently of `transaction_outcome`. The latter stays `pending` until the caller commits or rolls back while still holding `execution_lock()`. `rolled_back_open_transaction` concerns only the open transaction: `schema_attempted` warns that DDL may have persisted earlier writes. Adoption/recovery use `state_committed` after the independent state transaction. These observations are not proof of atomic resource writes.

Only one tracked operation may await transaction settlement on a connection. The next mutating operation under the execution lock marks abandoned running attempts `interrupted`, with an `unknown` transaction outcome. Completed/failed attempts with an unobserved outcome retain their execution status and receive `unknown`. Reading history never triggers this recovery. Ownership reservations still require explicit adoption or recovery; history does not release them.

```python
if provisioner.history_enabled:
    page = provisioner.history.list_runs(consumer="consumer_app", limit=20)
    detail = provisioner.history.get_run(run_id, limit=100, after=0)
```

Queries return versioned dictionaries validated by `get_schema("history")`. `list_runs` uses `before=page["next_cursor"]`; `get_run` uses `after=detail["next_event_cursor"]`. Limits are 1–200; stop when the cursor is `None`. The native store restricts reads to authorized System Managers. Reports always omit field values, selector values, SQL, tracebacks and native exception messages; enabling values in a CLI report does not enable them in persistent history. Actor names and declaration references remain operational metadata and should be access-controlled.

### History retention

History grows with every confirmed apply, adoption and recovery, including applies without changes. `history.prune_runs(before=..., dry_run=True)` counts runs started before a UTC timestamp (`retention_cutoff(days)` builds one) and deletes them with `dry_run=False`, together with their events. Runs whose transaction outcome is still `pending` are never removed. The native store requires delete permission on both history DocTypes, granted to System Manager, and deletes in bounded independent transactions.

Set `provisioning_history_retention_days` (a whole number, at least 1) in the site configuration to prune automatically: each confirmed apply, adoption or recovery removes older settled runs under the execution lock before recording its own run. Retention is off by default. A backend without `prune_runs()` keeps working until retention is configured, then fails explicitly.

# Concepts

Terms used in code, tests and documentation. Use these words and no synonyms. Add a term here before using it in code.

## Terms

| Term              | Meaning                                                                                                                                               |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Consumer app      | A Frappe app that supplies manifests and handlers through hooks or explicit configuration.                                                            |
| Manifest          | A file that declares resources. Shipped by a consumer app.                                                                                            |
| Resource          | One unit of configuration declared in a manifest, such as a custom field or a document.                                                               |
| Resource type     | The kind of a resource. Each resource type has exactly one handler.                                                                                   |
| Resource ID       | An optional app-scoped identifier of a declaration, independent of its handler key.                                                                   |
| Dependency        | An explicit prerequisite identified by a resource ID.                                                                                                 |
| Document identity | A name or field combination used to locate a document, independent of the declaration ID.                                                             |
| Admission         | Explicit configuration permitting a DocType for the document handler; grants no native permissions.                                                   |
| Single            | A DocType with one logical document identified by its DocType name, including before values are persisted.                                            |
| Child table       | A parent field containing child documents saved through the parent ORM lifecycle.                                                                     |
| Row key           | One or several ordinary child fields that identify a row within its table and parent.                                                                 |
| Table strategy    | Explicit replace, merge or append semantics, independent of the resource policy.                                                                      |
| Key               | The string that identifies a resource among the resources of its type, built by the handler from the spec.                                            |
| Spec              | The attributes of a resource, as declared in the manifest.                                                                                            |
| Source            | Where a resource is declared: app, manifest path and position (`app:path#index`).                                                                     |
| Handler           | The code that reads, creates, updates and deletes the resources of one resource type.                                                                 |
| Policy            | The rule that decides what a handler does with a resource that already exists on the site.                                                            |
| Comparison        | Handler-defined equality rules that produce differences between declared and current fields.                                                          |
| Missing           | An absent field, distinct from an explicit null in structured comparison.                                                                             |
| Change            | What a plan does with one resource: an action and the differences found.                                                                              |
| Action            | `create`, `update`, `unchanged` or `violation`.                                                                                                       |
| Violation         | A resource whose policy only allows checking, and which does not match the site.                                                                      |
| Unstable          | A managed resource that differs after apply, including initially unchanged resources, or a resource created by the apply that differs or disappeared. |
| Applied           | A write from a completed execution batch, independent of commit status.                                                                               |
| Planning effect   | A handler's description of a planned schema write, visible to dependent resources while planning.                                                     |
| Plan              | The list of changes needed to make the site match the manifests. Computing a plan changes nothing.                                                    |
| Apply             | Executing a plan on the site.                                                                                                                         |
| Ownership         | The record that a resource is managed by Frappe Provisioning, and by which consumer app.                                                              |
| Drift             | A difference between a manifest and the site.                                                                                                         |

## How they relate

```mermaid
flowchart TD
    accTitle: Resource declarations
    accDescr: Consumer apps declare manifests and handlers through hooks or explicit configuration. Manifests contain resources and each resource type has one handler.
    app["Consumer app"] -->|configuration| manifests["Manifests"]
    app -->|configuration| handlers["Handlers"]
    manifests -->|contain| resources["Resources<br/>type + policy + optional ID/dependencies"]
    handlers -->|one per| types["Resource type"]
```

```mermaid
flowchart TD
    accTitle: Planning and applying
    accDescr: Manifests and site state are compared to produce a plan and identify drift. Applying the plan changes the site.
    inputs["Manifests + site"] --> plan["Plan"]
    inputs --> drift["Drift"]
    plan --> apply["Apply"]
    apply --> changes["Site changes"]
```

- A consumer app declares manifests and handlers; embedded integrations choose when to call the public API.
- The engine receives explicit sources and handlers; the Frappe adapter reads selected installed consumers.
- The managed policy updates matching existing resources without ownership tracking.

Execution state records observed progress and the active batch; it does not establish transaction durability.

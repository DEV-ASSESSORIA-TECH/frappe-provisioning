# Concepts

Terms used in code, tests and documentation. Use these words and no synonyms. Add a term here before using it in code.

## Terms

| Term | Meaning |
|---|---|
| Consumer app | A Frappe app that declares manifests or handlers through its hooks. |
| Manifest | A file that declares resources. Shipped by a consumer app. |
| Resource | One unit of configuration declared in a manifest, such as a custom field or a document. |
| Resource type | The kind of a resource. Each resource type has exactly one handler. |
| Resource ID | An optional app-scoped identifier of a declaration, independent of its handler key. |
| Dependency | An explicit prerequisite identified by a resource ID. |
| Key | The string that identifies a resource among the resources of its type, built by the handler from the spec. |
| Spec | The attributes of a resource, as declared in the manifest. |
| Source | Where a resource is declared: app, manifest path and position (`app:path#index`). |
| Handler | The code that reads, creates, updates and deletes the resources of one resource type. |
| Policy | The rule that decides what a handler does with a resource that already exists on the site. |
| Comparison | Handler-defined equality rules that produce differences between declared and current fields. |
| Missing | An absent field, distinct from an explicit null in structured comparison. |
| Change | What a plan does with one resource: an action and the differences found. |
| Action | `create`, `update`, `unchanged` or `violation`. |
| Violation | A resource whose policy only allows checking, and which does not match the site. |
| Unstable | A written resource that still differs from the manifest, because the site changed a declared value on save. |
| Plan | The list of changes needed to make the site match the manifests. Computing a plan changes nothing. |
| Apply | Executing a plan on the site. |
| Ownership | The record that a resource is managed by Frappe Provisioning, and by which consumer app. |
| Drift | A difference between a manifest and the site. |

## How they relate

```
Consumer app ──hooks──▶ Manifests ──contain──▶ Resources (type + policy + optional ID/dependencies)
             └─hooks──▶ Handlers ──one per──▶ Resource type

Manifests + site ──▶ Plan ──▶ Apply ──▶ site changes
Manifests + site ──▶ Drift
```

- A consumer app never calls the engine. It only declares manifests and handlers.
- The engine never knows a consumer app. It reads what installed apps declare.
- The managed policy updates matching existing resources without ownership tracking.

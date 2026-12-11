# Concepts

Terms used in code, tests and documentation. Use these words and no synonyms. Add a term here before using it in code.

## Terms

| Term | Meaning |
|---|---|
| Consumer app | A Frappe app that declares manifests or handlers through its hooks. |
| Manifest | A file that declares resources. Shipped by a consumer app. |
| Resource | One unit of configuration declared in a manifest, such as a custom field or a document. |
| Resource type | The kind of a resource. Each resource type has exactly one handler. |
| Handler | The code that reads, creates, updates and deletes the resources of one resource type. |
| Policy | The rule that decides what a handler does with a resource that already exists on the site. |
| Plan | The list of changes needed to make the site match the manifests. Computing a plan changes nothing. |
| Apply | Executing a plan on the site. |
| Ownership | The record that a resource is managed by Frappe Provisioning, and by which consumer app. |
| Drift | A difference between a manifest and the site. |

## How they relate

```
Consumer app ──hooks──▶ Manifests ──contain──▶ Resources (type + policy)
             └─hooks──▶ Handlers ──one per──▶ Resource type

Manifests + site ──▶ Plan ──▶ Apply ──▶ site changes + ownership records
Manifests + site ──▶ Drift
```

- A consumer app never calls the engine. It only declares manifests and handlers.
- The engine never knows a consumer app. It reads what installed apps declare.
- Only owned resources can be updated or removed by a policy that overwrites or deletes.

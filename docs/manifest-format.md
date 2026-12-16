# Manifest format

A manifest is a JSON file shipped by a consumer app.

<div class="admonition tip" markdown>
<p class="admonition-title">Reading a declaration</p>

`type` selects the handler, `policy` determines how to react to current state, and `spec` defines the configuration. Use `id` and `depends_on` for explicit prerequisites.

</div>

## Declaring manifests

In the consumer app's `hooks.py`:

```python title="consumer_app/hooks.py"
provisioning_manifests = ["manifests"]
```

Each entry is a path relative to the app's package directory (the directory that contains `hooks.py`):

- a directory: every `*.json` file in it, in name order, not recursive;
- a file: that file.

Paths must be strings and stay inside the app's package directory. Each discovered file is resolved and checked during discovery and before reading, including symbolic links inside directories. Files are read as UTF-8.

Apps are read in installation order.

Manifests can also live outside any app, in a directory listed by the site configuration. See [external sources](external-sources.md) for the descriptor, recursive groups and repository conventions.

## Structure

```json title="manifests/example.json"
{
	"policy": "managed",
	"resources": [
		{
			"type": "<resource type>",
			"policy": "default",
			"spec": {}
		}
	]
}
```

| Attribute    | Level    | Required                  | Meaning                                                                       |
| ------------ | -------- | ------------------------- | ----------------------------------------------------------------------------- |
| `resources`  | manifest | yes                       | List of resources.                                                            |
| `policy`     | manifest | no                        | Policy for resources that do not set one.                                     |
| `type`       | resource | yes                       | Resource type. Must have a registered handler.                                |
| `policy`     | resource | if the manifest sets none | Policy for this resource.                                                     |
| `spec`       | resource | yes                       | Attributes of the resource. Their meaning is defined by the handler.          |
| `id`         | resource | no                        | App-scoped declaration ID; independent of the handler key.                    |
| `depends_on` | resource | no                        | List of prerequisite IDs; see [dependencies](#resource-ids-and-dependencies). |

Unknown attributes are errors.

## Policies

| Policy     | Resource missing | Resource differs                | Resource matches |
| ---------- | ---------------- | ------------------------------- | ---------------- |
| `default`  | create           | nothing                         | nothing          |
| `managed`  | create           | update the differing attributes | nothing          |
| `validate` | violation        | violation                       | nothing          |

Handlers define [comparison rules](architecture.md#comparison). The shipped handlers compare declared non-identity attributes as text, with `null` equal to `""` and `true` equal to `1`.

## Validation

All manifests are validated before anything is planned. Every error is reported at once, with its source (`app:path#index`). A manifest is invalid when it:

- is not valid JSON or not a JSON object;
- has unknown attributes;
- uses an unknown resource type or policy;
- has a spec the handler rejects (see each handler's identity rules);
- declares a resource already declared elsewhere (same type and key).

## Resource IDs and dependencies

An optional `id` identifies a declaration within its consumer app, across manifests and resource types. It does not replace the handler key or the document name.

- IDs start with an ASCII letter or number; remaining characters are ASCII letters, numbers, `_`, `-` or `.`.
- `depends_on` is an optional list of IDs. An unqualified ID belongs to the declaring app; `app:id` targets another app or [external source](external-sources.md#name).
- Targets must declare an explicit ID. IDs are unique per app.
- Repeated targets (including qualified/unqualified aliases), missing targets, self-dependencies and cycles are errors.
- Every loaded resource participates, including unchanged and validate-only resources. A violation blocks the complete apply.

```json title="manifests/review.json"
{
  "policy": "managed",
  "resources": [
    {
      "type": "custom_field",
      "id": "review_note",
      "spec": {
        "dt": "ToDo",
        "fieldname": "review_note",
        "fieldtype": "Small Text",
        "label": "Review Note"
      }
    },
    {
      "type": "property_setter",
      "id": "review_note_label",
      "depends_on": ["review_note"],
      "spec": {
        "doc_type": "ToDo",
        "field_name": "review_note",
        "property": "label",
        "value": "Internal Review"
      }
    }
  ]
}
```

The complete graph is validated before handlers read resource state. Dependencies take precedence over handler order. Among ready resources, the engine orders by handler order, resource type and declaration position.

Dependencies guarantee execution order; they do not make schema available during initial manifest validation. Specs retain literal values.

## Schema-aware dependencies

A document or Singleton can use Custom Fields declared in its direct or transitive `depends_on` ancestors. The DocType still requires admission. For example, admit `ToDo` before using this manifest:

```json title="manifests/schema.json"
{
  "policy": "managed",
  "resources": [
    {
      "id": "marker-field",
      "type": "custom_field",
      "spec": {"dt": "ToDo", "fieldname": "provisioning_marker", "fieldtype": "Data", "label": "Marker"}
    },
    {
      "type": "document",
      "depends_on": ["marker-field"],
      "spec": {
        "doctype": "ToDo",
        "identity": {"name": "provisioning-example"},
        "fields": {"description": "Example", "provisioning_marker": "configured"}
      }
    }
  ]
}
```

`plan()` overlays the schema in memory. It does not insert Custom Fields, alter tables, change cached metadata or commit. Only schema resources whose policy plans a create or update contribute effects; `default` preserves existing definitions. Unrelated declarations and handler order do not grant schema visibility. The same rules apply to parent table fields and child data fields.

Planned Property Setters in the dependency ancestry affect metadata checks, including read-only fields and permission levels. Native DocType and field permissions remain mandatory. Projected permission levels cannot authorize reading an existing field that is currently unreadable; apply that permission change separately. Persisted and planned Property Setters retain their native precedence over Custom Field attributes. A plan is not a dry run of controllers or DDL; native validation can still reject an apply.

Document identifiers and child row keys require existing fields with the same storage type. Changing the storage type of an existing managed field, or changing the child DocType of an existing table, requires a separate schema application. The planner rejects these combinations before writing.

After a schema batch, apply rereads remaining batches using real metadata and stored values before writing. This accounts for schema defaults and native normalization. `Plan.changes` describes the original prediction; `Plan.applied` incrementally lists completed batch writes, not confirmed commits; `Plan.unstable` checks them. When the two differ, the apply report lists the applied writes after the plan. A violation detected during this reread stops the remaining batches and names the resources. Two resources that resolve to the same target after the reread fail before their batch is written.

When a dependency is a violation, a dependent resource whose read fails reports that dependency with the error. A plan with violations applies nothing.

MariaDB DDL can commit preceding writes as well as schema changes. A later failure does not roll back those commits. The caller owns the transaction and recovery; neither library mode nor the app promises an atomic schema-and-data operation.

See [execution diagnostics](api.md#execution-diagnostics) for failure stages, incomplete batches and rollback limits.

<div class="admonition tip" markdown>
<p class="admonition-title">Continue from here</p>

Choose a [resource type](resource-types.md) to fill in `spec`, or adapt a [recipe manifest](recipes.md).

</div>

## Offline JSON schemas

Manifests and export selections accept an optional `$schema` string for editor support. It is an annotation: the engine never downloads it or performs remote validation. See the [schema API](api.md#offline-json-schemas).

Custom Field manifests may omit `fieldtype` for existing defaults and partial updates; export selections still require it for portable reconstruction.

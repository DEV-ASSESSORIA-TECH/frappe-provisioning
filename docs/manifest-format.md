# Manifest format

A manifest is a JSON file shipped by a consumer app.

## Declaring manifests

In the consumer app's `hooks.py`:

```python
provisioning_manifests = ["manifests"]
```

Each entry is a path relative to the app's package directory (the directory that contains `hooks.py`):

- a directory: every `*.json` file in it, in name order, not recursive;
- a file: that file.

Paths must be strings and stay inside the app's package directory. Each discovered file is resolved and checked during discovery and before reading, including symbolic links inside directories. Files are read as UTF-8.

Apps are read in installation order.

## Structure

```json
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
- `depends_on` is an optional list of IDs. An unqualified ID belongs to the declaring app; `app:id` targets another app.
- Targets must declare an explicit ID. IDs are unique per app.
- Repeated targets (including qualified/unqualified aliases), missing targets, self-dependencies and cycles are errors.
- Every loaded resource participates, including unchanged and validate-only resources. A violation blocks the complete apply.

```json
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

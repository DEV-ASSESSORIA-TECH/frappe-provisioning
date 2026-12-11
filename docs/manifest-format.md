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

Paths must be strings and stay inside the app's package directory. Files are read as UTF-8.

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

| Attribute | Level | Required | Meaning |
|---|---|---|---|
| `resources` | manifest | yes | List of resources. |
| `policy` | manifest | no | Policy for resources that do not set one. |
| `type` | resource | yes | Resource type. Must have a registered handler. |
| `policy` | resource | if the manifest sets none | Policy for this resource. |
| `spec` | resource | yes | Attributes of the resource. Their meaning is defined by the handler. |

Unknown attributes are errors.

## Policies

| Policy | Resource missing | Resource differs | Resource matches |
|---|---|---|---|
| `default` | create | nothing | nothing |
| `managed` | create | update the differing attributes | nothing |
| `validate` | violation | violation | nothing |

Only attributes present in the spec are compared. Values are compared as text, with `null` equal to `""` and `true` equal to `1`.

## Validation

All manifests are validated before anything is planned. Every error is reported at once, with its source (`app:path#index`). A manifest is invalid when it:

- is not valid JSON or not a JSON object;
- has unknown attributes;
- uses an unknown resource type or policy;
- has a spec the handler rejects (identity attributes must be non-empty strings);
- declares a resource already declared elsewhere (same type and key).

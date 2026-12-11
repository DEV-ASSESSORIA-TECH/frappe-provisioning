# Resource types

Resource types shipped with Frappe Provisioning. Consumer apps can register more (see [architecture.md](architecture.md#handlers)).

## `custom_field`

A Custom Field. The spec uses the attributes of the Custom Field DocType.

| Attribute | Required | Meaning |
|---|---|---|
| `dt` | yes | DocType that receives the field. Identity. |
| `fieldname` | yes | Field name, lowercase. Identity. |
| any other Custom Field attribute | no | `label`, `fieldtype`, `options`, `insert_after`, `reqd`, `hidden`, ... |

- Key: `<dt>-<fieldname>`, the name of the Custom Field document.
- Applied before other resource types (`order` 10).
- Created fields are marked `is_system_generated`.
- `doctype`, `name` and `is_system_generated` cannot be declared.
- A fieldname that is a standard field of the DocType is an error when planning.
- Creating a field alters the DocType's table. On MariaDB this commits the transaction.

```json
{
	"type": "custom_field",
	"policy": "managed",
	"spec": {
		"dt": "ToDo",
		"fieldname": "review_note",
		"fieldtype": "Small Text",
		"label": "Review Note",
		"insert_after": "description"
	}
}
```

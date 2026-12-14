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
- Default handler order: 10. Explicit dependencies take precedence.
- Created fields are marked `is_system_generated`.
- `doctype`, `name` and `is_system_generated` cannot be declared.
- A fieldname that is a standard field of the DocType is an error when planning.
- Attribute values are strings, numbers, booleans or null.
- Each contiguous custom-field batch is written first; then each affected DocType's table is altered once. On MariaDB the alteration commits the transaction.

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

## `property_setter`

A Property Setter: overrides one property of a DocType, or of one of its fields.

| Attribute | Required | Meaning |
|---|---|---|
| `doc_type` | yes | DocType. Identity. |
| `field_name` | no | Field. Identity. Without it, the property belongs to the DocType. |
| `property` | yes | Property name, as in the DocField or DocType definition. Identity. |
| `value` | yes | Value. Compared as text. |
| `property_type` | no | Field type of the property. Defaults to the type in the DocField or DocType definition. |

- Key: `<doc_type>-<field_name or "main">-<property>`, the name of the Property Setter document.
- Default handler order: 20, after custom fields unless dependencies override it, so a manifest can set properties of the custom fields it declares.
- Created property setters are marked `is_system_generated`.
- `value` is a string, number, boolean or null.
- An existing property setter is found by `doc_type`, `field_name` and `property`, or by its name.
- `row_name` (properties of DocType links, actions and states) is not supported.

```json
{
	"type": "property_setter",
	"policy": "managed",
	"spec": {"doc_type": "ToDo", "field_name": "description", "property": "reqd", "value": 1}
}
```

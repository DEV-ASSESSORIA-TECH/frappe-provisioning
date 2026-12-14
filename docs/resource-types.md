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

## `document`

Creates and partially configures ordinary documents through native ORM `insert()` and `save()`.

Consumer apps admit DocTypes through `provisioning_document_doctypes` in `hooks.py`. Lists from installed apps are combined; no DocType is admitted by default. Admission does not grant permissions.

```python
provisioning_document_doctypes = ["Role"]
```

```json
{
  "type": "document",
  "id": "reviewer_role",
  "policy": "managed",
  "spec": {
    "doctype": "Role",
    "identity": {"fields": {"role_name": "Document Reviewer"}},
    "fields": {"desk_access": 1}
  }
}
```

| Attribute | Required | Meaning |
|---|---|---|
| `doctype` | yes | An admitted, stored parent DocType. Singles, child DocTypes and virtual DocTypes are rejected. |
| `identity` | yes | Exactly one of `{"name": "..."}` or a nonempty `{"fields": {...}}`. |
| `fields` | yes | Object of ordinary fields to manage; an empty object is allowed. |

### Identity and execution

- Key: a deterministic JSON encoding of the DocType and identity. Declaration IDs remain independent.
- Default handler order: 100. Explicit dependencies take precedence.
- An explicit name is passed to native `insert(set_name=...)`. Field identifiers may use one or several scalar fields, including generated-name DocTypes. Zero matches means missing; one means found; multiple matches fail.
- Identifier fields cannot be null, empty, arrays or objects. JSON, Code and Text Editor fields cannot identify documents.
- On creation, identifier fields join `fields`. A conflicting duplicate value is invalid. Existing identifiers are excluded from updates.
- Lookup checks DocType read permission, then finds up to two global matches and checks each document's read permission. An inaccessible match fails instead of appearing missing.
- Field read permissions are checked before values enter reports. Native create/write permissions and lifecycle validation remain active. No ignore-permission, ignore-link or ignore-mandatory flags are set.
- Only differing declared non-identity fields are updated. Omitted fields and existing child rows remain intact. Policy and stability rules are unchanged.
- A document appearing before creation or disappearing before update causes an error. Identity lookup does not add uniqueness constraints or serialize simultaneous provisioning runs.

### Fields and comparison

Only existing, writable, nonvirtual data fields are accepted. Unknown fields, control metadata (`name`, `docstatus`, `owner`, timestamps, parent pointers and private attributes), read-only fields, Password fields, layout fields and tables are rejected.

| Field types | Declared values and comparison |
|---|---|
| Data, Small Text, Text, Long Text, Text Editor, Markdown Editor, HTML Editor, Code, Select, Link, Dynamic Link, Attach, Attach Image, Signature, Color, Barcode, Autocomplete, Phone, Icon | Strings or null; no scalar stringification. |
| Int, Long Int | Integral JSON numbers or null; numeric storage is normalized. |
| Float, Currency, Percent, Duration, Rating | Finite JSON numbers or null; native decimal storage is normalized to numbers. |
| Check | Boolean, 0, 1 or null; null normalizes to 0. |
| Date | ISO date string or null. |
| Datetime | Timezone-free ISO datetime string or null; `T` and space separators compare equally. |
| Time | Timezone-free ISO time string within one day, or null. |
| JSON | Any finite, typed JSON value; stored JSON text is decoded. Object key order is irrelevant, list order matters, and a declared value replaces the complete field. |

Numeric nulls normalize to zero for comparison. Save-time rounding, sanitization and controller changes are reported by the stability check when values still differ.

Structural validation runs while loading manifests. Admission, field metadata, value types and read permissions are checked during planning, after dependency-graph validation and before writes; they are checked again when applying. Native mandatory, link, select and controller validations execute on insert/save. A read-only plan does not simulate those hooks.

A field must exist in the site's schema when planning. Dependencies do not make fields declared by the same run available to this initial schema check. See [schema-aware planning](roadmap.md#engine) and [child-table strategies](roadmap.md#resource-types) for pending capabilities.

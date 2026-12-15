# Resource types

Resource types shipped with Frappe Provisioning. Consumer apps can register more (see [architecture.md](architecture.md#handlers)).

<div class="grid" markdown>

<div class="card" markdown>

**Custom Field**

Add a field to an existing DocType.

[`custom_field`](#custom_field)

</div>

<div class="card" markdown>

**Property Setter**

Override a field or DocType property.

[`property_setter`](#property_setter)

</div>

<div class="card" markdown>

**Document**

Create or reconcile a record and its child tables.

[`document`](#document)

</div>

<div class="card" markdown>

**Single**

Configure fields of a single-document DocType.

[`singleton`](#singleton)

</div>

</div>

## `custom_field`

A Custom Field. The spec uses the attributes of the Custom Field DocType.

| Attribute                        | Required | Meaning                                                                |
| -------------------------------- | -------- | ---------------------------------------------------------------------- |
| `dt`                             | yes      | DocType that receives the field. Identity.                             |
| `fieldname`                      | yes      | Field name, lowercase. Identity.                                       |
| any other Custom Field attribute | no       | `label`, `fieldtype`, `options`, `insert_after`, `reqd`, `hidden`, ... |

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

| Attribute       | Required | Meaning                                                                                                                                                    |
| --------------- | -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `doc_type`      | yes      | DocType. Identity.                                                                                                                                         |
| `field_name`    | no       | Field. Identity. Without it, the property belongs to the DocType.                                                                                          |
| `property`      | yes      | Property name, as in the DocField or DocType definition. Identity.                                                                                         |
| `value`         | yes      | Value. Compared as text.                                                                                                                                   |
| `property_type` | no       | Field type of the property. Defaults to the type in the DocField or DocType definition. Null and empty mean unspecified and do not clear an existing type. |

- Key: `<doc_type>-<field_name or "main">-<property>`, the name of the Property Setter document.
- Default handler order: 20, after custom fields unless dependencies override it, so a manifest can set properties of the custom fields it declares.
- Created property setters are marked `is_system_generated`.
- `value` is a string, number, boolean or null.
- An existing property setter is found by `doc_type`, `field_name` and `property`, or by its name.
- `row_name` (properties of DocType links, actions and states) is not supported.
- Storage properties of a field (`fieldtype`, `length`, `precision`, `default`, `unique`, `search_index`) define its column and indexes. Each contiguous batch writes its property setters, then alters once each table whose effective column definition changed. On MariaDB the alteration commits the transaction. Batches without such a change alter nothing.
- A field type change must stay within a group that Customize Form allows (`Data` and `Small Text`, `Currency`, `Float` and `Percent`, ...). A field type or `length` that narrows the column fails while stored values are longer than the new length, counted in characters. These checks run while planning and again before the batch is written.
- Frappe versions whose Property Setter creation deletes every Property Setter of the DocType with the same property also delete field and row setters when a DocType setter is created. On those versions, creating a DocType setter fails while planning if such setters exist, and lists them. Detection uses the native deletion function, not the version number.

```json
{
	"type": "property_setter",
	"policy": "managed",
	"spec": {"doc_type": "ToDo", "field_name": "description", "property": "reqd", "value": 1}
}
```

## `document`

Creates and partially configures ordinary documents through native ORM `insert()` and `save()`.

<div class="admonition note" markdown>
<p class="admonition-title">Admission is not permission</p>

Consumer apps admit DocTypes through `provisioning_document_doctypes` in `hooks.py`. `Provisioner.from_apps()` combines admission from selected apps only; explicit handlers receive admission through `default_handlers(admitted_doctypes=...)`. No DocType is admitted by default. Admission does not grant permissions.

</div>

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

| Attribute  | Required | Meaning                                                                                        |
| ---------- | -------- | ---------------------------------------------------------------------------------------------- |
| `doctype`  | yes      | An admitted, stored parent DocType. Singles, child DocTypes and virtual DocTypes are rejected. |
| `identity` | yes      | Exactly one of `{"name": "..."}` or a nonempty `{"fields": {...}}`.                            |
| `fields`   | yes      | Object of ordinary fields to manage; an empty object is allowed.                               |
| `tables`   | no       | Explicit child-table strategies; see [child tables](#child-tables).                            |

### Identity and execution

- Key: a deterministic JSON encoding of the DocType and identity. Declaration IDs remain independent. Existing documents resolved by multiple declarations are rejected before writes, including aliases using different selectors or policies.
- Default handler order: 100. Explicit dependencies take precedence.
- An explicit name is passed to native `insert(set_name=...)`. Field identifiers may use one or several scalar fields, including generated-name DocTypes. Zero matches means missing; one means found; multiple matches fail.
- Identifier fields cannot be null, empty, arrays or objects. JSON, Code and Text Editor fields cannot identify documents.
- On creation, identifier fields join `fields`. A conflicting duplicate value is invalid. Existing identifiers are excluded from updates.
- Lookup checks DocType read permission, then finds up to two global matches and checks each document's read permission. An inaccessible match fails instead of appearing missing.
- Field read permissions are checked before values enter reports. Native create/write permissions and lifecycle validation remain active. No ignore-permission, ignore-link or ignore-mandatory flags are set.
- Only differing declared non-identity fields are updated. Omitted fields and omitted tables remain intact. Policy and stability rules are unchanged.
- A document appearing before creation or disappearing before update causes an error. Identity lookup does not add uniqueness constraints or serialize simultaneous provisioning runs.

### Fields and comparison

Only writable, nonvirtual data fields present in the effective planning schema are accepted. Unknown fields, control metadata (`name`, `docstatus`, `owner`, timestamps, parent pointers and private attributes), read-only fields, Password fields and layout fields are rejected. Tables use the separate `tables` attribute.

| Field types                                                                                                                                                                                | Declared values and comparison                                                                                                                                   |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Data, Small Text, Text, Long Text, Text Editor, Markdown Editor, HTML Editor, Code, Select, Link, Dynamic Link, Attach, Attach Image, Signature, Color, Barcode, Autocomplete, Phone, Icon | Strings or null; no scalar stringification.                                                                                                                      |
| Int (including native bigint length)                                                                                                                                                       | Integral JSON numbers or null; numeric storage is normalized.                                                                                                    |
| Float, Currency, Percent, Duration, Rating                                                                                                                                                 | Finite JSON numbers or null; native decimal storage is compared with Decimal precision.                                                                          |
| Check                                                                                                                                                                                      | Boolean, 0, 1 or null; null normalizes to 0.                                                                                                                     |
| Date                                                                                                                                                                                       | ISO date string or null.                                                                                                                                         |
| Datetime                                                                                                                                                                                   | Timezone-free ISO datetime string or null; `T` and space separators compare equally.                                                                             |
| Time                                                                                                                                                                                       | Timezone-free ISO time string within one day, or null.                                                                                                           |
| JSON                                                                                                                                                                                       | Any finite, typed JSON value; stored JSON text is decoded. Object key order is irrelevant, list order matters, and a declared value replaces the complete field. |

Numeric storage reads use authorized, scoped text projections to avoid driver float conversion before Decimal comparison. Writes still use ORM insert/save; native rounding is reported as instability.

Numeric nulls and empty stored numeric strings normalize to zero for comparison. Numeric strings loaded from storage are parsed; manifests still require JSON numbers. Save-time rounding, sanitization and controller changes are reported by the stability check when values still differ.

Structural validation runs while loading manifests. Admission, field metadata, value types and read permissions are checked during planning, after dependency-graph validation and before writes; they are checked again when applying. Native mandatory, link, select and controller validations execute on insert/save. A read-only plan does not simulate those hooks.

A field can exist on the site or be declared by a `custom_field` resource in an explicit dependency ancestor. Planned `property_setter` changes from those ancestors also affect validation. See [schema-aware dependencies](manifest-format.md#schema-aware-dependencies) for scope and limits.

### Child tables

Declare tables in optional `spec.tables`, separately from `fields`. This fragment manages the writable `User.block_modules` table:

```json
{
  "tables": {
    "block_modules": {
      "strategy": "merge",
      "key": ["module"],
      "rows": [{"module": "Core"}]
    }
  }
}
```

Each table requires `strategy`, a nonempty `key` list and a `rows` list. Keys identify rows within that table and parent; several key fields form a composite identity. Every declared and existing row must have non-null, nonempty scalar key values. Duplicate normalized keys on either side are errors before writes.

| Strategy  | Existing rows                                                                  | Missing rows | Order                                               |
| --------- | ------------------------------------------------------------------------------ | ------------ | --------------------------------------------------- |
| `replace` | Removes rows absent from the manifest; updates declared fields of matched rows | Adds         | Manifest order                                      |
| `merge`   | Updates declared fields of matched rows; preserves undeclared rows             | Adds         | Existing order; new rows appended in manifest order |
| `append`  | Preserves matched rows, including differing declared values                    | Adds         | Existing order; new rows appended in manifest order |

- No strategy is inferred. An omitted table is untouched. Empty `rows` clears only with explicit `replace`; it does nothing with `merge` or `append`.
- Matched rows retain their native names and undeclared attributes, including under `replace`. Keys are not updated; a changed key denotes another row.
- Both `Table` and `Table MultiSelect` use the child DocType from field metadata. Child DocTypes need no separate admission entry and cannot be provisioned directly.
- Tables and declared child fields must be writable, stored and readable. Parent field permission levels and child field permissions inherited from the parent are checked. Nested tables, private/control fields and unsupported types are rejected.
- `name`, `idx`, `parent`, `parenttype` and `parentfield` are framework-managed. Selectors use ordinary fields, not generated row names.
- A field cannot appear in both `fields` and `tables`. Scalar JSON lists remain complete JSON values and do not invoke table strategies.
- `default` preserves an existing parent and its tables. `managed` applies the strategy; `validate` checks its required result. For `append`, existing-row value differences are neither updates nor violations.
- Reports show additions, declared-field changes, removals and replacement order using row keys. Unmanaged attributes are excluded.
- Creation, update and stability checks use the same reconciler. The handler rereads the parent when applying, edits its child objects and performs one parent insert/save. Native mandatory, link, select and controller validations apply to children.
- The ORM controls concurrency from the apply-time read. A plan does not reserve rows or provide snapshot isolation; an explicit `replace` remains authoritative over the table read during application.

Parent table fields and child data fields can be supplied by explicit schema dependencies. Child row keys must already exist with the same storage type. Native controller changes to managed values or replacement order are reported as instability.

## `singleton`

Configures a stored Single DocType through `frappe.get_doc(doctype)` and one native `save()`. Admission uses the same `provisioning_document_doctypes` hook as `document`.

```python
provisioning_document_doctypes = ["Print Settings"]
```

```json
{
  "type": "singleton",
  "id": "print_settings",
  "policy": "managed",
  "spec": {
    "doctype": "Print Settings",
    "fields": {"with_letterhead": 1}
  }
}
```

- Key: the DocType name. No `identity` attribute is accepted. Duplicate declarations for the same Single fail across manifests and apps.
- Only stored Singles are accepted. Ordinary, child and virtual DocTypes are rejected.
- `fields` is required and can be empty; optional `tables` uses the same [child-table contract](#child-tables).
- The handler reuses document field validation, normalization, row reconciliation, native read/write permissions and stability checks.
- A Single logically exists even without entries in storage. Planning loads its native defaults without saving.
- `managed` updates differing declared fields and tables; `validate` reports violations; `default` preserves the existing logical Single, including when storage is empty. There is no create action.
- Omitted fields and tables survive. All scalar and child changes share one parent save and the caller's transaction; the handler never commits.
- Native controllers may change values or have side effects. The same stability and transaction limits as documents apply.

## Schema record read permissions

Custom Field and Property Setter planning requires native DocType read permission before lookup. Existing records require document read permission and read access to every consulted field, including internally used `property_type`. An inaccessible record raises `PermissionError`; it is never treated as missing. Native insert/save permissions remain mandatory. Ownership is independent of these checks and remains in the roadmap.

Property Setter properties must exist in the native DocField or DocType definition even when `property_type` is explicit. A field target must exist in the planning schema: a future Custom Field requires an explicit dependency ancestor. The actual target is checked again before create/update; invalid declarations cannot silently produce unused setters.

<div class="admonition tip" markdown>
<p class="admonition-title">Continue from here</p>

Choose a [recipe manifest](recipes.md), or consult [troubleshooting](troubleshooting.md) if a declaration is rejected.

</div>

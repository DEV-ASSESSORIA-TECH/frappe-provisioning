# Recipes

These manifests use native handlers. Register the manifest directory as in the [Quick Start](quick-start.md); each example is a separate choice, not a set of manifests to load together. Test on a disposable site and use the [resource reference](resource-types.md) for the complete contract.

## Set a property on a declared Custom Field

```json
{
  "policy": "managed",
  "resources": [
    {
      "id": "review_note",
      "type": "custom_field",
      "spec": {
        "dt": "ToDo",
        "fieldname": "custom_review_note",
        "fieldtype": "Small Text",
        "label": "Review Note"
      }
    },
    {
      "type": "property_setter",
      "depends_on": ["review_note"],
      "spec": {
        "doc_type": "ToDo",
        "field_name": "custom_review_note",
        "property": "bold",
        "value": 1
      }
    }
  ]
}
```

The dependency makes the planned field available while validating the Property Setter. A handler's default priority alone does not provide dependency-scoped schema. Native permissions and valid property names remain mandatory.

## Seed a record while preserving later edits

Admit `Role` in `provisioning_document_doctypes`:

```json
{
  "resources": [
    {
      "type": "document",
      "policy": "default",
      "spec": {
        "doctype": "Role",
        "identity": {"fields": {"role_name": "Provisioning Reviewer"}},
        "fields": {"desk_access": 1}
      }
    }
  ]
}
```

The unique role name locates the record. An existing record is preserved, including its declared values. Change the policy to `managed` only when subsequent applies should reconcile those values. Use `validate` when the record must already exist and match.

## Configure a Single

Admit `Print Settings`. Changing a Single affects the site, so choose the values deliberately:

```json
{
  "resources": [
    {
      "type": "singleton",
      "policy": "managed",
      "spec": {
        "doctype": "Print Settings",
        "fields": {"with_letterhead": 1}
      }
    }
  ]
}
```

Only `with_letterhead` is managed. A Single logically exists even before values are persisted; `default` therefore preserves it instead of initializing it.

## Merge a child table

Admit `User`. This example uses the existing `Administrator` only on a disposable site; choose an existing test user when adapting it. Only the table is managed, not credentials or identity fields:

```json
{
  "policy": "managed",
  "resources": [
    {
      "type": "document",
      "spec": {
        "doctype": "User",
        "identity": {"name": "Administrator"},
        "fields": {},
        "tables": {
          "block_modules": {
            "strategy": "merge",
            "key": ["module"],
            "rows": [{"module": "Core"}]
          }
        }
      }
    }
  ]
}
```

`merge` adds missing keys and updates declared fields, preserving undeclared rows. `append` adds only missing keys and preserves existing rows completely. `replace` makes membership and order authoritative and can remove rows. All require explicit opt-in; omitted tables are untouched. See [child tables](resource-types.md#child-tables).

## Scope an embedded invocation

Inside an initialized and connected Frappe context:

```python
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
```

Only selected installed consumers contribute manifests, handlers and admission. Dependencies outside the selection fail instead of including another consumer implicitly. Use [explicit sources and handlers](api.md#explicit-configuration) when discovery is inappropriate; the library never commits automatically.

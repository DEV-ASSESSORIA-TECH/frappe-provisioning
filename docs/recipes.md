# Recipes

These manifests use native handlers. Register the manifest directory as in the [Quick Start](quick-start.md); each example is a separate choice, not a set of manifests to load together. Test on a disposable site and use the [resource reference](resource-types.md) for the complete contract.

<div class="admonition tip" markdown>
<p class="admonition-title">Choose by goal</p>

- [Set a property on a declared Custom Field](#set-a-property-on-a-declared-custom-field)
- [Seed a record while preserving later edits](#seed-a-record-while-preserving-later-edits)
- [Configure a Single](#configure-a-single)
- [Merge a child table](#merge-a-child-table)
- [Scope an embedded invocation](#scope-an-embedded-invocation)
- [Provision from a configuration repository](#provision-from-a-configuration-repository)

</div>

## Set a property on a declared Custom Field

**When to use:** Apply a property to a field created by another resource in the manifest.

```json title="manifests/field-property.json"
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

<div class="admonition success" markdown>
<p class="admonition-title">Expected result</p>

The field is created before its Property Setter; its `bold` property becomes `1`.

</div>

## Seed a record while preserving later edits

**When to use:** Seed a configuration without overwriting later edits.

Admit `Role` in `provisioning_document_doctypes`:

```json title="manifests/initial-role.json"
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

<div class="admonition success" markdown>
<p class="admonition-title">Expected result</p>

If missing, the role is created with `desk_access` equal to `1`; an existing role stays untouched.

</div>

## Configure a Single

**When to use:** Manage a value in Single settings.

Admit `Print Settings`. Changing a Single affects the site, so choose the values deliberately:

```json title="manifests/print-settings.json"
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

<div class="admonition success" markdown>
<p class="admonition-title">Expected result</p>

`with_letterhead` converges to `1`, preserving omitted fields.

</div>

## Merge a child table

**When to use:** Add or update declared rows while preserving other rows.

Admit `User`. This example uses the existing `Administrator` only on a disposable site; choose an existing test user when adapting it. Only the table is managed, not credentials or identity fields:

```json title="manifests/user-modules.json"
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

<div class="admonition success" markdown>
<p class="admonition-title">Expected result</p>

The table contains a row for module `Core`; undeclared rows remain.

</div>

## Scope an embedded invocation

**When to use:** Plan only the consumers selected by the caller.

Inside an initialized and connected Frappe context:

```python title="consumer_app/provisioning.py"
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
```

Only selected installed consumers contribute manifests, handlers and admission. Dependencies outside the selection fail instead of including another consumer implicitly. Use [explicit sources and handlers](api.md#explicit-configuration) when discovery is inappropriate; the library never commits automatically.

<div class="admonition success" markdown>
<p class="admonition-title">Expected result</p>

`plan()` considers only selected apps and performs no site writes.

</div>

## Provision from a configuration repository

**When to use:** Keep an environment's configuration in its own repository instead of a consumer app.

Check out the repository on the server, for example at `/srv/provisioning/production`, with a descriptor at its root:

```json title="/srv/provisioning/production/provisioning.json"
{
	"format_version": 1,
	"name": "production",
	"groups": [{"path": "core"}],
	"document_doctypes": ["Role"]
}
```

```json title="/srv/provisioning/production/core/roles/reviewer.json"
{
	"policy": "default",
	"resources": [
		{
			"type": "document",
			"id": "role-reviewer",
			"spec": {
				"doctype": "Role",
				"identity": {"fields": {"role_name": "Document Reviewer"}},
				"fields": {"desk_access": 1}
			}
		}
	]
}
```

List the directory on the site, inspect it, then plan:

```bash
bench --site <site> set-config -p provisioning_sources '[{"path": "/srv/provisioning/production"}]'
bench --site <site> provisioning sources
bench --site <site> provisioning plan
```

<div class="admonition success" markdown>
<p class="admonition-title">Expected result</p>

`sources` lists `core: 1 manifest(s)` and the checked-out commit. The plan starts with the source line and creates the Role, declared at `production:core/roles/reviewer.json#0`. See [external sources](external-sources.md) for groups, app requirements and conventions.

</div>

## Export an existing configuration

**When to use:** Capture selected fields from a site and review a manifest before adding it to a consumer. This example uses the field and ToDo already created by the Quick Start.

```json title="selection.json"
{
  "resources": [
    {
      "id": "review_note",
      "type": "custom_field",
      "selector": {"dt": "ToDo", "fieldname": "custom_review_note"},
      "fields": ["fieldtype", "label"]
    },
    {
      "type": "document",
      "depends_on": ["review_note"],
      "selector": {"doctype": "ToDo", "identity": {"name": "provisioning-demo-review"}},
      "fields": ["description", "custom_review_note"]
    }
  ]
}
```

```bash title="Bench"
bench --site <site> provisioning export --selection selection.json --policy managed --output manifest.json
```

Without `--output`, stdout contains only JSON. Existing files require `--force`; the selection file cannot be overwritten. Export does not modify the site or commit/roll back transactions.

**Expected result:** `manifest.json` contains only selected declarations and fields, with an explicit policy. Review contents and identities, distribute it through the consumer and configure admission before applying. The [export API](api.md#explicit-export) covers all four types and child tables. Arbitrary text, code and JSON require human review to avoid sharing secrets.

<div class="admonition tip" markdown>
<p class="admonition-title">Continue from here</p>

See the [manifest format](manifest-format.md) for policies and dependencies, and the [Python API](api.md) for explicit configuration.

</div>

## Adopt an existing resource

Give the declaration an `id`, review its manifest, then preview adoption:

```bash
bench --site SITE provisioning adopt --resource consumer_app:setting
bench --site SITE provisioning adopt --resource consumer_app:setting --apply
```

Both commands require System Manager and native read/write permissions on the selected record and fields. Confirmation holds the execution lock and changes ownership only. It never modifies resource values or transfers ownership from another consumer. Python callers use `provisioner.adopt("consumer_app:setting")` and confirm with `dry_run=False` inside `execution_lock()`, with no pending resource writes. Adoption metadata is durable independently of a later resource rollback.

`--format json` emits a versioned adoption report; `get_schema("adoption")` returns its offline schema. A preview performs no state writes. Existing unchanged managed records and Singles require adoption too.

When enabling persistent state on an existing site, select every resource that only awaits a first adoption instead of listing each ID:

```bash
bench --site SITE provisioning adopt --pending --app consumer_app
bench --site SITE provisioning adopt --pending --app consumer_app --apply
```

`--pending` comes from a read-only plan and never includes foreign, replaced or unresolved ownership; those stay individual decisions. It fails while such a resource has no `id`, listing the declarations to fix. Without `--app` it covers every installed consumer. The confirmation selects the resources inside the execution lock. Python callers use `provisioner.adoption_candidates()`.

## Inspect execution history

With persistent history enabled, inspect runs without loading manifests or changing their state:

```bash
bench --site SITE provisioning history list --app consumer_app --limit 20 --format json
bench --site SITE provisioning history show RUN_ID --limit 100 --after 0 --format json
```

Use the returned `next_cursor` with `list --before`, and `next_event_cursor` with `show --after`. Text is the default. JSON contains a single versioned document, including handled read errors; native error messages are excluded. See the [history contract](api.md#history-storage-capability) for backend capabilities and transaction outcomes.

Count, then delete, settled runs older than 90 days; pending runs are kept:

```bash
bench --site SITE provisioning history prune --older-than-days 90
bench --site SITE provisioning history prune --older-than-days 90 --apply
```

Set `provisioning_history_retention_days` in the site configuration to apply the same retention automatically on each confirmed operation. See [history retention](api.md#history-retention).

# Quick Start

Provision a Custom Field and a dependent ToDo, then confirm idempotence. Use a disposable development site and a [supported Frappe Bench](compatibility.md), with MariaDB and Redis running. Run Bench commands from the Bench directory.

## Install the coordinating app

```bash
bench get-app --branch v0.3.0 https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench new-site provisioning-demo.localhost
bench --site provisioning-demo.localhost install-app frappe_provisioning
```

Bench prompts for database and Administrator credentials. Use an existing disposable site instead of `new-site` if appropriate. This guide uses the published Git release; [installation](index.md#installation) also covers wheel and embedded use.

## Create a consumer

```bash
bench new-app provisioning_demo
bench --site provisioning-demo.localhost install-app provisioning_demo
mkdir -p apps/provisioning_demo/provisioning_demo/manifests
```

Answer the app metadata prompts with demonstration values. An existing installed consumer can replace `provisioning_demo`; its manifest paths are relative to the Python package containing `hooks.py`.

Add these hooks in `apps/provisioning_demo/provisioning_demo/hooks.py`:

```python
provisioning_manifests = ["manifests"]
provisioning_document_doctypes = ["ToDo"]
```

Admission permits the handler to target ToDo; it does not grant native permissions. Clear the hook cache after changing hooks on an existing site:

```bash
bench --site provisioning-demo.localhost clear-cache
```

## Declare the configuration

Create `apps/provisioning_demo/provisioning_demo/manifests/review.json`:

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
      "id": "review_task",
      "type": "document",
      "depends_on": ["review_note"],
      "spec": {
        "doctype": "ToDo",
        "identity": {"name": "provisioning-demo-review"},
        "fields": {
          "description": "Review declarative configuration",
          "custom_review_note": "ready"
        }
      }
    }
  ]
}
```

## Plan, apply and verify

```bash
bench --site provisioning-demo.localhost provisioning plan
bench --site provisioning-demo.localhost provisioning apply
bench --site provisioning-demo.localhost provisioning plan
```

On a clean site, the first plan proposes two creates without writing. Apply creates the field before the dependent document. The final plan has no creates, updates or violations. Open ToDo in Desk to inspect the record and field; a second apply performs no writes while that state is stable.

Changing `custom_review_note` on the managed ToDo causes the next plan to propose an update. `default` preserves an existing record; `validate` reports a mismatch and blocks apply. See [recipes](recipes.md) and [policies](manifest-format.md#policies).

The CLI owns its final commit/rollback. MariaDB DDL can commit earlier writes even on failure; this is not an atomic schema migration. See [troubleshooting](troubleshooting.md) before retrying a partial apply.

For embedded use, skip installing Provisioning as an app and follow the [library installation](index.md#embedded-library). The same hooks and manifest work with `Provisioner.from_apps("provisioning_demo")`; the consumer owns the connected site context and transaction.

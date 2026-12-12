# Roadmap

Features and their status. A feature that does not exist yet appears only here.

| Status | Meaning |
|---|---|
| Pending | Not implemented. |
| Partial | Partly implemented or blocked; the note says what is missing. |
| In review | Implemented and documented, awaiting confirmation. |
| Done | Confirmed. A feature moves to this status only after confirmation. |

The status changes in the same commit that implements or changes the feature.

## Engine

| Feature | Status | Documentation |
|---|---|---|
| Manifests declared by consumer apps through hooks | In review | [manifest-format.md](manifest-format.md) |
| Handlers registered through hooks | In review | [architecture.md](architecture.md) |
| Plan and apply, with violations blocking every write and a stability check after apply | In review | [architecture.md](architecture.md) |
| `bench provisioning plan` and `bench provisioning apply` | In review | [architecture.md](architecture.md) |
| A published JSON Schema for manifests, for editor validation | Pending | |
| Dependency resolution between resources, beyond the fixed order of resource types | Pending | |
| Apply ordering that accounts for schema changes, which commit implicitly on MariaDB | Pending | |
| Automatic apply after `bench migrate`, off by default and enabled per site | Pending | |

## State

| Feature | Status | Documentation |
|---|---|---|
| Ownership: a DocType recording each managed resource and its consumer app | Pending | |
| Warnings, never automatic changes, for owned resources no longer declared in any manifest | Pending | |
| Warnings for resources of a provisioned type created through the user interface; they are not adopted | Pending | |
| Audit: a DocType recording each apply and the changes it made | Pending | |
| Drift detection: compare manifests with the site and report differences | Pending | |

## Policies

| Feature | Status | Documentation |
|---|---|---|
| `managed`: create the resource and keep it as declared | In review | [manifest-format.md](manifest-format.md) |
| `validate`: check the resource exists as declared, without writing | In review | [manifest-format.md](manifest-format.md) |
| `absent`: remove an owned resource | Pending | |
| `merge`: add declared entries without replacing existing ones | Pending | |
| Policies that decide whether a change made through the user interface is kept or overwritten | Pending | |

## Handlers

| Feature | Status | Documentation |
|---|---|---|
| `custom_field` | In review | [resource-types.md](resource-types.md) |
| `property_setter` on DocType and DocField properties | In review | [resource-types.md](resource-types.md) |
| `property_setter` on DocType links, actions and states (`row_name`) | Pending | |
| Document (any DocType) | Pending | |
| Permissions (Custom DocPerm) | Pending | |
| Workflow | Pending | |

## Variables

| Feature | Status | Documentation |
|---|---|---|
| Variable resolution in manifests: site configuration, environment and values supplied by consumer apps | Pending | |

## Project

| Feature | Status | Documentation |
|---|---|---|
| CI: linters, install on a Frappe v16 site and server tests | In review | [CONTRIBUTING.md](../CONTRIBUTING.md) |

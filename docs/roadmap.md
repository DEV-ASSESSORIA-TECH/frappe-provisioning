# Roadmap

Planned features. Nothing listed here exists yet. A feature leaves this file in the same commit that implements and documents it.

## Engine

- A published JSON Schema for manifests, for editor validation.
- Dependency resolution between resources, beyond the fixed order of resource types.
- Apply ordering that accounts for schema changes, which commit implicitly on MariaDB and cannot be rolled back.
- Automatic apply after `bench migrate`, off by default and enabled per site.

## State

- Ownership: a DocType recording each managed resource and its consumer app.
- Warnings, never automatic changes, for owned resources no longer declared in any manifest.
- Warnings for resources of a provisioned type created through the user interface. They are not adopted.
- Audit: a DocType recording each apply and the changes it made.
- Drift detection: compare manifests with the site and report differences.

## Policies

- `absent`: remove an owned resource.
- `merge`: add declared entries without replacing existing ones.
- Policies that decide whether a change made through the user interface is kept or overwritten.

## Handlers

- Property Setter on DocType links, actions and states (`row_name`)
- Document (any DocType)
- Permissions (Custom DocPerm)
- Workflow

## Variables

- Variable resolution in manifests: site configuration, environment and values supplied by consumer apps.

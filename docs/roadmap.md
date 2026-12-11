# Roadmap

Planned features. Nothing listed here exists yet. A feature leaves this file in the same commit that implements and documents it.

## Engine

- A published JSON Schema for manifests, for editor validation.
- Dependency resolution between resources, beyond the fixed order of resource types.
- Apply ordering that accounts for schema changes, which commit implicitly on MariaDB and cannot be rolled back.
- Bench commands: `provisioning plan` and `provisioning apply`.
- Automatic apply after `bench migrate`.

## State

- Ownership: a DocType recording each managed resource and its consumer app.
- Audit: a DocType recording each apply and the changes it made.
- Drift detection: compare manifests with the site and report differences.

## Policies

- `absent`: remove an owned resource.
- `merge`: add declared entries without replacing existing ones.

## Handlers

- Property Setter on DocType links, actions and states (`row_name`)
- Document (any DocType)
- Permissions (Custom DocPerm)
- Workflow

## Variables

- Variable resolution in manifests: site configuration, environment and values supplied by consumer apps.

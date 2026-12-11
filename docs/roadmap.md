# Roadmap

Planned features. Nothing listed here exists yet. A feature leaves this file in the same commit that implements and documents it.

## Engine

- Manifest discovery through the `provisioning_manifests` hook.
- Manifest validation against a JSON Schema.
- Handler registry, including handlers registered by consumer apps through the `provisioning_handlers` hook.
- Dependency resolution: resources applied in dependency order.
- Plan: compute changes without writing anything.
- Apply: execute a plan idempotently.
- Apply ordering that accounts for schema changes, which commit implicitly on MariaDB and cannot be rolled back.
- Bench commands: `provisioning plan` and `provisioning apply`.
- Automatic apply after `bench migrate`.

## State

- Ownership: a DocType recording each managed resource and its consumer app.
- Audit: a DocType recording each apply and the changes it made.
- Drift detection: compare manifests with the site and report differences.

## Policies

- `default`: create the resource if it does not exist; never update it.
- `managed`: keep the declared attributes equal to the manifest.
- `validate`: only check that the site matches the manifest.
- `absent`: remove an owned resource.
- `merge`: add declared entries without replacing existing ones.

## Handlers

- Custom Field
- Property Setter
- Document (any DocType)
- Permissions (Custom DocPerm)
- Workflow

## Variables

- Variable resolution in manifests: site configuration, environment and values supplied by consumer apps.

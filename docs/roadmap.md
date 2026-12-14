# Roadmap

Every feature appears here with a priority, status, dependencies and acceptance criterion.
P0 is foundational, P1 extends adoption, and P2 adds operational tooling.

| Status | Meaning |
|---|---|
| Pending | Not implemented. |
| Partial | Partly implemented or awaiting the verification named in the criterion. |
| In review | Implemented and documented; awaiting maintainer confirmation. |
| Done | Confirmed by the maintainer only. |

Status changes accompany behaviour changes. Configured workflows are not evidence of a successful deployment.

## Engine

| Feature | Priority | Status | Dependencies | Acceptance |
|---|---|---|---|---|
| Manifest discovery through installed-app hooks | P0 | In review | — | Declared files and directories load deterministically; invalid paths fail. |
| Extensible handler registry | P0 | In review | — | Hook registrations load; conflicting types and invalid classes fail. |
| Read-only plan and basic drift comparison | P0 | In review | Discovery, registry | Declared attributes produce create, update, unchanged or violation without writes. |
| Apply and post-write stability checks | P0 | In review | Plan | Violations block all writes; differences after save are reported. |
| Idempotence | P0 | In review | Apply | A second plan after stable apply has no writes. |
| Partial field management | P0 | In review | Plan | Undeclared attributes survive updates. |
| Declarative resource IDs | P0 | In review | Manifest validation | App-scoped IDs are distinct from handler keys and document names. |
| Explicit dependencies | P0 | In review | Resource IDs | Stable topological order; missing targets and cycles fail before handler reads. |
| Handler-defined comparison | P0 | In review | Plan | Planning and stability checks use the same comparison hook; existing scalar equivalences remain unchanged. |
| Structured JSON comparison | P0 | In review | Handler-defined comparison | Nested JSON respects types, object keys, ordered lists and missing/null distinctions; only selected top-level fields are compared. |
| Schema-aware planning and execution | P0 | Pending | Dependencies | Schema changes are available to dependent validation; implicit DDL commits are accounted for. |
| Published JSON Schema | P1 | Pending | Manifest format | Editors validate structural errors against a versioned schema. |
| Resource value references | P1 | Pending | IDs, dependencies, document identity | Generated identifiers resolve without introducing hidden ordering. |
| Manifest selection | P1 | Pending | Discovery, dependencies | Explicit selection retains dependency validation and rejects missing prerequisites. |
| Provisioning profiles | P1 | Pending | Manifest selection | Shared and environment-specific manifests compose deterministically. |
| Declarative variables | P1 | Pending | Manifest validation | Explicit inputs, consumer values, environment and site sources have documented precedence and validation. |
| Structured JSON reports | P1 | Pending | Plan, apply | Stable machine-readable results include errors and unstable resources. |
| Optional apply after migrate | P2 | Pending | Schema-aware execution | Disabled by default; site opt-in runs with documented failure handling. |
| Configuration export | P2 | Pending | Resource handlers | Read-only export produces valid manifests with explicit managed attributes. |

## Policies and state

| Feature | Priority | Status | Dependencies | Acceptance |
|---|---|---|---|---|
| `default` | P0 | In review | Plan | Missing records are created; existing records are preserved. |
| `managed` | P0 | In review | Plan | Missing records are created; only differing declared attributes are updated. |
| `validate` | P0 | In review | Plan | Missing or differing records cause violations without writes. |
| Resource ownership | P1 | Pending | Persistent state | Ownership identifies a resource and its declaring app; adoption is explicit. |
| `absent` | P2 | Pending | Ownership | Only owned resources are removed through validated native APIs. |
| Additive collection policy | P2 | Pending | Collection semantics | Its purpose is evaluated separately from child-table merge strategies; undeclared entries survive. |
| UI-change reconciliation | P1 | Partial | Existing policies | Default preserves and managed overwrites declared values; ownership-aware decisions remain unspecified. |
| Warnings for removed declarations | P2 | Pending | Ownership | Missing declarations warn without deleting records. |
| Warnings for unmanaged records | P2 | Pending | Ownership | UI-created records are reported without automatic adoption. |
| Execution history and audit | P2 | Pending | Structured reports, persistent state | Runs and changes are recorded with sensitive values excluded. |
| Persistent drift tracking | P2 | Pending | Ownership, execution history | Drift is tracked across runs without changing the site. |

## Resource types

| Feature | Priority | Status | Dependencies | Acceptance |
|---|---|---|---|---|
| `custom_field` | P0 | In review | ORM, schema updates | Native create/update, metadata refresh and idempotence pass integration tests. |
| `property_setter` for DocType and DocField | P0 | In review | ORM | Native validation, inferred property types and idempotence pass integration tests. |
| `property_setter` for links, actions and states | P1 | Pending | Row identity | Explicit `row_name` targets the intended row. |
| `document` | P0 | Pending | Document identity, dependencies, Frappe field normalization | Allowed DocTypes use ORM insert/save, native permissions, validations and hooks. |
| Document lookup by name or identifier fields | P0 | Pending | Document metadata | Explicit name, unique field or composite identifiers match at most one record; ambiguity fails. |
| Frappe field normalization | P0 | Pending | Field metadata, structured JSON comparison | Native field types normalize to comparable values without conflating JSON types or applying child-table strategies implicitly. |
| Child-table `replace` | P0 | Pending | Document, Frappe field normalization | Explicit opt-in replaces the complete table; omission never removes rows. |
| Child-table `merge` | P0 | Pending | Document, row identity | Declared keys add/update rows; undeclared rows and fields survive. |
| Child-table `append` | P0 | Pending | Document, row identity | Missing keys are added; existing rows are unchanged. |
| `singleton` | P0 | Pending | Document, Frappe field normalization | Singles use native document APIs and preserve undeclared fields. |
| `role_permission` | P1 | Pending | Dependencies, native permission APIs | Custom DocPerm changes apply idempotently with native validation and cache refresh. |
| `site_config` | P1 | Pending | Explicit non-sensitive key policy | Allowed non-sensitive settings update idempotently; secrets are rejected. |
| `file` | P2 | Pending | Application asset validation | App-distributed static files provision idempotently through native file APIs. |
| Workflow coverage | P1 | Pending | Document, child tables | Generic document support is evaluated before a specialized handler is introduced. |

## Compatibility and infrastructure

| Feature | Priority | Status | Dependencies | Acceptance |
|---|---|---|---|---|
| Frappe v16 integration CI | P0 | In review | Disposable site | Installation and server tests pass in the existing workflow. |
| Frappe v15 and v16 compatibility matrix | P0 | In review | Compatible test bases, metadata | Clean install, the complete suite and CLI pass on both pinned patches in local and GitHub-hosted environments. |
| Failure, rollback and CLI coverage | P0 | In review | Disposable sites, unit tests | Exit codes, connection cleanup, DML rollback and DDL limits are verified. |
| Package verification | P0 | In review | Flit | Wheel and sdist build; contents, metadata and versions agree. |
| Scheduled upstream compatibility checks | P1 | Partial | Integration matrix | Workflow configured; first remote branch-head run is unverified. |
| Dependabot | P1 | In review | Dependency manifests | Weekly patch/minor grouping is configured; default-branch validation and automated dependency PR creation are verified. |
| Release automation | P1 | Partial | CI, GitHub App | Workflow and package checks implemented; release App operation is verified and full release-cycle verification remains separate. |
| Zensical documentation build | P1 | In review | Documentation dependencies | Strict build rejects invalid internal links and anchors. |
| Manual English and pt-BR documentation | P1 | In review | Documentation build | English retains its root URL; complete pt-BR translation has a language selector, page coverage and strict validation. |
| GitHub Pages publication | P1 | In review | Documentation build, CI, repository settings | Publication follows successful main CI; deployed pages and referenced assets pass HTTP checks. |
| Repository activation | P1 | In review | Admin settings and credentials | Pages, strict Required checks and the release App are active without committed secrets. |

## Proposed document contract

Status: Pending. This proposal does not register a `document` handler or enable document writes.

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

- **Identity:** exactly one of `{"name": "..."}` or a nonempty `{"fields": {...}}`. Multiple identifier fields form a composite lookup. Zero matches means missing, one means found, and multiple matches cause an ambiguity error.
- **Creation:** identifier fields join the declared fields; conflicting values are errors. Explicit names use native naming rules. Existing identity fields are not silently updated.
- **Admission and permissions:** DocTypes require an explicit admission policy configured through hooks. Native permission checks, validations and lifecycle hooks apply, without permission elevation. Creation and updates use ORM insert/save.
- **Managed fields:** `fields` contains only declared ordinary fields. Control metadata and identifiers are separate. Undeclared document fields survive; a declared JSON field is a complete value after metadata-aware normalization.
- **Child tables:** generic JSON list comparison does not implement child-table provisioning. Explicit replace/merge/append strategies and row identity remain separate pending work; no implicitly destructive strategy.
- **Schema validation:** structural validation and site-schema validation need separate phases so dependent custom fields can be considered without mutating the site during plan. The execution and rollback contract must account for implicit schema commits.
- **Dependencies:** declaration IDs guarantee order only. They neither replace document identity nor resolve generated values.

Acceptance requires tests for lookup ambiguity, native permissions and validation failures, identity conflicts, partial updates and idempotence on both supported Frappe majors. Hook names, admitted DocTypes, supported field types and schema-validation phases require implementation review before this contract becomes public manifest support.

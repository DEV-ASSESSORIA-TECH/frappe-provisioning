# Roadmap

Every feature appears here with a priority, status, dependencies and acceptance criterion.
P0 is foundational, P1 extends adoption, and P2 adds operational tooling.

| Status    | Meaning                                                                 |
| --------- | ----------------------------------------------------------------------- |
| Pending   | Not implemented.                                                        |
| Partial   | Partly implemented or awaiting the verification named in the criterion. |
| In review | Implemented and documented; awaiting maintainer confirmation.           |
| Done      | Confirmed by the maintainer only.                                       |

Status changes accompany behaviour changes. Configured workflows are not evidence of a successful deployment.

## Engine

| Feature                                        | Priority | Status    | Dependencies                         | Acceptance                                                                                                                                  |
| ---------------------------------------------- | -------- | --------- | ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Manifest discovery through installed-app hooks | P0       | In review | —                                    | Declared files and directories load deterministically; invalid paths fail.                                                                  |
| Extensible handler registry                    | P0       | In review | —                                    | Hook registrations load; conflicting types and invalid classes fail.                                                                        |
| Read-only plan and basic drift comparison      | P0       | In review | Discovery, registry                  | Declared attributes produce create, update, unchanged or violation without writes.                                                          |
| Apply and post-write stability checks          | P0       | In review | Plan                                 | Violations block all writes; differences after save are reported.                                                                           |
| Idempotence                                    | P0       | In review | Apply                                | A second plan after stable apply has no writes.                                                                                             |
| Partial field management                       | P0       | In review | Plan                                 | Undeclared attributes survive updates.                                                                                                      |
| Declarative resource IDs                       | P0       | In review | Manifest validation                  | App-scoped IDs are distinct from handler keys and document names.                                                                           |
| Explicit dependencies                          | P0       | In review | Resource IDs                         | Stable topological order; missing targets and cycles fail before handler reads.                                                             |
| Handler-defined comparison                     | P0       | In review | Plan                                 | Planning and stability checks use the same comparison hook; existing scalar equivalences remain unchanged.                                  |
| Structured JSON comparison                     | P0       | In review | Handler-defined comparison           | Nested JSON respects types, object keys, ordered lists and missing/null distinctions; only selected top-level fields are compared.          |
| Schema-aware planning and execution            | P0       | In review | Dependencies                         | Dependent validation uses planned schema; failures identify completed/current batches and possible DDL commits without promising atomicity. |
| Published JSON Schema                          | P1       | Pending   | Manifest format                      | Editors validate structural errors against a versioned schema.                                                                              |
| Resource value references                      | P1       | Pending   | IDs, dependencies, document identity | Generated identifiers resolve without introducing hidden ordering.                                                                          |
| Manifest selection                             | P1       | Pending   | Discovery, dependencies              | Explicit selection retains dependency validation and rejects missing prerequisites.                                                         |
| Provisioning profiles                          | P1       | Pending   | Manifest selection                   | Shared and environment-specific manifests compose deterministically.                                                                        |
| Declarative variables                          | P1       | Pending   | Manifest validation                  | Explicit inputs, consumer values, environment and site sources have documented precedence and validation.                                   |
| Structured JSON reports                        | P1       | Pending   | Plan, apply                          | Stable machine-readable results include errors and unstable resources.                                                                      |
| Optional apply after migrate                   | P2       | Pending   | Schema-aware execution               | Disabled by default; site opt-in runs with documented failure handling.                                                                     |
| Configuration export                           | P2       | Pending   | Resource handlers                    | Read-only export produces valid manifests with explicit managed attributes.                                                                 |

## Policies and state

| Feature                           | Priority | Status    | Dependencies                         | Acceptance                                                                                              |
| --------------------------------- | -------- | --------- | ------------------------------------ | ------------------------------------------------------------------------------------------------------- |
| `default`                         | P0       | In review | Plan                                 | Missing records are created; existing records are preserved.                                            |
| `managed`                         | P0       | In review | Plan                                 | Missing records are created; only differing declared attributes are updated.                            |
| `validate`                        | P0       | In review | Plan                                 | Missing or differing records cause violations without writes.                                           |
| Resource ownership                | P1       | Pending   | Persistent state                     | Ownership identifies a resource and its declaring app; adoption is explicit.                            |
| `absent`                          | P2       | Pending   | Ownership                            | Only owned resources are removed through validated native APIs.                                         |
| Additive collection policy        | P2       | Pending   | Collection semantics                 | Its purpose is evaluated separately from child-table merge strategies; undeclared entries survive.      |
| UI-change reconciliation          | P1       | Partial   | Existing policies                    | Default preserves and managed overwrites declared values; ownership-aware decisions remain unspecified. |
| Warnings for removed declarations | P2       | Pending   | Ownership                            | Missing declarations warn without deleting records.                                                     |
| Warnings for unmanaged records    | P2       | Pending   | Ownership                            | UI-created records are reported without automatic adoption.                                             |
| Execution history and audit       | P2       | Pending   | Structured reports, persistent state | Runs and changes are recorded with sensitive values excluded.                                           |
| Persistent drift tracking         | P2       | Pending   | Ownership, execution history         | Drift is tracked across runs without changing the site.                                                 |

## Resource types

| Feature                                         | Priority | Status    | Dependencies                                                | Acceptance                                                                                                                     |
| ----------------------------------------------- | -------- | --------- | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `custom_field`                                  | P0       | In review | ORM, schema updates                                         | Native create/update, metadata refresh and idempotence pass integration tests.                                                 |
| `property_setter` for DocType and DocField      | P0       | In review | ORM                                                         | Native validation, inferred property types and idempotence pass integration tests.                                             |
| `property_setter` for links, actions and states | P1       | Pending   | Row identity                                                | Explicit `row_name` targets the intended row.                                                                                  |
| `document`                                      | P0       | In review | Document identity, dependencies, Frappe field normalization | Allowed DocTypes use ORM insert/save, native permissions, validations and hooks.                                               |
| Document lookup by name or identifier fields    | P0       | In review | Document metadata                                           | Explicit name, unique field or composite identifiers match at most one record; ambiguity fails.                                |
| Frappe field normalization                      | P0       | In review | Field metadata, structured JSON comparison                  | Native field types normalize to comparable values without conflating JSON types or applying child-table strategies implicitly. |
| Child-table `replace`                           | P0       | In review | Document, Frappe field normalization                        | Explicit opt-in sets membership and order; matched row names and omitted fields survive; omission never removes rows.          |
| Child-table `merge`                             | P0       | In review | Document, row identity                                      | Declared keys add/update rows; undeclared rows and fields survive.                                                             |
| Child-table `append`                            | P0       | In review | Document, row identity                                      | Missing keys are added; existing rows are unchanged.                                                                           |
| `singleton`                                     | P0       | In review | Document, Frappe field normalization                        | Singles use native document APIs and preserve undeclared fields.                                                               |
| `role_permission`                               | P1       | Pending   | Dependencies, native permission APIs                        | Custom DocPerm changes apply idempotently with native validation and cache refresh.                                            |
| `site_config`                                   | P1       | Pending   | Explicit non-sensitive key policy                           | Allowed non-sensitive settings update idempotently; secrets are rejected.                                                      |
| `file`                                          | P2       | Pending   | Application asset validation                                | App-distributed static files provision idempotently through native file APIs.                                                  |
| Workflow coverage                               | P1       | Pending   | Document, child tables                                      | Generic document support is evaluated before a specialized handler is introduced.                                              |

## Compatibility and infrastructure

| Feature                                 | Priority | Status    | Dependencies                                 | Acceptance                                                                                                                       |
| --------------------------------------- | -------- | --------- | -------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Frappe v16 integration CI               | P0       | In review | Disposable site                              | Installation and server tests pass in the existing workflow.                                                                     |
| Frappe v15 and v16 compatibility matrix | P0       | In review | Compatible test bases, metadata              | Clean install, the complete suite and CLI pass on both pinned patches in local and GitHub-hosted environments.                   |
| Failure, rollback and CLI coverage      | P0       | In review | Disposable sites, unit tests                 | Exit codes, connection cleanup, DML rollback and DDL limits are verified.                                                        |
| Package verification                    | P0       | In review | Flit                                         | Wheel and sdist build; contents, metadata and versions agree.                                                                    |
| Scheduled upstream compatibility checks | P1       | Partial   | Integration matrix                           | Workflow configured; first remote branch-head run is unverified.                                                                 |
| Dependabot                              | P1       | In review | Dependency manifests                         | Weekly patch/minor grouping is configured; default-branch validation and automated dependency PR creation are verified.          |
| Release automation                      | P1       | Partial   | CI, GitHub App                               | Workflow and package checks implemented; release App operation is verified and full release-cycle verification remains separate. |
| Zensical documentation build            | P1       | In review | Documentation dependencies                   | Strict build rejects invalid internal links and anchors.                                                                         |
| Native SVG diagrams                     | P2       | In review | Documentation build                          | Mermaid diagrams render accessible SVG in both languages.                                                                        |
| Documentation navigation and themes     | P2       | In review | Documentation build                          | Grouped navigation preserves URLs; system/light/dark selector persists the chosen theme.                                         |
| Manual English and pt-BR documentation  | P1       | In review | Documentation build                          | English retains its root URL; complete pt-BR translation has a language selector, page coverage and strict validation.           |
| GitHub Pages publication                | P1       | In review | Documentation build, CI, repository settings | Publication follows successful main CI; deployed pages and referenced assets pass HTTP checks.                                   |
| Repository activation                   | P1       | In review | Admin settings and credentials               | Pages, strict Required checks and the release App are active without committed secrets.                                          |

## Document contract

The implemented contract, hook admission, supported fields and schema limits are in the [resource reference](resource-types.md#document).

## Adoption and selective automation

The 0.2.0 adoption work keeps one package and the 0.1.0 contracts. Persistent state is separate.

| Feature                      | Priority | Status    | Acceptance                                                                                                              |
| ---------------------------- | -------- | --------- | ----------------------------------------------------------------------------------------------------------------------- |
| Embedded provisioning API    | P1       | In review | Selected installed consumers and explicit manifest sources use the same engine without installing the provisioning app. |
| Selective validation         | P1       | In review | Documentation-only changes avoid server tests; code-only changes avoid documentation builds.                            |
| Content-based check reuse    | P1       | In review | Verified successful jobs with identical inputs are reusable for seven days, including PR-to-merge transitions.          |
| Selective publication gates  | P1       | In review | Releases retain exact-commit approval; Pages publishes changed documentation independently of server tests.             |
| Embedded installation matrix | P1       | In review | Wheel-only installation passes on Frappe v15/v16 without registering the provisioning app.                              |

Local acceptance covers deterministic classification, API verification failure cases, both Frappe baselines and both adoption modes. GitHub PR-to-merge reuse and deployment behavior await remote verification; these items remain In review.

## Provisioning safety

Schema and data keep dependency order and caller-owned transactions. MariaDB DDL may commit metadata and preceding writes even when an alteration fails; no automatic compensation is promised.

| Feature                            | Priority | Status    | Acceptance                                                                                                                                                                                                     |
| ---------------------------------- | -------- | --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Schema resource read permissions   | P0       | In review | DocType, record and consulted-field read permissions fail closed before values enter a plan.                                                                                                                   |
| Property Setter target validation  | P0       | In review | Explicit property types cannot bypass property validation; target fields exist in the dependency-scoped schema and at write time.                                                                              |
| Property Setter storage changes    | P0       | In review | Storage properties alter the real column and indexes once per batch; forbidden type changes and narrower columns over longer values fail before writes.                                                        |
| Property Setter native deletions   | P1       | In review | On Frappe versions that delete unrelated setters on creation, a DocType setter that would delete field or row setters fails before writes.                                                                     |
| Complete final policy verification | P0       | In review | Managed and validate resources are checked after all writes, including initially unchanged resources; resources created by the apply are checked whatever their policy; final violations block the CLI commit. |
| Partial execution diagnostics      | P0       | In review | Completed and possibly partial batches remain visible on failure; executed writes are never described as confirmed commits; CLI rollback limits are explicit.                                                  |
| Bounded planning memory            | P1       | In review | Dependency ancestry is shared instead of copied; a 2,000-resource synthetic chain uses less than 20 MiB on Python 3.11.                                                                                        |
| Future DocType planning            | P1       | Pending   | Structural loading is separated from site validation before supporting DocTypes created by the same execution.                                                                                                 |

Ownership and explicit adoption remain separate from these corrections. Schema-aware execution requires disposable MariaDB tests that demonstrate persisted metadata and preceding writes after a failed alteration and rollback. Implemented safety behavior remains In review until maintainer confirmation.

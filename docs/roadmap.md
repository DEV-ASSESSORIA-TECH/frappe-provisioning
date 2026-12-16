# Roadmap

Product capabilities appear here with a priority, status, dependencies and acceptance criterion.
P0 is foundational, P1 extends adoption, and P2 adds operational tooling.

| Status    | Meaning                                                                 |
| --------- | ----------------------------------------------------------------------- |
| Pending   | Not implemented.                                                        |
| Partial   | Partly implemented or awaiting the verification named in the criterion. |
| In review | Implemented and documented; awaiting maintainer confirmation.           |
| Done      | Confirmed by the maintainer only.                                       |

Status changes reflect implementation and maintainer confirmation.

## Engine

| Feature                                        | Priority | Status  | Dependencies                              | Acceptance                                                                                                                                                                                                                                  |
| ---------------------------------------------- | -------- | ------- | ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Manifest discovery through installed-app hooks | P0       | Done    | —                                         | Declared files and directories load deterministically; invalid paths fail.                                                                                                                                                                  |
| Extensible handler registry                    | P0       | Done    | —                                         | Hook registrations load; conflicting types and invalid classes fail.                                                                                                                                                                        |
| Read-only plan and basic drift comparison      | P0       | Done    | Discovery, registry                       | Declared attributes produce create, update, unchanged or violation without writes.                                                                                                                                                          |
| Apply and post-write stability checks          | P0       | Done    | Plan                                      | Violations block all writes; differences after save are reported.                                                                                                                                                                           |
| Idempotence                                    | P0       | Done    | Apply                                     | A second plan after stable apply has no writes.                                                                                                                                                                                             |
| Partial field management                       | P0       | Done    | Plan                                      | Undeclared attributes survive updates.                                                                                                                                                                                                      |
| Declarative resource IDs                       | P0       | Done    | Manifest validation                       | App-scoped IDs are distinct from handler keys and document names.                                                                                                                                                                           |
| Explicit dependencies                          | P0       | Done    | Resource IDs                              | Stable topological order; missing targets and cycles fail before handler reads.                                                                                                                                                             |
| Handler-defined comparison                     | P0       | Done    | Plan                                      | Planning and stability checks use the same comparison hook; existing scalar equivalences remain unchanged.                                                                                                                                  |
| Structured JSON comparison                     | P0       | Done    | Handler-defined comparison                | Nested JSON respects types, object keys, ordered lists and missing/null distinctions; only selected top-level fields are compared.                                                                                                          |
| Schema-aware planning and execution            | P0       | Done    | Dependencies                              | Dependent validation uses planned schema; failures identify completed/current batches and possible DDL commits without promising atomicity.                                                                                                 |
| Published JSON Schema                          | P1       | Done    | Manifest format                           | Editors validate structural errors against a versioned schema.                                                                                                                                                                              |
| Resource value references                      | P1       | Pending | IDs, dependencies, document identity      | Generated identifiers resolve without introducing hidden ordering.                                                                                                                                                                          |
| Manifest selection                             | P1       | Pending | Discovery, dependencies                   | Explicit selection retains dependency validation and rejects missing prerequisites.                                                                                                                                                         |
| Provisioning profiles                          | P1       | Pending | Manifest selection, external path sources | Shared and environment-specific manifests and sources compose deterministically, including explicit overrides of a base source.                                                                                                             |
| Declarative variables                          | P1       | Pending | Manifest validation                       | Explicit inputs, consumer values, environment and site sources have documented precedence and validation.                                                                                                                                   |
| Structured JSON reports                        | P1       | Done    | Plan, apply                               | Stable machine-readable results include errors and unstable resources.                                                                                                                                                                      |
| Execution locking                              | P1       | Done    | Apply                                     | Concurrent cooperating applies on the same site are serialized or rejected, with documented lock scope and release on failure for API and CLI.                                                                                              |
| Optional apply after migrate                   | P2       | Pending | Schema-aware execution                    | Disabled by default; site opt-in runs with documented failure handling.                                                                                                                                                                     |
| Configuration export                           | P2       | Done    | Resource handlers                         | Extensible Python API and CLI export selected resources and fields for all four native types; native read permissions and sensitive-value exclusions apply; deterministic, portable manifests pass supported export/apply/plan round trips. |

## External sources

| Feature                                 | Priority | Status  | Dependencies                              | Acceptance                                                                                                                                                            |
| --------------------------------------- | -------- | ------- | ----------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| External path sources                   | P1       | Done    | Discovery, ownership                      | The site configuration lists absolute directories; they load after installed apps under their own consumer name, which can never be an app name.                      |
| Source descriptor with recursive groups | P1       | Done    | External path sources                     | `provisioning.json` declares ordered groups read recursively; hidden entries, escaping paths, overlapping or empty groups fail with every error reported at once.     |
| App requirements per group              | P1       | Done    | Source descriptor                         | A group whose required apps are missing fails, or is skipped explicitly and reported.                                                                                 |
| Git revision provenance                 | P1       | Done    | External path sources, structured reports | Reports and history record commit, tags and uncommitted changes read from local Git without network; `require_clean_git` blocks unreviewed checkouts.                 |
| Source inspection command               | P2       | Done    | Source descriptor                         | `bench provisioning sources` lists groups, manifest counts and revisions without reading manifest content.                                                            |
| Remote Git sources                      | P1       | Pending | Git revision provenance                   | A source pinned to a tag or commit is fetched into a local cache and verified by commit before use; moving branches are rejected; credentials stay outside manifests. |
| Signed source verification              | P2       | Pending | Remote Git sources                        | Only signed tags or verified commits from configured keys are applied.                                                                                                |
| Source provider contract                | P2       | Pending | External path sources                     | Providers such as HTTP, object storage or databases plug in through a documented contract with the same validation, ownership and provenance.                         |
| Offline source validation               | P2       | Pending | Source descriptor                         | A command validates a configuration repository's descriptor, group paths and manifest structure without a site, for CI.                                               |
| CLI source override                     | P2       | Pending | External path sources                     | Plan and apply accept an explicit source path for one run without changing the site configuration.                                                                    |

## Policies and state

| Feature                           | Priority | Status  | Dependencies                         | Acceptance                                                                                                                           |
| --------------------------------- | -------- | ------- | ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------ |
| `default`                         | P0       | Done    | Plan                                 | Missing records are created; existing records are preserved.                                                                         |
| `managed`                         | P0       | Done    | Plan                                 | Missing records are created; only differing declared attributes are updated.                                                         |
| `validate`                        | P0       | Done    | Plan                                 | Missing or differing records cause violations without writes.                                                                        |
| Configurable persistent state     | P1       | Done    | —                                    | Consumers choose storage for ownership and history; the optional app provides a default backend through the same contract.           |
| Resource ownership                | P1       | Done    | Persistent state                     | Ownership identifies a resource and its declaring app; adoption is explicit.                                                         |
| Explicit resource adoption        | P1       | Done    | Ownership                            | Existing resources enter ownership only through an explicit, permission-checked adoption that rejects conflicting owners.            |
| `absent`                          | P2       | Pending | Ownership                            | Only owned resources are removed through validated native APIs.                                                                      |
| Additive collection policy        | P2       | Pending | Collection semantics                 | Its purpose is evaluated separately from child-table merge strategies; undeclared entries survive.                                   |
| UI-change reconciliation          | P1       | Partial | Existing policies                    | Default preserves and managed overwrites declared values; ownership-aware decisions remain unspecified.                              |
| Warnings for removed declarations | P2       | Pending | Ownership                            | Missing declarations warn without deleting records.                                                                                  |
| Warnings for unmanaged records    | P2       | Pending | Ownership                            | UI-created records are reported without automatic adoption.                                                                          |
| Execution history and audit       | P2       | Done    | Structured reports, persistent state | Runs and changes are recorded with sensitive values excluded.                                                                        |
| Execution snapshots               | P2       | Pending | Persistent state, structured reports | Selected before/after values support diagnosis and comparison with sensitive values excluded; snapshots do not promise DDL rollback. |
| Persistent drift tracking         | P2       | Pending | Ownership, execution history         | Drift is tracked across runs without changing the site.                                                                              |

## Resource types

| Feature                                         | Priority | Status  | Dependencies                                                | Acceptance                                                                                                                     |
| ----------------------------------------------- | -------- | ------- | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `custom_field`                                  | P0       | Done    | ORM, schema updates                                         | Native create/update, metadata refresh and idempotence pass integration tests.                                                 |
| `property_setter` for DocType and DocField      | P0       | Done    | ORM                                                         | Native validation, inferred property types and idempotence pass integration tests.                                             |
| `property_setter` for links, actions and states | P1       | Pending | Row identity                                                | Explicit `row_name` targets the intended row.                                                                                  |
| `document`                                      | P0       | Done    | Document identity, dependencies, Frappe field normalization | Allowed DocTypes use ORM insert/save, native permissions, validations and hooks.                                               |
| Document lookup by name or identifier fields    | P0       | Done    | Document metadata                                           | Explicit name, unique field or composite identifiers match at most one record; ambiguity fails.                                |
| Frappe field normalization                      | P0       | Done    | Field metadata, structured JSON comparison                  | Native field types normalize to comparable values without conflating JSON types or applying child-table strategies implicitly. |
| Child-table `replace`                           | P0       | Done    | Document, Frappe field normalization                        | Explicit opt-in sets membership and order; matched row names and omitted fields survive; omission never removes rows.          |
| Child-table `merge`                             | P0       | Done    | Document, row identity                                      | Declared keys add/update rows; undeclared rows and fields survive.                                                             |
| Child-table `append`                            | P0       | Done    | Document, row identity                                      | Missing keys are added; existing rows are unchanged.                                                                           |
| `singleton`                                     | P0       | Done    | Document, Frappe field normalization                        | Singles use native document APIs and preserve undeclared fields.                                                               |
| `role_permission`                               | P1       | Pending | Dependencies, native permission APIs                        | Custom DocPerm changes apply idempotently with native validation and cache refresh.                                            |
| `site_config`                                   | P1       | Pending | Explicit non-sensitive key policy                           | Allowed non-sensitive settings update idempotently; secrets are rejected.                                                      |
| `file`                                          | P2       | Pending | Application asset validation                                | App-distributed static files provision idempotently through native file APIs.                                                  |
| Workflow coverage                               | P1       | Pending | Document, child tables                                      | Generic document support is evaluated before a specialized handler is introduced.                                              |

<a id="compatibility-and-infrastructure"></a>

## Compatibility and execution guarantees

| Feature                              | Priority | Status | Dependencies                    | Acceptance                                                                                                                                           |
| ------------------------------------ | -------- | ------ | ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| Frappe v15 and v16 compatibility     | P0       | Done   | Compatible test bases, metadata | Clean installation, provisioning and CLI work on both supported Frappe versions in app and embedded modes.                                           |
| CLI failure and transaction handling | P0       | Done   | Execution diagnostics           | Exit codes distinguish violations and instability; connections close on failure; DML rollback and MariaDB DDL limits follow the documented contract. |

## Document contract

The implemented contract, hook admission, supported fields and schema limits are in the [resource reference](resource-types.md#document).

<a id="adoption-and-selective-automation"></a>

## Adoption

One package supports the installed app and embedded library. Persistent state is separate.

| Feature                       | Priority | Status  | Acceptance                                                                                                                                                                                     |
| ----------------------------- | -------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Embedded provisioning API     | P1       | Done    | Selected installed consumers and explicit manifest sources use the same engine. Wheel-only installation works on Frappe v15/v16 without registering the provisioning app in the Bench or site. |
| Optional management interface | P2       | Pending | Native permission-aware views explore resources, preview manifests and plans, export configuration and consult execution history through the public library APIs.                              |

## Provisioning safety

Schema and data keep dependency order and caller-owned transactions. MariaDB DDL may commit metadata and preceding writes even when an alteration fails; no automatic compensation is promised.

| Feature                            | Priority | Status  | Acceptance                                                                                                                                                                                                     |
| ---------------------------------- | -------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Schema resource read permissions   | P0       | Done    | DocType, record and consulted-field read permissions fail closed before values enter a plan.                                                                                                                   |
| Property Setter target validation  | P0       | Done    | Explicit property types cannot bypass property validation; target fields exist in the dependency-scoped schema and at write time.                                                                              |
| Property Setter storage changes    | P0       | Done    | Storage properties alter the real column and indexes once per batch; forbidden type changes and narrower columns over longer values fail before writes.                                                        |
| Property Setter native deletions   | P1       | Done    | On Frappe versions that delete unrelated setters on creation, a DocType setter that would delete field or row setters fails before writes.                                                                     |
| Complete final policy verification | P0       | Done    | Managed and validate resources are checked after all writes, including initially unchanged resources; resources created by the apply are checked whatever their policy; final violations block the CLI commit. |
| Partial execution diagnostics      | P0       | Done    | Completed and possibly partial batches remain visible on failure; executed writes are never described as confirmed commits; CLI rollback limits are explicit.                                                  |
| Bounded planning memory            | P1       | Done    | Dependency ancestry is shared instead of copied; a 2,000-resource synthetic chain uses less than 20 MiB on Python 3.11.                                                                                        |
| Future DocType planning            | P1       | Pending | Structural loading is separated from site validation before supporting DocTypes created by the same execution.                                                                                                 |

Ownership and explicit adoption remain separate from these corrections. Schema-aware execution requires disposable MariaDB tests that demonstrate persisted metadata and preceding writes after a failed alteration and rollback.

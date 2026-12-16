# Troubleshooting

Start with `bench --site <site> provisioning plan`. Keep the full source identifier (`app:path#index`) when reporting an error. Remove sensitive values from reports before sharing them.

<div class="admonition tip" markdown>
<p class="admonition-title">Find your symptom</p>

- [Command unavailable or no manifests found](#command-unavailable-or-no-manifests-found)
- [Invalid declarations or dependencies](#invalid-declarations-or-dependencies)
- [Permission denied](#permission-denied)
- [Exit code 1](#exit-code-1)
- [Failed apply after a schema change](#failed-apply-after-a-schema-change)
- [External sources](#external-sources)

</div>

## Command unavailable or no manifests found

| Symptom                            | Check                                                                                                                                                              |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `provisioning` command unavailable | The CLI requires Provisioning registered in the Bench. Wheel-only embedded use exposes the Python API, not Bench command registration.                             |
| Plan unexpectedly empty            | The consumer is installed on the site, its hooks declare the correct paths, and JSON files are directly inside the declared directory. Discovery is not recursive. |
| Changed hooks ignored              | Run `bench --site <site> clear-cache` and retry. Verify the selected consumers when using `from_apps`.                                                             |
| Invalid or escaping manifest path  | Paths are relative to the consumer's Python package. Absolute paths, escaping symlinks and traversal outside that root are rejected.                               |

See [installation](index.md#installation) and [manifest discovery](manifest-format.md#declaring-manifests).

## Invalid declarations or dependencies

- Unknown resource type: check spelling and the consumer's handler registration.
- Duplicate resource: each handler key and physical target must be declared only once across the selected manifests. IDs do not make duplicate targets distinct.
- Missing dependency: check the app-scoped ID and include its consumer explicitly. Cycles and missing prerequisites fail before handler reads.
- Missing field during planning: a new Custom Field must be an explicit dependency ancestor. Ordering resources in a file is insufficient.
- Invalid Property Setter: its property and target must exist, even with an explicit `property_type`.
- Missing target DocType: it must already exist when schema resources are loaded. A dependency cannot introduce a future DocType in this execution.

See [dependencies and planned schema](manifest-format.md#schema-aware-dependencies).

## Permission denied

DocType admission does not grant access. Verify the executing user's native DocType, document and field permissions. Schema reads also require permission on Custom Field or Property Setter, including internally consulted fields. An inaccessible record is an error, not a missing resource. Do not bypass permissions to make a plan pass.

## Exit code 1

| Operation                           | Meaning                                                                                                                                                      |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `plan`                              | A violation or error prevents successful validation. Managed creates/updates alone do not make plan exit 1.                                                  |
| `apply`, initial violation          | No batch starts. Fix the declaration or current site state before retrying.                                                                                  |
| `apply`, final validation violation | A save changed a validate resource. The CLI requests rollback of the open transaction.                                                                       |
| `apply`, instability                | Managed values differ after save or a created resource differs/disappeared. The CLI commits the open transaction and exits 1; this is not a rollback result. |
| `apply`, native error               | Read the original Frappe exception and retained execution diagnostics. The CLI requests rollback of the open transaction.                                    |

The library raises native exceptions unchanged and leaves transaction handling to the caller. Inspect `Provisioner.last_plan`, `Plan.execution`, `applied`, `unstable` and `final_violations`; [execution diagnostics](api.md#execution-diagnostics) explains their meanings.

## Failed apply after a schema change

<div class="admonition warning" markdown>
<p class="admonition-title">Do not assume complete reversal</p>

MariaDB may commit Custom Field or Property Setter metadata and preceding writes before `ALTER TABLE` runs. Even a failed alteration can leave those records persisted. The CLI's rollback reaches only the open transaction.

</div>

1. Save the exception and execution report. `current_batch` can be partial; completed `applied` batches are not proof of individual commits.
1. Inspect the actual records, native metadata and physical schema on a disposable reproduction or through authorized administration.
1. Correct the cause and run plan again before deciding whether to retry apply. Provisioning does not automatically compensate or claim rollback restored the site.

A remaining create or update in a plan can be expected drift. Unexpected instability can come from native rounding, defaults, validations or controller hooks; compare declared values with the stored result. Verification does not isolate the site from concurrent changes.

## Report a reproducible issue

<details class="note" markdown>
<summary>What to include in a report</summary>

Include the package/Frappe versions, adoption mode, minimal manifest and dependencies, command/exit code, exception and execution report. Reproduce schema problems only on a disposable site. [Security-sensitive reports](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/security/policy) follow the repository security policy.

</details>

## Ownership and adoption failures

An existing managed resource needs explicit adoption when persistent state is enabled. Adoption selects declarations by `app:ID`: when the plan says `declare an id to adopt it`, add an `id` to that declaration first. `adopt --pending` adopts every first adoption at once. A foreign owner cannot be overridden. Interrupted or partial batches remain unresolved; inspect the site and the declaration before explicitly adopting for the same consumer. Do not delete state records to bypass a conflict. Missing state schema requires the normal migration of the installed app; an unavailable backend never silently disables checks.

## Recover an abandoned reservation

If an interrupted run reserved a resource that is still absent, adoption cannot create that resource. Review the failure, then explicitly release only its unresolved reservation:

```bash
bench --site SITE provisioning recover --resource consumer_app:setting
bench --site SITE provisioning recover --resource consumer_app:setting --apply
```

Recovery requires System Manager, native read/create permissions, the execution lock on confirmation and a clean transaction. It never releases confirmed ownership, another consumer's reservation or an existing record. Python uses `provisioner.recover("consumer_app:setting", dry_run=False)` inside `execution_lock()`; `get_schema("recovery")` describes its JSON result. No resource data is created or deleted.

## Pending or interrupted history

A `pending` transaction outcome means no final commit/rollback was observed; it does not mean nothing was persisted. Keep the execution lock through the caller's decision. After connection/process loss, the next tracked mutation records the unknown outcome; history reads remain read-only. Review unresolved ownership separately: adopt an existing target or explicitly recover an absent target. Never infer ownership from a successful history entry alone.

## External sources

| Symptom                                                                | Check                                                                                                                                                                                            |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `must be absolute`, `is not a directory` or `has no provisioning.json` | Each `provisioning_sources` entry is `{"path": "<absolute directory>"}` and the directory contains `provisioning.json` at its root.                                                              |
| `is an app name`                                                       | The source name equals an installed app, an app of the Bench, `frappe` or `frappe_provisioning`. Choose a name no app uses.                                                                      |
| `requires apps that are not installed`                                 | Install the app, or set `"when_missing": "skip"` on the group when the site legitimately lacks it.                                                                                               |
| `contains no manifests` or a plan without the expected files           | Group paths are relative to the source root; files must end in `.json` and no path component may start with a dot. Run `bench --site <site> provisioning sources` to see manifest counts.        |
| `groups ... overlap`                                                   | A directory is listed together with one of its subdirectories. Keep each file in exactly one group.                                                                                              |
| `untrusted_repository`                                                 | Git refuses a checkout owned by another user, common with mounted volumes. Make the Bench user own the checkout, or add it with `git config --global --add safe.directory <path>` for that user. |
| `requires a clean Git checkout`                                        | Commit or discard local changes below the source, check out a commit, or disable `require_clean_git` outside production.                                                                         |
| `already declared` between two sources                                 | A base and an environment source declare the same resource. Keep it in one source; overrides are not supported.                                                                                  |

See [external sources](external-sources.md).

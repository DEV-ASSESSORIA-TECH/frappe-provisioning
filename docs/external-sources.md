# External sources

An external source is a directory of manifests that does not belong to any installed app, such as a checkout of a configuration repository. The coordinating app reads it from the site configuration; embedded integrations load it explicitly. It uses the same manifest format, handlers, policies, ownership and history as an app.

<div class="admonition tip" markdown>
<p class="admonition-title">When to use one</p>

Use an app hook when the configuration ships with the code that needs it. Use an external source when the configuration belongs to an environment: one site, or one group of sites, with its own review and release cycle.

</div>

## Declare the source on the site

List each source in `site_config.json` with an absolute path:

```json title="sites/<site>/site_config.json"
{
	"provisioning_sources": [
		{"path": "/srv/provisioning/base"},
		{"path": "/srv/provisioning/production"}
	]
}
```

Or with Bench:

```bash
bench --site <site> set-config -p provisioning_sources '[{"path": "/srv/provisioning/production"}]'
```

- Each entry is an object with only `path`. The path must be absolute and name an existing directory.
- Sources load after all installed apps, in the listed order.
- A list in `common_site_config.json` applies to every site of the Bench that does not set its own.
- Only server administrators edit the site configuration; it is the trust boundary of external sources.

## Describe the source

Each source has a `provisioning.json` descriptor at its root:

```json title="/srv/provisioning/production/provisioning.json"
{
	"$schema": "https://raw.githubusercontent.com/DEV-ASSESSORIA-TECH/frappe-provisioning/v0.6.0/frappe_provisioning/schemas/source-v1.schema.json",
	"format_version": 1,
	"name": "production",
	"groups": [
		{"path": "core"},
		{"path": "consumer_app", "requires_apps": ["consumer_app"]},
		{"path": "optional_app", "requires_apps": ["optional_app"], "when_missing": "skip"}
	],
	"document_doctypes": ["ToDo", "Note"],
	"require_clean_git": true
}
```

| Attribute           | Required | Meaning                                                                                                        |
| ------------------- | -------- | -------------------------------------------------------------------------------------------------------------- |
| `format_version`    | yes      | Always `1`.                                                                                                    |
| `name`              | yes      | Consumer name of the source: lowercase letters, digits and `_`, starting with a letter.                        |
| `groups`            | yes      | Non-empty list of directories or files to read, in order.                                                      |
| `document_doctypes` | no       | DocTypes admitted for `document` and `singleton` resources, as the `provisioning_document_doctypes` hook does. |
| `require_clean_git` | no       | When `true`, plan and apply fail unless the source is a committed Git checkout without uncommitted changes.    |
| `$schema`           | no       | Editor validation; ignored at runtime.                                                                         |

Unknown attributes are errors, and every descriptor error is reported at once.

### Name

The name plays the role of an app name. It appears in declaration sources (`production:core/todo.json#0`), in dependencies (`production:todo-priority`), as the owner of the resources and in history.

It cannot be the name of an installed app, of an app present in the Bench, `frappe` or `frappe_provisioning`, and two configured sources cannot share it. This keeps a directory from taking over resources owned by an app installed later. Changing the name of a source changes the owner of its resources: adopt them again under the new name.

### Groups

| Attribute       | Required | Meaning                                                                                |
| --------------- | -------- | -------------------------------------------------------------------------------------- |
| `path`          | yes      | Directory or file below the source root, with `/` separators.                          |
| `requires_apps` | no       | Apps that must be installed on the site for this group to load.                        |
| `when_missing`  | no       | `error` (default) or `skip`, when a required app is missing. Requires `requires_apps`. |

- A directory group reads every `*.json` file below it, including subdirectories, ordered by relative path.
- Entries whose names start with a dot (`.git`, `.github`, `.draft.json`) are not read. Symbolic links to directories are not followed; linked files must stay inside the source.
- A group path cannot be the root, the descriptor, a hidden entry or outside the source. Groups cannot overlap: each file belongs to one group.
- An active group with no manifest is an error, which catches a mistyped path.
- A skipped group is reported, never read: a missing app with `when_missing: "skip"` does not make its files valid.

The order of groups and files never replaces dependencies: declare `depends_on` when one resource needs another.

## Organize a configuration repository

One repository per environment keeps review, release and rollback independent:

```text
provisioning-production/
├── provisioning.json
├── core/
│   ├── roles/
│   │   └── reviewer.json
│   └── todo/
│       └── todo.json
├── consumer_app/
│   ├── note/
│   │   └── note.json
│   └── settings/
│       └── consumer-settings.json
└── optional_app/
    └── todo/
        └── todo-review.json
```

Conventions:

- **One group per target app.** Name the directory after the app whose DocTypes it changes and declare `requires_apps`. Resources on DocTypes of Frappe itself go in `core`, without requirements.
- **Subdirectories by DocType or module.** Use lowercase names with hyphens. Keep the manifests of one DocType together: `todo/todo.json`, `note/note.json`.
- **Small, themed manifests.** One concern per file is easier to review than one file per environment.
- **Stable IDs.** Give every resource an `id` named after its target, such as `todo-priority` or `role-reviewer`. IDs are scoped to the source, so dependencies read `production:role-reviewer`.
- **`$schema` in every manifest and in the descriptor**, pinned to the release in use, for editor validation.
- **No secrets.** Manifests are plain files in a repository; keep credentials in the site configuration.

### Shared base and environment sources

Several environments often share most of their configuration. Declare two sources on each site: a shared one and an environment one.

```json title="sites/<site>/site_config.json"
{
	"provisioning_sources": [
		{"path": "/srv/provisioning/base"},
		{"path": "/srv/provisioning/production"}
	]
}
```

```json title="/srv/provisioning/production/core/todo/todo.json"
{
	"policy": "managed",
	"resources": [
		{
			"type": "property_setter",
			"id": "todo-priority-default",
			"depends_on": ["base:todo-priority"],
			"spec": {"doc_type": "ToDo", "field_name": "priority", "property": "default", "value": "High"}
		}
	]
}
```

The environment source adds declarations and can depend on the base. It cannot override a base declaration: declaring the same resource twice fails as a duplicate. Environment overrides are planned under [provisioning profiles](roadmap.md#engine).

## Git revisions

When a source is inside a Git work tree, each plan and apply records:

- the commit of `HEAD`,
- the tags pointing at it,
- whether files below the source directory have uncommitted changes.

Provisioning runs only the local `git` command, read-only and without network access, hooks or file-system monitors; inherited `GIT_*` variables are ignored. Changes outside the source directory, in the same repository, do not count.

The text report starts with one line per source:

```text
Source production: /srv/provisioning/production at 3f2c1a9b7d4e (v2026.12.1)
    skipped optional_app: missing optional_app
```

JSON reports carry the same data in `sources`, and history keeps it in each apply result:

```json
"sources": [
	{
		"name": "production",
		"kind": "path",
		"root": "/srv/provisioning/production",
		"require_clean_git": true,
		"groups": [
			{"path": "core", "status": "active"},
			{"path": "optional_app", "status": "skipped", "requires_apps": ["optional_app"], "missing_apps": ["optional_app"]}
		],
		"revision": {"vcs": "git", "commit": "3f2c1a9b7d4e…", "tags": ["v2026.12.1"], "dirty": false}
	}
]
```

When the revision cannot be read, `revision` is `{"vcs": null, "reason": ...}` with one of `git_unavailable`, `not_a_repository`, `untrusted_repository` (Git refuses a directory owned by another user) or `git_failed`.

With `require_clean_git`, plan, apply and adoption fail when the source has no readable revision, no commit or uncommitted changes. The descriptor, active manifests and their symbolic-link targets must be tracked by Git, including files covered by ignore rules. Ignored files outside the consumed configuration do not block execution. Enable it in production so that every apply corresponds to a reviewed commit.

### Release a configuration

1. Review changes in a pull request on the configuration repository.
1. Tag the reviewed commit, for example `v2026.12.1`.
1. On the server, check out the tag: `git -C /srv/provisioning/production fetch --tags && git -C /srv/provisioning/production checkout v2026.12.1`.
1. Run `bench --site <site> provisioning plan`, then `apply`.
1. To roll back, check out the previous tag and apply again. Provisioning never deletes resources: removing a declaration does not remove what it created.

Provisioning does not fetch, check out or authenticate. Fetching sources from a remote repository is on the [roadmap](roadmap.md#external-sources).

## Inspect sources

```bash
bench --site <site> provisioning sources
```

```text
Source production: /srv/provisioning/production at 3f2c1a9b7d4e (v2026.12.1)
    core: 4 manifest(s)
    consumer_app: 2 manifest(s)
    optional_app: skipped, missing optional_app
```

The command validates the configuration and the descriptors, counts manifests and reads revisions, without reading manifest content or writing anything. It exits with status 1 when a source is invalid or fails `require_clean_git`. `--format json` prints a document described by `get_schema("sources")`.

## Use sources in commands

Everything that accepts app names accepts source names:

```bash
bench --site <site> provisioning plan
bench --site <site> provisioning adopt --pending --app production
bench --site <site> provisioning history list --app production
```

- `plan` and `apply` read all installed apps, then all configured sources.
- `Provisioner.from_apps("production")` selects only that source; dependencies outside the selection fail, as for apps. All configured paths, descriptor JSON and source names remain checked for namespace conflicts. Group paths, app requirements and manifests are validated only for selected sources; errors in unselected groups do not block the selection.
- `document_doctypes` joins the admission of the run, as each app's hook does.
- Sources contain only JSON. Resource types come from the native handlers and from installed apps' `provisioning_handlers`.

## Embedded use

Without the coordinating app, load a source explicitly:

```python title="consumer_app/provisioning.py"
import frappe
from frappe_provisioning.api import Provisioner, default_handlers, load_external_source

source = load_external_source(
    "/srv/provisioning/production",
    installed_apps=frappe.get_installed_apps(),
    reserved_names=frappe.get_all_apps(with_internal_apps=True),
)
provisioner = Provisioner(
    manifests=[],
    handlers=default_handlers(admitted_doctypes=source.document_doctypes),
    sources=[source],
)
plan = provisioner.plan()
```

`Provisioner(sources=...)` reads each source after the explicit `manifests`; a source name equal to a manifest app name fails. Admission stays explicit: pass `source.document_doctypes` to the handlers only if you accept them. `provisioner.describe_sources()` returns the descriptions with current revisions.

## Validate a configuration repository in CI

The descriptor and manifests have offline schemas: `source-v1.schema.json` and `manifest-v1.schema.json`, published in the package and in the repository. Any Draft 2020-12 validator can check them without a site, for example:

```bash
check-jsonschema --schemafile source-v1.schema.json provisioning.json
check-jsonschema --schemafile manifest-v1.schema.json $(find . -name '*.json' -not -name provisioning.json -not -path './.*')
```

Schemas check structure. Group paths, installed apps, DocTypes, dependencies and permissions are checked by `bench provisioning sources` and `plan` on a site.

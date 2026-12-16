# Concepts

A manifest declares the desired configuration. A plan compares that declaration with the site; apply executes the changes permitted by the policy.

<div class="grid fp-concepts" markdown>

<div class="card" markdown>

**Manifest**

A consumer-owned JSON file containing resource declarations.

[Structure and policies](manifest-format.md)

</div>

<div class="card" markdown>

**Resource**

One configuration item: a field, property, document or Single.

[Choose a type](resource-types.md)

</div>

<div class="card" markdown>

**Handler**

The implementation that validates, reads and writes one resource type.

[Handler contract](architecture.md#handlers)

</div>

</div>

## How they relate

### From desired state to plan

```mermaid
%%{init: {"flowchart": {"curve": "basis", "rankSpacing": 20, "nodeSpacing": 24, "padding": 10, "wrappingWidth": 96, "minNodeWidth": 64}, "themeVariables": {"fontFamily": "Inter, Arial, sans-serif", "fontSize": "16px"}}}%%
flowchart LR
    accTitle: Planning without writes
    accDescr: The manifest and current site state produce a plan without writing data.
    inputs("Manifest + site"):::input --> plan("Plan"):::output
    classDef input stroke:#3b82f6,stroke-width:1.5px
    classDef process stroke-width:1.25px
    classDef output stroke:#10b981,stroke-width:1.5px
```

A plan identifies creates, updates, unchanged resources and violations. **Drift** is the difference between the declaration and current state; the policy decides how to handle it.

### From apply to verification

```mermaid
%%{init: {"flowchart": {"curve": "basis", "rankSpacing": 20, "nodeSpacing": 24, "padding": 10, "wrappingWidth": 96, "minNodeWidth": 64}, "themeVariables": {"fontFamily": "Inter, Arial, sans-serif", "fontSize": "16px"}}}%%
flowchart LR
    accTitle: Applying and verifying
    accDescr: Apply recalculates the plan, executes permitted writes and verifies resources afterwards.
    plan("Plan"):::input --> apply("Apply"):::process --> verify("Verify"):::output
    classDef input stroke:#3b82f6,stroke-width:1.5px
    classDef process stroke-width:1.25px
    classDef output stroke:#10b981,stroke-width:1.5px
```

Before writing, `apply()` recalculates the plan. Afterwards it rereads resources to verify policies and detect instability.

Consumers declare manifests and handlers through hooks or explicit sources. A site can also list [external sources](external-sources.md): directories of manifests outside any app, such as a configuration repository. Embedded integrations choose when to call the API; the Frappe adapter reads only selected installed consumers and configured sources.

<div class="admonition warning" markdown>
<p class="admonition-title">Scope and transactions</p>

Without an explicit state store, `managed` updates matching records without ownership tracking. Opt-in ownership requires existing managed records to be adopted before writes. Execution state describes progress and the active batch, not transaction durability.

</div>

## Terms

| Term              | Meaning                                                                                                                                               |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Consumer app      | A Frappe app that supplies manifests and handlers through hooks or explicit configuration.                                                            |
| Consumer          | A consumer app or an external source: the namespace of resource IDs, sources and ownership.                                                           |
| External source   | A directory of manifests outside any installed app, described by its own `provisioning.json` and identified by a source name.                         |
| Source descriptor | The `provisioning.json` file at the root of an external source: name, groups, admission and Git requirement.                                          |
| Source group      | A directory or file of an external source, read recursively and active only when its required apps are installed.                                     |
| Source revision   | The Git commit, tags and uncommitted-change state of an external source, recorded in reports and history.                                             |
| Manifest          | A file that declares resources. Shipped by a consumer app.                                                                                            |
| Resource          | One unit of configuration declared in a manifest, such as a custom field or a document.                                                               |
| Resource type     | The kind of a resource. Each resource type has exactly one handler.                                                                                   |
| Resource ID       | An optional app-scoped identifier of a declaration, independent of its handler key.                                                                   |
| Dependency        | An explicit prerequisite identified by a resource ID.                                                                                                 |
| Document identity | A name or field combination used to locate a document, independent of the declaration ID.                                                             |
| Admission         | Explicit configuration permitting a DocType for the document handler; grants no native permissions.                                                   |
| Single            | A DocType with one logical document identified by its DocType name, including before values are persisted.                                            |
| Child table       | A parent field containing child documents saved through the parent ORM lifecycle.                                                                     |
| Row key           | One or several ordinary child fields that identify a row within its table and parent.                                                                 |
| Table strategy    | Explicit replace, merge or append semantics, independent of the resource policy.                                                                      |
| Key               | The string that identifies a resource among the resources of its type, built by the handler from the spec.                                            |
| Spec              | The attributes of a resource, as declared in the manifest.                                                                                            |
| Source            | Where a resource is declared: consumer, manifest path and position (`app:path#index`).                                                                |
| Handler           | The code that reads, creates, updates and deletes the resources of one resource type.                                                                 |
| Policy            | The rule that decides what a handler does with a resource that already exists on the site.                                                            |
| Comparison        | Handler-defined equality rules that produce differences between declared and current fields.                                                          |
| Missing           | An absent field, distinct from an explicit null in structured comparison.                                                                             |
| Change            | What a plan does with one resource: an action and the differences found.                                                                              |
| Action            | `create`, `update`, `unchanged` or `violation`.                                                                                                       |
| Violation         | A resource whose policy only allows checking, and which does not match the site.                                                                      |
| Unstable          | A managed resource that differs after apply, including initially unchanged resources, or a resource created by the apply that differs or disappeared. |
| Applied           | A write from a completed execution batch, independent of commit status.                                                                               |
| Planning effect   | A handler's description of a planned schema write, visible to dependent resources while planning.                                                     |
| Plan              | The list of changes needed to make the site match the manifests. Computing a plan changes nothing.                                                    |
| Apply             | Executing a plan on the site.                                                                                                                         |
| Ownership         | The record that a resource is managed by Frappe Provisioning, and by which consumer.                                                                  |
| Drift             | A difference between a manifest and the site.                                                                                                         |

Use the English terms in code without synonyms. Add a term to the English source before using it in code.

## Cooperative ownership

Ownership checks apply to callers using the same enabled state store. Native forms, unrelated writers and explicit `store=None` retain their native or legacy behavior. Ownership supplements native permissions; it is not an access-control boundary.

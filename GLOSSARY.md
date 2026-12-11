# Glossary

Terms used in code, tests and documentation. Use these words and no synonyms.

| Term | Meaning |
|---|---|
| Manifest | A file that declares resources. Shipped by a consumer app. |
| Resource | One unit of configuration declared in a manifest, such as a custom field or a document. |
| Handler | The code that reads, creates, updates and deletes one kind of resource. |
| Policy | The rule that decides what a handler does with a resource that already exists on the site. |
| Plan | The list of changes needed to make the site match the manifests. Computing a plan changes nothing. |
| Apply | Executing a plan on the site. |
| Drift | A difference between a manifest and the site. |
| Ownership | The record that a resource is managed by Frappe Provisioning, and by which app. |
| Consumer app | A Frappe app that declares manifests or handlers through its hooks. |

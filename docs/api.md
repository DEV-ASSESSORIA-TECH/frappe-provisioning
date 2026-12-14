# Python API

Frappe Provisioning is a library with an optional coordinating Frappe app. Native handlers require an initialized, connected Frappe site. The caller owns connection lifecycle, permissions and transactions.

## Selected consumer hooks

```python
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
result = provisioner.apply()
```

Selection reads only the selected installed apps, in installation order. No arguments selects all installed apps. Native handlers are always available, even when the Provisioning app is not installed. Identical handler paths consolidate; conflicting implementations fail. Missing dependencies outside the selection fail before handler reads.

`plan()` writes nothing. `apply()` reloads manifests and builds a fresh plan; it never connects, commits, rolls back or disconnects. The return type is `Plan`, including violations and unstable resources. Violations block apply. MariaDB schema changes retain native implicit-commit limits.

## Explicit configuration

```python
from pathlib import Path
from frappe_provisioning.api import ManifestSource, Provisioner, default_handlers

provisioner = Provisioner(
    manifests=[ManifestSource("consumer_app", Path(__file__).parent, ("manifests",))],
    handlers=default_handlers(admitted_doctypes=["ToDo"]),
)
```

`ManifestSource(app, root, paths)` identifies a consumer namespace, a permitted root and relative JSON files or directories. Directory JSON files load in name order. Paths and symlinks cannot escape the root; reads recheck this boundary. Explicit configuration does not discover hooks.

`default_handlers()` returns fresh custom-field, property-setter, document and singleton handlers. Explicit DocType admission defaults to empty and grants no native permissions. Custom handlers can be supplied as instances keyed by resource type.

Document handlers accept `admitted_doctypes=` and expose `set_admitted_doctypes()` for factory configuration. A legacy no-argument constructor retains hook-based admission. Factories configure fresh instances, including subclasses with no-argument constructors.

## Coordination

The app's Bench commands and `engine.plan()` / `engine.apply()` coordinate every installed consumer. Embedded consumers choose their own invocation and scope. Choose one coordinator for a resource set; installing the app does not automatically execute provisioning. Overlapping explicit calls remain the caller's responsibility.

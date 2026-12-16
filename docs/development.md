# Contributing

Conventions, development setup and test instructions live in the [repository contributing guide](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/blob/main/CONTRIBUTING.md).

To extend handlers or integrate the library, see [architecture](architecture.md) and the [Python API](api.md).

Ownership/history acceptance uses disposable app sites and a wheel-only consumer with an external durable backend. It covers independent transaction rollback, real failed DDL, permission checks, native exceptions, pagination and termination of a separate provisioning process. History reads must not recover state; the next locked mutation records interruption, while reservation recovery remains explicit.

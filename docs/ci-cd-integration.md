# CI/CD Integration

This guide automates provisioning in a **consumer's delivery pipeline**.

<div class="admonition note" markdown>
<p class="admonition-title">Validation goal</p>

After apply, prove the plan has no remaining writes or violations. A plan that exits 0 alone does not prove convergence.

</div>

## Validate on a disposable site

Use an isolated Bench/site with the supported Frappe version, database and Redis. Install the consumer and its dependencies. For the CLI path, also register and install the Provisioning app. A complete Bench bootstrap is available in the project's [integration workflow](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/blob/main/.github/workflows/ci.yml).

Add this step after your existing Frappe pipeline has created that environment. Replace the Bench path, site and consumer package with your fixture values:

```yaml title=".github/workflows/consumer-ci.yml"
- name: Verify provisioning on a disposable site
  working-directory: /home/runner/frappe-bench
  env:
    SITE: provisioning-ci.localhost
  shell: bash
  run: |
    set -euo pipefail
    bench --site "$SITE" provisioning plan
    bench --site "$SITE" provisioning apply
    bench --site "$SITE" execute consumer_app.provisioning_ci.assert_converged
```

The CLI collects every installed consumer. Keep only the intended fixtures on this test site. Put this read-only assertion in the consumer's `provisioning_ci.py`:

```python title="consumer_app/provisioning_ci.py"
from frappe_provisioning.api import Provisioner
from frappe_provisioning.engine.resource import ProvisioningError


def assert_converged():
    plan = Provisioner.from_apps("consumer_app").plan()
    if plan.violations or plan.writes:
        raise ProvisioningError("Provisioning is not converged")
```

`plan` exits 0 when it proposes managed writes without violations, so a successful plan alone does not prove idempotence. The explicit post-apply assertion checks that no writes remain. Apply itself exits 1 on final instability, even though it commits the open transaction in that case.

PR jobs should use disposable hosted runners or equally isolated runners without deployment credentials. Do not run untrusted PR code against an operational Bench or privileged self-hosted deployment runner.

## Embedded-only consumers

The coordinating app is unnecessary when the consumer owns invocation. In `consumer_app/provisioning_ci.py`, this wrapper owns its transaction explicitly:

```python title="consumer_app/provisioning_ci.py"
import frappe

from frappe_provisioning.api import Provisioner, execution_lock
from frappe_provisioning.engine.resource import ProvisioningError


def apply_and_check():
    with execution_lock():
        try:
            provisioner = Provisioner.from_apps("consumer_app")
            result = provisioner.apply()
            if result.unstable:
                raise ProvisioningError("Provisioning is unstable")
            final_plan = provisioner.plan()
            if final_plan.violations or final_plan.writes:
                raise ProvisioningError("Provisioning is not converged")
            frappe.db.commit()
        except BaseException:
            frappe.db.rollback()
            raise
```

Call it with `bench --site "$SITE" execute consumer_app.provisioning_ci.apply_and_check` instead of the CLI step. Bench supplies the connected site context; the consumer supplies the commit/rollback. This wrapper treats instability as a failure and requests rollback, unlike the CLI's instability behavior. MariaDB DDL commits remain irreversible by that rollback in both modes.

## Apply during a controlled deployment

Use a separate deployment job for a reviewed commit/tag, with an approved environment and deployment credentials unavailable to PRs. Install that exact consumer version and compatible dependencies first, perform required native migrations, then invoke one coordinator:

```bash title="Deployment job"
set -euo pipefail
bench --site "$SITE" provisioning plan
bench --site "$SITE" provisioning apply
bench --site "$SITE" execute consumer_app.provisioning_ci.assert_converged
```

Keep `plan` as a reviewable log; do not parse its human-readable output as a stable API. Apply rebuilds its plan, so a previous preview is not a reservation or guaranteed identical set of writes. Redact sensitive values before storing logs or artifacts.

Serialize cooperating deployments for the same site. A workflow concurrency group only coordinates that workflow; it does not lock the site against CLI users, other repositories or processes. The CLI apply uses a database-wide MariaDB advisory lock; embedded consumers must enter the explicit [execution lock](api.md#execution-lock) before discovery and retain it through their commit/rollback. This coordinates cooperating Provisioning callers, not unrelated site writes.

A failure should stop the deployment and retain diagnostics, not trigger blind retries. DDL can commit preceding work, so evaluate partial execution before rerunning. See [troubleshooting](troubleshooting.md#failed-apply-after-a-schema-change).

## Pin the library dependency

Use a verified tag, commit or wheel as described in [installation](index.md#embedded-library). Use an exact package version from PyPI only after that version is published. A package installation does not install Frappe or automatically apply manifests.

## Machine-readable reports

```bash
bench --site "$SITE" provisioning plan --format json > plan.json
bench --site "$SITE" provisioning apply --format json > apply.json
```

Store reports as reviewed deployment artifacts. Values remain excluded unless explicitly requested.

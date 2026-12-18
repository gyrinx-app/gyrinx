# Move Gyrinx database setup out of Cloud Run startup

**Proposal for review · 13 December 2026**

A web instance should start Gunicorn and serve traffic without applying migrations or creating an administrator. Cloud Build should promote an image only after a Cloud Run Job running that exact image has verified the production database. Keep the previous revision serving throughout a compatible upgrade.

## Why this is worth doing

On 13 December, four scale-outs took 55–62 seconds to pass the HTTP startup probe. Gunicorn started 41–50 seconds after the scale-out request. All four reported no migrations and an existing administrator. In the 06:10 UTC burst, those milestones occurred at +27s and +45s, Gunicorn at +47s and readiness at +58s. Of 41 overnight pool timeouts, 33 were on new instances. Removing the serial commands should recover much of that time. Measure the result before attributing any change in pool errors to it.

Before cutover, the live main trigger used [cloudbuild.yaml](../../cloudbuild.yaml) with a 30-minute timeout. It tried to cancel older builds, published both commit and latest tags, then updated a service routing 100% to the latest revision. [docker/entrypoint.sh](../../docker/entrypoint.sh) ran both commands on every boot. The production database has backups and point-in-time recovery enabled. Verify a recent successful backup and rehearse restoration before cutover.

The existing export job in europe-west2 is gyrinx-dumpdata. It references the latest tag and overrides the image command with manage. Leave that job alone.

## What gates a release

The [operator runbook](../deployment.md) covers provisioning, enabling writes, rollback and recovery. The build controller uses the public repository's GitHub API, the Cloud SDK and the Python standard library. Unavailable or rate-limited commit verification fails before ownership is claimed.

| Phase | Evidence required before proceeding |
| --- | --- |
| Claimed | Current main, descendant of the recorded commit, valid build digest and an idle [Cloud Storage generation](https://docs.cloud.google.com/storage/docs/request-preconditions) claimed conditionally |
| Preparing | One expected serving revision, separate job identity, matching Cloud SQL attachment, secret bindings, database target and exact candidate digest |
| Migrating | One task with [zero retries](https://docs.cloud.google.com/run/docs/configuring/max-retries). [Wait for completion](https://docs.cloud.google.com/run/docs/execute/jobs) and match execution arguments, build ID and digest |
| Deploying | Old revision still serving, tagged candidate at 0%, matching digest, successful container health and readiness conditions |
| Promoting | Remove the temporary tag while [moving traffic](https://docs.cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration). Verify a single ready revision serving 100% |
| Publishing | Apply commit and latest tags to the verified digest, then conditionally return the release record to idle |

A cancelled build can leave a running execution. Losing ownership blocks subsequent conditional writes. Only an operator can reconcile an abandoned generation after inspecting actual external operations. Never clear a lock simply because time has passed.

The release job defaults to `manage migrate --check`. The initial bootstrap uses the existing production settings because the serving image can predate this change. Cloud Build updates the job to use the candidate image and unpooled release settings, then overrides the arguments for that execution. The check-only cutover refuses a pending migration or missing administrator.

Apply mode runs all forward migrations under a PostgreSQL session advisory lock, including [multiple leaves](../../gyrinx/migration_graph.py) and Django post-migration hooks. A fresh graph must have no pending migrations before administrator provisioning. The existing administrator's password and privileges remain untouched. Session replacement or an unexpected account state fails the job. A session lock cannot exclude legacy containers running plain migrate, which is why cutover requires a schema freeze.

The startup query runs once per Gunicorn worker. The HTTP probe still performs no SQL. A successful probe demonstrates database access and application startup. Operator checks must still cover representative pages and task delivery. Background provisioning remains enabled in production, so candidate startup can provision task infrastructure before traffic shifts.

## Rollout and acceptance

**1. Prove the pipeline away from production.** Use the built image, an isolated Cloud SQL restore with representative data, separate credentials and a private test service. Disable outbound integrations and production task delivery. Exercise a fresh database, an already-current database, a realistic upgrade with multiple leaves and a second run. Compare migration records, administrator identity and representative row counts independently. Verify the old image can read and write after the upgrade. Audit non-atomic migrations and operations that take exclusive locks.

**2. Rehearse the production wiring.** Drain outstanding builds and prevent deployments from older pipeline definitions. Establish a short schema freeze. Provision the identities, state object and job. Run a check-only execution using a verified current image and a supported read-only command such as manage migrate --check. Verify the target, network path and secret bindings. This check does not prove DDL rights. Keep release permissions and commands under review.

**3. Cut over without schema changes.** Verify an empty migration plan and an existing administrator before the first mutating release job. Abort if either differs. Keep schema changes frozen while any boot-migrating revision can receive traffic, including tagged routes and old task targets. Remove the two foreground commands from the candidate entrypoint, run the full gated release and promote explicitly. Keep the previous revision available for this schema-neutral rollback. Avoid concurrent manual deploys. Verify background task provisioning still succeeds.

**4. Establish a safe rollback target.** Deploy a second schema-neutral revision through the same path. Confirm both current and rollback revisions are free of startup migrations and legacy revisions are drained and untagged. Only then lift the freeze. Use a small additive migration as the first real change. Check old and new application reads and writes, in-flight tasks, and a traffic rollback in rehearsal. Defer column removals and incompatible constraints until every possible serving version tolerates them.

| Rehearsal | Required observation |
| --- | --- |
| Bad secret, wrong database, denied IAM or failed migration | Build fails visibly. Serving revision, traffic and latest tag stay unchanged. |
| Two builds finish in reverse order, or two executions start | At most one release mutates the database. An older image cannot replace a newer one. |
| Cancel the build during migration or after submitting promotion | A successor cannot proceed until execution and traffic are reconciled. |
| Kill the job after a partial non-atomic operation | No automatic retry. Document how to inspect and repair the partial state before resuming. |
| Migration succeeds but readiness or smoke check fails | Old revision still serves against the upgraded schema. No success notification. |
| New revision fails after promotion | Restore traffic to the recorded compatible revision and verify it. Leave schema intact. |
| Scale out after cutover | Web logs show no migration or administrator work. Task provisioning and health checks still succeed. |

Record scale-out to probe success, Gunicorn boot time, pool timeouts, delivered 503s and request latency over at least ten comparable starts. Aim for median readiness below 25 seconds and compare the tail against the 55–62 second baseline. This is a performance target, not a guarantee. Report insufficient samples explicitly. Keep concurrency at 40 during measurement.

## Operator recovery

Stop promotion on uncertainty. Identify the owner, exact execution and current serving revision. If migration failed, inspect committed migration records and actual database objects. Repair forward with a reviewed change before resuming. Never automatically fake or reverse migrations. If the schema is incompatible with the serving version, pause affected writes, assess data loss and use a rehearsed forward fix or recovery to a separate restored instance. Point-in-time recovery is a last resort requiring an explicit cutover decision and reconciliation of intervening writes.

## Rehearsal on 13 December 2026

Cloud Build built the candidate images in a temporary repository. The release script ran from the worktree using operator credentials against an internal-only Cloud Run service and a separate Cloud SQL clone. The web and job identities had Cloud SQL access restricted to the clone. The test used independent secrets and disabled task provisioning. The production trigger, IAM bindings for its future build identity and live task delivery remain untested.

- A new local PostgreSQL database rejected check mode, applied the migration graph in 368 seconds, passed check mode and accepted a second apply with no pending changes. The cloud clone was already current. The apply execution there took 8.4 seconds inside the command and exercised post-migration hooks and the administrator check. It did not exercise new DDL on a busy database.
- The clone recorded 803 migrations, 5,232 accounts, 11,089 lists and 73,121 fighters before and after the rehearsal. A deliberately incorrect target failed once with no retry.
- Cloud Storage rejected a stale generation with HTTP 412. A real change to main stopped the superseded build before ownership. An early configuration check failure left the record blocked until reconciled.
- A revision without a tag reported Ready at 0% before starting an instance. The corrected deployment used a temporary tag, verified ContainerHealthy before promotion and removed the tag when moving the private service to 100%. Traffic rollback and restoration both succeeded.
- Four starts took 14.3–15.6 seconds from the instance start log to the successful probe. These were deployment starts with task provisioning disabled. Verify the target on production scale-outs separately.

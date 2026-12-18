# Deployment

Gyrinx is deployed on Google Cloud Platform using Cloud Run for the application and Cloud SQL for the database. The deployment process is fully automated through GitHub and Google Cloud Build.

## Architecture Overview

```mermaid
graph LR
    subgraph "GitHub"
        Repo[Repository]
        Actions[GitHub Actions]
    end

    subgraph "Google Cloud"
        Build[Cloud Build]
        Registry[Artifact Registry]
        CloudRun[Cloud Run]
        CloudSQL[Cloud SQL]
        LoadBalancer[Load Balancer]
    end

    Repo --> Actions
    Actions --> Build
    Build --> Registry
    Registry --> Job[Cloud Run release job]
    Job --> CloudSQL
    Job --> CloudRun
    CloudRun --> CloudSQL
    LoadBalancer --> CloudRun
```

## Deployment Pipeline

[Cloud Build](../cloudbuild.yaml) pushes a unique image per build, then [the release script](../scripts/cloud_run_release.py) claims a generation of the private release record. The candidate must be the current main commit and descend from the recorded release. A failed GitHub lookup stops the build. A build waits up to five minutes for the current owner before failing. Never cancel a migrating build to make room for a newer commit.

The job and service use the same image digest. The job has one task and no retries. A temporary preflight tag makes Cloud Run start the candidate at 0% traffic. Workers check access to the migration table before the HTTP startup probe can pass. Cloud Build requires both Ready and ContainerHealthy, verifies the preflight tag still receives 0%, and removes it at promotion. Cloud Build switches traffic to the ready revision explicitly, verifies the result and then publishes the commit and latest tags. A failed step after claiming ownership leaves the owner recorded for recovery. See the [design and rehearsal checklist](technical-design/cloud-run-release-job.md).

### One-time cutover

Freeze schema changes and drain old builds before merging the pipeline. Verify a recent backup, the rollback revision and effective IAM. Create a private, versioned, uniform-access bucket named `PROJECT_ID-gyrinx-release`. Keep this separate from public uploads. Use a dedicated build identity with access to the release object, registry, Cloud Run job updates and execution with overrides, service updates and both run-as identities. Preserve access to the notification secret and build logs. Use a dedicated job identity with Cloud SQL client access restricted to the target instance and permission to read only DB_CONFIG, SECRET_KEY and DJANGO_SUPERUSER_PASSWORD secret references. The web identity must not have release ownership or job execution privileges. Configure build failure alerts before activation.

Run from a trusted operator environment with gcloud pointed at the correct project. Read the serving revision and commit from the live service and confirm both independently. In production, the build identity has the custom gyrinxReleaseOperator role on the service and job. Reading child resources also requires the project-level gyrinxReleaseStatus role, which allows only run.revisions.get, run.executions.get and run.operations.get. The Cloud SDK slim image exposes its Python interpreter through `gcloud info`.

The helper creates a new job from the serving digest, runs `manage migrate --check` and seeds a new state object only if that succeeds. It cannot replace existing state. A failure after job creation requires inspecting that job before retrying.

```bash
.codex/run.sh python -m scripts.provision_release_job \
  --project="$PROJECT_ID" --region=europe-west2 --service=gyrinx \
  --job-account="$JOB_ACCOUNT" --instance="$INSTANCE_CONNECTION_NAME" \
  --database="$DB_NAME" --revision="$REVISION" --commit="$SHA" \
  --state="gs://$PROJECT_ID-gyrinx-release/state.json"
```

The first two deployments must have no pending migrations. In check mode the job also requires the configured active administrator to exist. Verify both revisions boot without migrating, legacy revisions cannot receive requests, and background task delivery still works. Only then enable apply mode. Use a conditional write, stop on any mismatch and keep a copy of the previous generation.

```bash
set -euo pipefail
state="gs://$PROJECT_ID-gyrinx-release/state.json"
generation=$(gcloud storage objects describe "$state" --format='value(generation)')
record=$(gcloud storage cat "$state#$generation")
updated=$(printf '%s' "$record" | jq -ce 'select(.phase=="idle" and .mode=="check" and .previous!=null) | .mode="apply"')
printf '%s' "$updated" | gcloud storage cp - "$state" --if-generation-match="$generation"
```

### Recover a blocked release

1. Stop new releases. Inspect the exact state generation, build ID, candidate digest, job executions and serving traffic. A cancelled waiter can leave the job running. When no execution name is recorded, match RELEASE_BUILD against execution environments. Wait for terminal operations. Never break ownership on elapsed time alone.
2. Verify the migration records and actual schema. Review partial non-atomic changes before retrying. Repair forward with a reviewed descendant. If schema changes landed, retain the migrated commit as the ancestry floor even when the serving revision is older. Never automatically undo or fake migrations.
3. If traffic needs to return to a compatible revision, use the traffic command below. Confirm 100% allocation and check a public list, task delivery and 503s. If a failed preflight tag remains, remove it with `gcloud run services update-traffic gyrinx --region=europe-west2 --remove-tags=preflight`. If the latest ready revision differs from the serving one after rollback, inspect the revision template. After reviewing its configuration, set `reviewed_template` to that exact latest ready revision in the recovery record. Keep `revision` set to the serving revision. The next successful promotion clears the exception. Repair failed tag publication using the verified digest.
4. Reconcile the record with the actual serving revision, verified ancestry floor and correct mode. Write idle state only after review, using the generation precondition above. Preserve build and execution evidence. Rerun the current main build.

## Environment Configuration

### Production Settings

- **Database**: Cloud SQL PostgreSQL
- **Static Files**: Served by WhiteNoise
- **Security**: HTTPS enforced, secure headers
- **Scaling**: Automatic based on traffic

### Environment Variables

```bash
# Database configuration
DB_CONFIG='{"user": "username", "password": "password"}'
DB_NAME=gyrinx
DB_HOST=cloud_sql_proxy_ip
DB_PORT=5432

# Django settings
SECRET_KEY=production_secret_key
ALLOWED_HOSTS='["gyrinx.app", "www.gyrinx.app"]'
CSRF_TRUSTED_ORIGINS='["https://gyrinx.app"]'

# External services
GOOGLE_ANALYTICS_ID=GA_tracking_id
PATREON_HOOK_SECRET=patreon_webhook_secret
```

## Database Management

### Migrations

In apply mode the release job takes an exclusive PostgreSQL advisory lock, runs all forward migrations, checks for outstanding leaves and ensures the administrator exists. Keep all changes compatible with the serving revision and its rollback target. Pre-commit and CI Checks run `check_migration_safety` on new migrations, and Migration Watch runs main's application code against the upgraded database. See [Rolling deployment safety](developing-gyrinx/models-and-database.md#rolling-deployment-safety).

### Database Backups

- **Automatic Backups**: Cloud SQL provides automatic daily backups
- **Point-in-time Recovery**: Available for disaster recovery
- **Manual Backups**: Can be triggered before major deployments

### Database Access

```bash
# Connect to production database (requires Cloud SQL Proxy)
gcloud sql connect gyrinx-app-bootstrap-db --user=postgres

# Inspect deployment executions
gcloud run jobs executions list --job=gyrinx-release --region=europe-west2
```

## Monitoring and Observability

### Cloud Run Monitoring

- **Metrics**: Request count, latency, memory usage
- **Logs**: Application logs and access logs
- **Alerts**: Configured for high error rates and latency

### Health Checks

```python
# In Django urls.py
urlpatterns = [
    path('health/', health_check_view, name='health'),
]

def health_check_view(request):
    # Basic health check
    return JsonResponse({'status': 'healthy'})
```

### Alerting

- **Discord Integration**: Alerts sent to `#ops` channel
- **Error Tracking**: 500 errors and exceptions
- **Performance Monitoring**: Slow requests and high memory usage

## Security

### HTTPS and SSL

- **Automatic SSL**: Cloud Run provides automatic SSL certificates
- **Security Headers**: Configured in Django settings
- **CSRF Protection**: Enforced for all POST requests

### Access Control

- **IAM Roles**: Principle of least privilege
- **Service Accounts**: Separate accounts for different services
- **Secret Management**: Environment variables for sensitive data

### Security Scanning

- **Container Scanning**: Automatic vulnerability scanning
- **Dependency Updates**: Regular security updates
- **Code Analysis**: GitHub Security Advisories

## Performance Optimization

### Cloud Run Configuration

```yaml
# service.yaml
spec:
  template:
    metadata:
      annotations:
        autoscaling.knative.dev/maxScale: "10"
        autoscaling.knative.dev/minScale: "0"
        run.googleapis.com/cpu-throttling: "false"
    spec:
      containerConcurrency: 80
      timeoutSeconds: 900
      containers:
      - resources:
          limits:
            cpu: "2"
            memory: "2Gi"
```

### Database Performance

- **Connection Pooling**: Configured in Django settings
- **Read Replicas**: Available for read-heavy workloads
- **Query Optimization**: Regular performance monitoring

## Disaster Recovery

### Backup Strategy

1. **Database Backups**: Daily automatic backups with 7-day retention
2. **Point-in-time Recovery**: Up to 7 days
3. **Code Repository**: Git provides complete history
4. **Container Images**: Stored in Artifact Registry

### Recovery Procedures

```bash
# Restore from backup (example)
gcloud sql backups restore BACKUP_ID --restore-instance=gyrinx-restored

# Rollback deployment
gcloud run services update-traffic gyrinx --region=europe-west2 --to-revisions="$PREVIOUS_REVISION=100"
```

## Deployment Checklist

### Pre-deployment

- [ ] Tests pass in CI/CD
- [ ] Database migrations tested locally
- [ ] Feature flags configured (if applicable)
- [ ] Monitoring alerts updated

### Post-deployment

- [ ] Health check passes
- [ ] Key user flows tested
- [ ] Error rates monitored
- [ ] Performance metrics checked

## Troubleshooting

### Common Issues

**Migration Failures**

Follow the blocked release procedure above.

**Container Start Failures**

```bash
# Check Cloud Run logs
gcloud logging read "resource.type=cloud_run_revision" --limit=50

# Debug locally
docker run -it --rm gyrinx:latest /bin/bash
```

**Database Connection Issues**

```bash
# Test database connection
python manage.py dbshell

# Check Cloud SQL status
gcloud sql instances describe gyrinx-app-bootstrap-db
```

### Performance Issues

- Monitor Cloud Run metrics for CPU/memory usage
- Check database query performance
- Review Django debug toolbar output locally

## Cost Optimization

### Resource Management

- **Auto-scaling**: Scales to zero when not in use
- **Right-sizing**: Monitor resource usage and adjust limits
- **Database Sizing**: Regular review of database performance tiers

### Monitoring Costs

- **Budget Alerts**: Set up billing alerts
- **Resource Usage**: Regular review of Cloud Console metrics
- **Optimization Opportunities**: Identify unused resources

## Future Improvements

### Staging Environment

- Consider adding a staging environment for testing
- Could use Cloud Run with separate database
- Automated testing on staging before production

### Advanced Monitoring

- Application Performance Monitoring (APM)
- Real User Monitoring (RUM)
- Error tracking with detailed stack traces

### CI/CD Enhancements

- Canary deployments
- Blue-green deployments
- Automated rollback on failures

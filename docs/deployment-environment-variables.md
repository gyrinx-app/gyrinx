# Deployment Environment Variables

## Required Environment Variables for File Uploads

When deploying to production, set these environment variables in your Cloud Run service:

### Google Cloud Storage Configuration

```bash
# Required: Your GCS bucket name for uploaded files
GS_BUCKET_NAME=your-bucket-name

# Optional: Set if using a CDN domain instead of direct GCS
CDN_DOMAIN=cdn.gyrinx.app  # Only if using settings_prod_cdn.py

# Automatically set by Cloud Run, but can be overridden
GOOGLE_CLOUD_PROJECT=your-project-id
```

### Release configuration

Use the [release pipeline](deployment.md) for deployment. The job uses `gyrinx.settings_release` with an unpooled database session. The provisioning script copies the database socket and name, administrator username and email, and only the three required secret references. Reconcile both templates when rotating references. The service uses `GYRINX_VERIFY_DATABASE=1` for a startup query. Reserve `GYRINX_SKIP_TASK_PROVISIONING=1` for isolated rehearsals.

The production `gyrinx` service handles web requests and Pub/Sub tasks. Apply-mode releases set `AUDIENCE_WRITES_ENABLED=true` on that service. Before the first such deployment, verify that both the serving and previous revisions include `accounts.0006_reusable_audiences` and older workers have drained. Once writes start, roll back only to compatible revisions. Check the first hourly refresh at minute 17 UTC for imported creation facts, statistics and the `AudienceRefresh.refreshed_at` checkpoint.

### Pages editor

Apply-mode releases of the production `gyrinx` service set `CHANGELOG_EDITOR_ENABLED=true`. Set it to false in the release configuration to disable the staff changelog editor and its write endpoints. The public changelog keeps reading published entries. Drafts and history remain stored. See [changelog permissions](how-to-guides/changelog.md#give-staff-access).

Apply-mode releases of the production `gyrinx` service set `FLATPAGE_EDITOR_ENABLED=true`. The editor uses the existing staff login, second factor and flat page permissions. Page creation and selecting groups require the corresponding add permissions. Files linked from restricted pages still use public media storage.

Before enabling the editor, confirm both the serving and previous revisions include `pages.0012_flatpage_documents` and the Django admin guard. Verify the serving revision includes the [Pages audience checks](https://github.com/gyrinx-app/gyrinx/pull/4070). Wait for older workers to drain. Run `manage audit_flatpages` against a current copy and review legacy and protected sections. Opening a page does not convert it. The first edit stores the original HTML as revision 1.

For an incorrect edit, use **Version history** to preview and restore the last good version. Check the path, sites and audience separately in Django admin. Restoring a version changes the title and body only. For a newly created page, use the admin visibility controls to restrict access if needed.

For a service incident, follow the [release rollback procedure](deployment.md) and keep the schema intact. Roll back only to a compatible revision. If promotion failed, check for an enabled preflight tag and remove it during [release recovery](deployment.md#recover-a-blocked-release). With the flag off, published HTML continues to serve and converted pages remain locked in TinyMCE. Restore editing with a compatible release. To keep the editor disabled across releases, set the release script's service flag explicitly to false before deploying again.

### Bucket Setup Checklist

1. Create bucket in europe-west2 with uniform access:

   ```bash
   gsutil mb -l europe-west2 -b on gs://your-uploads-bucket
   ```

2. Grant public read access:

   ```bash
   gsutil iam ch allUsers:objectViewer gs://your-uploads-bucket
   ```

3. Grant service account write access:

   ```bash
   gsutil iam ch serviceAccount:YOUR_SA@PROJECT.iam.gserviceaccount.com:objectAdmin gs://your-uploads-bucket
   ```

## Optional Slack webhook for footer feedback

Signed-in footer feedback can notify Slack. Leave the variable unset to skip notifications.

```bash
# Optional: Slack incoming webhook URL for signed-in footer feedback
FEEDBACK_SLACK_WEBHOOK_URL=https://hooks.slack.com/services/example
```

Production binds this from Secret Manager secret `gyrinx-feedback-slack-webhook-url` on the `gyrinx` Cloud Run service (`cloudbuild.yaml`). `gyrinx/settings.py` reads `FEEDBACK_SLACK_WEBHOOK_URL`, defaulting to empty.

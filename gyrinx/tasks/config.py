import os

from django.conf import settings


def expected_push_service_account() -> str | None:
    configured = os.getenv("TASKS_SERVICE_ACCOUNT", "").strip()
    if configured:
        return configured

    project_id = getattr(settings, "GCP_PROJECT_ID", None)
    if not project_id:
        return None
    return f"pubsub-invoker@{project_id}.iam.gserviceaccount.com"

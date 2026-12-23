"""Deliver feedback to the channel configured by the incoming webhook."""

from urllib.parse import quote, urljoin

import requests
from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.tasks import task
from django.urls import reverse
from django.utils import timezone

from gyrinx.site.models import Feedback
from gyrinx.tasks import TaskRoute


def _message(feedback: Feedback):
    base = getattr(settings, "BASE_URL", "https://gyrinx.app").rstrip("/")
    admin_path = reverse("admin:gyrinxsite_feedback_change", args=[feedback.pk])
    # Slack expects an interactivity callback even for buttons that only open URLs.
    links = f"<{base}{admin_path}|View feedback>"
    if feedback.page.startswith("/") and not feedback.page.startswith("//"):
        page = quote(feedback.page, safe="/!")
        with_page = f"{links} · <{base}{page}|Open original page>"
        if len(with_page) <= 3000:
            links = with_page
    images = [
        {
            "type": "image",
            "image_url": urljoin(base, default_storage.url(key)),
            "alt_text": f"Screenshot {number}",
        }
        for number, key in enumerate(feedback.screenshots, 1)
    ]
    count = len(feedback.screenshots)
    attachments = f"{count} screenshot" if count == 1 else f"{count} screenshots"
    category = Feedback.Category(feedback.category).label
    title = f"{category} · {feedback.edition.upper()} · Feedback #{feedback.pk}"
    body = f"{feedback.username} · {attachments}\n\n{feedback.description}"
    if len(body) > 3000:
        body = body[:2999] + "…"
    return {
        "text": title,
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": title}},
            {"type": "section", "text": {"type": "plain_text", "text": body}},
            *images,
            {"type": "section", "text": {"type": "mrkdwn", "text": links}},
        ],
        "unfurl_links": False,
        "unfurl_media": False,
    }


@task
@transaction.atomic
def notify_feedback(feedback_id: int):
    if not settings.FEEDBACK_SLACK_WEBHOOK_URL:
        return
    feedback = Feedback.objects.select_for_update().filter(pk=feedback_id).first()
    if feedback is None or feedback.delivered_at is not None:
        return
    try:
        response = requests.post(
            settings.FEEDBACK_SLACK_WEBHOOK_URL,
            json=_message(feedback),
            timeout=10,
            allow_redirects=False,
        )
    except requests.exceptions.RequestException:
        # Transport errors can contain the secret webhook URL.
        raise RuntimeError("Could not reach the feedback webhook.") from None
    if response.status_code != 200 or response.text.strip() != "ok":
        raise RuntimeError(f"Feedback webhook failed (HTTP {response.status_code}).")
    feedback.delivered_at = timezone.now()
    feedback.save(update_fields=["delivered_at"])


task_routes = [TaskRoute(notify_feedback)]

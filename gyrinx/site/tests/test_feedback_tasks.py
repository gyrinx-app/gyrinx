from unittest.mock import Mock, patch

import pytest
import requests
from django.urls import reverse

from gyrinx.site.models import Feedback
from gyrinx.site.tasks import _message, notify_feedback

pytestmark = pytest.mark.django_db


@pytest.fixture
def feedback(settings):
    settings.FEEDBACK_SLACK_WEBHOOK_URL = "https://example.invalid/secret"
    settings.BASE_URL = "https://example.org"
    return Feedback.objects.create(
        user_id=1,
        username="Tester",
        category=Feedback.Category.BUG,
        description="<!channel> " + "x" * 4000,
        edition="n26",
        page="/n26/",
        screenshots=["a.jpg", "b.jpg"],
    )


def test_feedback_delivery_on_retry_and_redelivery(feedback, task_queue, settings):
    settings.MEDIA_URL = "https://cdn.example.org/"
    with patch("gyrinx.site.tasks.requests.post") as post:
        post.side_effect = [
            Mock(status_code=503, text="unavailable"),
            Mock(status_code=200, text="ok"),
        ]
        notify_feedback.enqueue(feedback.pk)
        task_queue.deliver_next()
        feedback.refresh_from_db()
        assert feedback.delivered_at is None
        task_queue.deliver_all()
        task_queue.redeliver_last()
        feedback.refresh_from_db()
        assert feedback.delivered_at is not None
        assert post.call_count == 2
        assert post.call_args.args == (settings.FEEDBACK_SLACK_WEBHOOK_URL,)
        payload = post.call_args.kwargs["json"]
        assert "Bug" in payload["text"] and "N26" in payload["text"]
        assert "<!channel>" not in payload["text"]
        body = payload["blocks"][1]["text"]
        assert body["type"] == "plain_text"
        assert "Tester · 2 screenshots" in body["text"]
        assert len(body["text"]) == 3000
        assert payload["blocks"][2:-1] == [
            {
                "type": "image",
                "image_url": f"https://cdn.example.org/{name}",
                "alt_text": f"Screenshot {number}",
            }
            for number, name in enumerate(feedback.screenshots, 1)
        ]
        admin_url = settings.BASE_URL + reverse(
            "admin:gyrinxsite_feedback_change", args=[feedback.pk]
        )
        assert payload["blocks"][-1]["text"] == {
            "type": "mrkdwn",
            "text": f"<{admin_url}|View feedback> · <https://example.org/n26/|Open original page>",
        }


def test_relative_screenshot_and_special_characters_in_page(feedback, settings):
    settings.MEDIA_URL = "/media/"
    feedback.screenshots = ["feedback/a.jpg"]
    feedback.page = "/n26/a|b><!channel>/"
    blocks = _message(feedback)["blocks"]
    assert blocks[2]["image_url"] == "https://example.org/media/feedback/a.jpg"
    assert (
        "/n26/a%7Cb%3E%3C!channel%3E/|Open original page>" in blocks[-1]["text"]["text"]
    )


def test_feedback_without_screenshots_or_page(feedback):
    feedback.screenshots = []
    feedback.page = ""
    blocks = _message(feedback)["blocks"]
    assert [block["type"] for block in blocks] == ["header", "section", "section"]
    assert "View feedback" in blocks[-1]["text"]["text"]
    assert "Open original page" not in blocks[-1]["text"]["text"]


def test_transport_errors_hide_webhook(feedback, settings):
    with (
        patch(
            "gyrinx.site.tasks.requests.post",
            side_effect=requests.exceptions.Timeout(
                settings.FEEDBACK_SLACK_WEBHOOK_URL
            ),
        ),
        pytest.raises(RuntimeError) as error,
    ):
        notify_feedback.func(feedback.pk)
    assert "secret" not in str(error.value)
    assert error.value.__suppress_context__
    feedback.refresh_from_db()
    assert feedback.delivered_at is None


def test_no_post_for_missing_webhook_or_deleted_feedback(feedback, settings):
    with patch("gyrinx.site.tasks.requests.post") as post:
        notify_feedback.func(feedback.pk + 1)
        settings.FEEDBACK_SLACK_WEBHOOK_URL = ""
        notify_feedback.func(feedback.pk)
        post.assert_not_called()
    feedback.refresh_from_db()
    assert feedback.delivered_at is None

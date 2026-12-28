from io import BytesIO
from unittest.mock import patch

import pytest
from bs4 import BeautifulSoup
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from gyrinx.site.models import Feedback

pytestmark = pytest.mark.django_db
URL = "/feedback/?page=%2Fn26%2F"
DATA = {"category": "bug", "description": "Something went wrong"}


@pytest.fixture(autouse=True)
def storage(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.FEEDBACK_SLACK_WEBHOOK_URL = ""


def screenshot():
    buffer = BytesIO()
    Image.new("RGB", (250, 80)).save(buffer, "PNG")
    return SimpleUploadedFile(
        "secret-name.png", buffer.getvalue(), content_type="image/png"
    )


def test_login_required(client):
    for response in (client.get(URL), client.post(URL, DATA)):
        assert response.status_code == 302
        assert "/accounts/login/" in response.url
        assert "next=/feedback/" in response.url
    assert not Feedback.objects.exists()


def test_footer_excludes_query_string(client, user):
    client.force_login(user)
    client.cookies["edition"] = "n23"
    for path in ("/", "/n26/"):
        response = client.get(path + "?private=secret")
        assert response.status_code == 200
        link = BeautifulSoup(response.content, "html.parser").select_one(
            'footer a[href^="/feedback/"]'
        )
        assert link["href"] == reverse("feedback", query={"page": path})
        assert link["target"] == "_blank"
        assert "noopener" in link["rel"]
        assert link.get_text(" ", strip=True) == "Give feedback or report a bug"
        assert link.select_one("i.bi-box-arrow-up-right, svg") is not None
        assert "Opens in a new tab" in link["aria-label"]


def test_feedback_and_multiple_screenshots(
    client, user, settings, task_queue, admin_client
):
    client.force_login(user)
    settings.FEEDBACK_SLACK_WEBHOOK_URL = "https://example.invalid/webhook"
    with task_queue.capture():
        response = client.post(
            URL, {**DATA, "screenshots": [screenshot(), screenshot()]}
        )
    assert response.url == reverse("feedback-thanks")
    assert client.get(response.url).status_code == 200
    report = Feedback.objects.get()
    assert report.user_id == user.pk and report.username == user.username
    assert report.edition == "n26" and report.page == "/n26/"
    assert len(set(report.screenshots)) == 2
    for key in report.screenshots:
        assert "secret-name" not in key
        with default_storage.open(key) as file, Image.open(file) as img:
            assert img.size == (250, 80) and img.format == "JPEG"
    assert task_queue.pending() == 1
    path = reverse("admin:gyrinxsite_feedback_change", args=[report.pk])
    assert client.get(path).status_code in (302, 403)
    response = admin_client.get(path)
    assert b"Screenshot 2" in response.content
    assert report.description.encode() in response.content


@pytest.mark.parametrize(
    "page",
    [
        "//elsewhere.com",
        "/accounts/password/reset/key/abc/",
        "/x?private=secret",
        "https://elsewhere.com",
        "/\\example.com",
    ],
)
def test_ignore_unsafe_context(client, user, page, task_queue):
    client.force_login(user)
    with task_queue.capture():
        response = client.post(reverse("feedback", query={"page": page}), DATA)
    assert response.status_code == 302
    assert Feedback.objects.get().page == ""
    assert task_queue.pending() == 0


@pytest.mark.parametrize("case", ["category", "blank", "invalid", "large", "many"])
def test_invalid_feedback_preserves_form(client, user, case):
    client.force_login(user)
    data = dict(DATA)
    if case == "category":
        data["category"] = "invalid"
    elif case == "blank":
        data["description"] = "  "
    elif case == "invalid":
        data["screenshots"] = [
            screenshot(),
            SimpleUploadedFile("bad.png", b"not an image"),
        ]
    elif case == "large":
        data["screenshots"] = SimpleUploadedFile(
            "big.png", b"x" * (5 * 1024 * 1024 + 1)
        )
    else:
        data["screenshots"] = [screenshot() for _ in range(6)]
    response = client.post(URL, data)
    assert response.status_code == 200
    props = response.context["feedback"]
    assert props["errors"] and props["description"] == data["description"]
    assert not Feedback.objects.exists()


def test_cleanup_on_storage_failure(client, user):
    client.force_login(user)
    with patch("gyrinx.site.feedback.default_storage") as storage:
        storage.save.side_effect = ["first.jpg", OSError("storage unavailable")]
        response = client.post(
            URL, {**DATA, "screenshots": [screenshot(), screenshot()]}
        )
        storage.delete.assert_called_once_with("first.jpg")
    assert response.context["feedback"]["errors"]["__all__"]
    assert not Feedback.objects.exists()


def test_enqueue_failure_keeps_feedback(
    settings, client, user, django_capture_on_commit_callbacks
):
    settings.FEEDBACK_SLACK_WEBHOOK_URL = "https://example.invalid/webhook"
    client.force_login(user)
    with (
        patch("gyrinx.site.feedback.notify_feedback") as task,
        django_capture_on_commit_callbacks(execute=True),
    ):
        task.enqueue.side_effect = RuntimeError("queue unavailable")
        response = client.post(URL, DATA)
    assert response.status_code == 302
    task.enqueue.assert_called_once_with(Feedback.objects.get().pk)


def test_transparent_screenshot_hides_underlying_colours(client, user):
    client.force_login(user)
    buffer = BytesIO()
    Image.new("RGBA", (80, 80), (0, 0, 0, 0)).save(buffer, "PNG")
    shot = SimpleUploadedFile(
        "transparent.png", buffer.getvalue(), content_type="image/png"
    )
    client.post(URL, {**DATA, "screenshots": [shot]})
    with (
        default_storage.open(Feedback.objects.get().screenshots[0]) as file,
        Image.open(file) as img,
    ):
        assert img.getpixel((40, 40)) == (255, 255, 255)


def test_feedback_deletion_removes_files_only_after_commit(
    client, user, django_capture_on_commit_callbacks
):
    client.force_login(user)
    client.post(URL, {**DATA, "screenshots": [screenshot(), screenshot()]})
    files = Feedback.objects.get().screenshots
    with django_capture_on_commit_callbacks(execute=True):
        Feedback.objects.all().delete()
        assert all(default_storage.exists(key) for key in files)
    assert not any(default_storage.exists(key) for key in files)

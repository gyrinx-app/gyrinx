from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission
from django.contrib.flatpages.models import FlatPage
from django.test import Client
from django.urls import reverse

from gyrinx.pages.drafts import api
from gyrinx.pages.drafts.models import FlatPageDraft
from gyrinx.pages.models import FlatPageRevision, FlatPageVisibility
from gyrinx.pages.revisions import page_version

pytestmark = pytest.mark.django_db

BODY = {
    "title": "Draft guide",
    "blocks": [{"id": "opening", "type": "p", "children": [{"text": "New copy"}]}],
}


@pytest.fixture(autouse=True)
def enabled(settings, site):
    settings.FLATPAGE_EDITOR_ENABLED = True
    settings.ADMIN_REQUIRE_MFA = False


@pytest.fixture
def page(site):
    page = FlatPage.objects.create(
        url="/outpost/", title="Outpost", content="<p>Live copy</p>"
    )
    page.sites.add(site)
    return page


@pytest.fixture
def writer(user, client):
    user.is_staff = True
    user.save()
    user.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="page_drafts",
            codename__in=["add_flatpagedraft", "change_flatpagedraft"],
        )
    )
    client.force_login(user)
    return client


def url(target, action):
    ids = (
        {"page_id": target.pk} if isinstance(target, FlatPage) else {"draft_id": target}
    )
    return reverse(f"flatpage-draft-{action}", kwargs=ids)


def seen(target, version):
    page = (
        target
        if isinstance(target, FlatPage)
        else FlatPage(url="/", title="", content="")
    )
    return {"version": page_version(page), "draftVersion": version}


def post(client, target, action, payload):
    return client.post(url(target, action), payload, content_type="application/json")


def test_draft_and_restore_routes_cannot_publish_on_older_workers(page):
    base = reverse("flatpage-list")
    for action in api.actions:
        assert url(page, action) == f"{base}{page.pk}/draft/{action}/"
        draft_id = uuid4()
        assert url(draft_id, action) == f"{base}drafts/{draft_id}/{action}/"


def test_stale_body_only_save_cannot_publish_another_tabs_settings(admin_client):
    draft_id = uuid4()
    group = Group.objects.create(name="Readers")
    private = {"path": "/guide/", "audience": "groups", "groups": [group.pk]}
    public = {"path": "/guide/", "audience": "public", "groups": []}
    start = seen(draft_id, 0) | BODY | {"proposal": private}
    assert post(admin_client, draft_id, "save", start).status_code == 200

    same_text = seen(draft_id, 1) | BODY | {"title": "Revised"}
    edited = same_text | {"proposal": public}
    saved = post(admin_client, draft_id, "save", edited)
    assert saved.json()["draftVersion"] == 2
    assert post(admin_client, draft_id, "save", same_text).status_code == 409
    assert post(admin_client, draft_id, "publish", seen(draft_id, 1)).status_code == 409
    assert post(admin_client, draft_id, "save", edited).json() == saved.json()
    assert not FlatPage.objects.exists()


def test_publish_requires_the_exact_saved_version_and_permission(
    page, writer, admin_client
):
    before = seen(page, 0)
    saved = post(writer, page, "save", before | BODY)
    assert "no-store" in saved["Cache-Control"]
    assert set(saved.json()) == {"draftVersion", "savedAt", "savedBy"}
    assert saved.json()["draftVersion"] == 1
    assert not FlatPageRevision.objects.exists()
    assert b"Live copy" in writer.get(page.url).content
    current = seen(page, 1)
    assert post(writer, page, "publish", current).status_code == 403
    assert post(admin_client, page, "publish", before).status_code == 409
    assert (
        post(admin_client, page, "publish", current | {"title": "Unsaved"}).status_code
        == 400
    )
    assert not FlatPageRevision.objects.exists()
    success = post(admin_client, page, "publish", current)
    assert success.json() == {"edit": reverse("flatpage-edit", args=[page.pk])}
    assert post(admin_client, page, "publish", current).json() == success.json()
    page.refresh_from_db()
    assert page.title == BODY["title"] and page.content == "<p>New copy</p>"
    assert FlatPageRevision.objects.count() == 2


def test_draft_preview_and_history_restore_are_private(page, writer, admin_client):
    before = seen(page, 0)
    payload = before | BODY | {"title": ""}
    preview = post(writer, page, "preview", payload)
    assert preview.json()["body"] == "<p>New copy</p>"
    assert not FlatPageDraft.objects.exists()
    post(writer, page, "save", payload)
    post(admin_client, page, "save", seen(page, 1) | BODY)
    post(admin_client, page, "publish", seen(page, 2))
    page.refresh_from_db()
    history = writer.get(url(page, "history"))
    assert "no-store" in history["Cache-Control"]
    published = history.json()["published"]
    assert [item["number"] for item in published] == [2, 1]
    assert history.json()["checkpoints"][0]["title"] == ""
    assert "blocks" not in history.content.decode()
    for version, (key, content) in enumerate(
        [("snapshot", "New copy"), ("revision", "Live copy")], start=3
    ):
        request = seen(page, version) | {key: 1}
        assert (
            post(writer, page, "preview", request).json()["body"] == f"<p>{content}</p>"
        )
        assert (
            post(writer, page, "restore", request).json()["draftVersion"] == version + 1
        )
        assert FlatPageDraft.objects.get().content == f"<p>{content}</p>"
        page.refresh_from_db()
        assert page.content == "<p>New copy</p>"
        assert FlatPageRevision.objects.count() == 2
    assert post(writer, page, "discard", seen(page, 5)).json()["edit"] == reverse(
        "flatpage-edit", args=[page.pk]
    )
    assert not FlatPageDraft.objects.get().active
    assert (
        post(writer, page, "restore", seen(page, 5) | {"revision": 1}).status_code
        == 409
    )


def test_unpublished_draft_has_no_public_path_until_publisher_confirms(
    writer, admin_client, client
):
    target = uuid4()
    pending = seen(target, 0) | BODY | {"proposal": {"path": "/plans/"}}
    assert post(writer, target, "save", pending).json()["draftVersion"] == 1
    assert post(admin_client, target, "publish", seen(target, 1)).status_code == 400
    assert client.get("/plans/").status_code == 404
    assert not FlatPage.objects.exists()
    group = Group.objects.create(name="Playtesters")
    proposal = {"path": "/plans/", "audience": "groups", "groups": [group.pk]}
    assert (
        post(
            writer, target, "save", seen(target, 1) | BODY | {"proposal": proposal}
        ).status_code
        == 403
    )
    assert (
        post(
            admin_client,
            target,
            "save",
            seen(target, 1) | BODY | {"proposal": proposal},
        ).status_code
        == 200
    )
    result = post(admin_client, target, "publish", seen(target, 2))
    assert result.json() == {"edit": reverse("flatpage-list")}
    assert admin_client.get(url(target, "history")).status_code == 404
    assert writer.get(url(FlatPage.objects.get(), "history")).status_code == 404
    assert FlatPageVisibility.objects.get().groups.get() == group


def test_review_only_after_a_real_live_change(page, writer, admin_client):
    post(writer, page, "save", seen(page, 0) | BODY)
    old = seen(page, 1)
    assert post(admin_client, page, "review", old).status_code == 409
    page.url = "/new-outpost/"
    page.save()
    current = seen(page, 1)
    assert post(admin_client, page, "review", old).status_code == 409
    assert post(writer, page, "review", current).status_code == 403
    assert post(writer, page, "preview", current | BODY).status_code == 200
    assert post(writer, page, "save", current | BODY).status_code == 409
    assert post(admin_client, page, "review", current).status_code == 200
    assert not FlatPageRevision.objects.exists()
    assert post(admin_client, page, "publish", current).status_code == 409
    assert post(admin_client, page, "publish", seen(page, 2)).status_code == 200
    page.refresh_from_db()
    assert page.url == "/new-outpost/"


def test_all_commands_require_staff_mfa_csrf_and_feature_flag(
    page, admin_user, admin_client, client, settings
):
    protected = Client(enforce_csrf_checks=True)
    protected.force_login(admin_user)
    for action in (
        "save",
        "publish",
        "restore",
        "preview",
        "discard",
        "review",
        "upload",
    ):
        path = url(page, action)
        assert protected.post(path, HTTP_ACCEPT="application/json").status_code == 403
        assert admin_client.get(path).status_code == 405
        assert client.post(path).status_code == 302
        settings.ADMIN_REQUIRE_MFA = True
        assert admin_client.post(path).status_code == 302
        settings.ADMIN_REQUIRE_MFA = False
        settings.FLATPAGE_EDITOR_ENABLED = False
        assert admin_client.post(path).status_code == 404
        settings.FLATPAGE_EDITOR_ENABLED = True
    settings.ADMIN_REQUIRE_MFA = True
    assert admin_client.get(url(page, "history")).status_code == 302
    assert not FlatPageDraft.objects.exists()


def test_invalid_input_does_not_create_a_draft(admin_client):
    target = uuid4()
    payload = seen(target, 0) | BODY
    for extra in (
        {"draftVersion": None},
        {"draftVersion": True},
        {"draftVersion": -1},
        {"draftVersion": 2**64},
        {"proposal": []},
        {"proposal": {"unknown": True}},
        {"proposal": {"groups": [-2]}},
        {"blocks": []},
        {"version": False},
    ):
        assert post(admin_client, target, "save", payload | extra).status_code == 400
    for data in ("[]", "{", "null"):
        assert post(admin_client, target, "save", data).status_code == 400
    assert admin_client.post(url(target, "save"), payload).status_code == 400
    assert not FlatPageDraft.objects.exists()


def test_unchanged_draft_can_be_saved_after_its_last_writer_left(
    page, writer, user, admin_client
):
    post(writer, page, "save", seen(page, 0) | BODY)
    user.delete()
    result = post(admin_client, page, "save", seen(page, 1) | BODY)
    assert result.json()["savedBy"] == "Deleted user"
    assert result.json()["draftVersion"] == 1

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


def test_cover_edits_are_versioned_independently_of_the_body(
    page, writer, admin_client, settings
):
    settings.MEDIA_URL = "https://cdn.example.org/"
    cover = {"src": f"{settings.MEDIA_URL}{uuid4()}.jpg", "alt": "The outpost"}
    original = {
        "title": page.title,
        "blocks": [{"id": "block-1", "type": "p", "children": [{"text": "Live copy"}]}],
    }
    first = seen(page, 0) | original | {"cover": cover}
    assert post(writer, page, "save", first).json()["draftVersion"] == 1
    assert post(writer, page, "save", first).json()["draftVersion"] == 1
    assert post(writer, page, "save", first | {"cover": None}).status_code == 409
    assert post(writer, page, "save", seen(page, 0) | original).status_code == 409
    assert not FlatPageRevision.objects.exists()
    assert FlatPageDraft.objects.get().cover == cover

    preview = post(
        writer, page, "preview", seen(page, 1) | original | {"cover": cover}
    ).json()
    assert preview["cover"] == cover
    assert cover["src"] not in preview["html"]
    assert (
        post(admin_client, page, "publish", seen(page, 1) | {"cover": None}).status_code
        == 400
    )
    assert post(admin_client, page, "publish", seen(page, 1)).status_code == 200
    page.refresh_from_db()
    assert page.content == "<p>Live copy</p>"
    assert FlatPageDraft.objects.get().cover is None
    assert FlatPageRevision.objects.get(number=2).cover == cover

    # A still-open editor from before cover support sends no cover key.
    assert post(writer, page, "save", seen(page, 2) | BODY).status_code == 200
    assert FlatPageDraft.objects.get().cover == cover
    assert (
        post(admin_client, page, "save", seen(page, 3) | BODY | {"cover": None}).json()[
            "draftVersion"
        ]
        == 4
    )
    assert FlatPageDraft.objects.get().cover is None
    assert (
        post(writer, page, "preview", seen(page, 4) | {"snapshot": 3}).json()["cover"]
        == cover
    )
    assert (
        post(writer, page, "restore", seen(page, 4) | {"snapshot": 3}).status_code
        == 200
    )
    assert FlatPageDraft.objects.get().cover == cover
    assert (
        post(writer, page, "restore", seen(page, 5) | {"revision": 1}).status_code
        == 200
    )
    assert FlatPageDraft.objects.get().cover is None
    assert post(admin_client, page, "publish", seen(page, 6)).status_code == 200
    assert FlatPageRevision.objects.get(number=3).cover is None
    assert (
        post(writer, page, "preview", seen(page, 7) | {"revision": 2}).json()["cover"]
        == cover
    )
    assert (
        post(writer, page, "restore", seen(page, 7) | {"revision": 2}).status_code
        == 200
    )
    assert FlatPageDraft.objects.get().cover == cover


def test_a_new_page_can_publish_a_cover_without_inserting_an_image(
    writer, admin_client, settings
):
    settings.MEDIA_URL = "/media/"
    target = uuid4()
    cover = {"src": f"/media/{uuid4()}.webp", "alt": "Trading post"}
    new = (
        seen(target, 0)
        | BODY
        | {"cover": cover, "proposal": {"path": "/trade/", "audience": "public"}}
    )
    assert post(writer, target, "save", new).status_code == 200
    assert post(writer, target, "publish", seen(target, 1)).status_code == 403
    assert post(admin_client, target, "publish", seen(target, 1)).status_code == 200
    assert FlatPageRevision.objects.get().cover == cover
    assert FlatPage.objects.get().content == "<p>New copy</p>"


def test_cover_rejects_external_addresses_unknown_fields_and_missing_alt_text(
    writer, page, settings
):
    settings.MEDIA_URL = "/media/"
    src = f"/media/{uuid4()}.jpg"
    for cover in [
        [],
        {},
        "https://external.example/cover.jpg",
        {"src": "https://external.example" + src, "alt": "Map"},
        {"src": src + "?size=1200", "alt": "Map"},
        {"src": "/media/../private.jpg", "alt": "Map"},
        {"src": f"/media/{uuid4()}.pdf", "alt": "Map"},
        {"src": src, "alt": "  "},
        {"src": src, "alt": "Map", "hidden": True},
    ]:
        request = seen(page, 0) | BODY | {"cover": cover}
        for action in ("preview", "save"):
            assert post(writer, page, action, request).status_code == 400
    assert not FlatPageDraft.objects.exists()


def test_cover_upload_checks_preview_dimensions_and_format_before_storing(
    writer, page, settings, tmp_path
):
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    from n23.core.models import UploadedFile

    settings.MEDIA_ROOT = tmp_path
    settings.MEDIA_URL = "/media/"
    settings.CDN_DOMAIN = ""
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    }

    def upload(size, kind="PNG", filename=None, **options):
        data = BytesIO()
        Image.new("RGB", size).save(data, format=kind, **options)
        file = SimpleUploadedFile(
            filename or f"cover.{kind.lower()}",
            data.getvalue(),
            f"image/{kind.lower()}",
        )
        return writer.post(url(page, "upload"), {"kind": "cover", "file": file})

    for size in [(600, 314), (599, 315), (640, 640), (700, 960)]:
        assert upload(size).status_code == 400
    assert upload((640, 420), "GIF").status_code == 400
    assert (
        upload(
            (640, 420),
            "WEBP",
            save_all=True,
            append_images=[Image.new("RGB", (640, 420), "green")],
            duration=200,
        ).status_code
        == 400
    )
    rotated = Image.Exif()
    rotated[274] = 6
    assert upload((640, 420), "JPEG", exif=rotated).status_code == 400
    assert upload((640, 420), filename="picture.gif").status_code == 400
    assert not UploadedFile.objects.exists()
    response = upload((600, 315))
    assert response.status_code == 200
    record = UploadedFile.objects.get()
    assert response.json()["location"] == record.file_url
    assert not FlatPageDraft.objects.exists()
    payload = (
        seen(page, 0)
        | BODY
        | {"cover": {"src": record.file_url, "alt": "Gang deployment"}}
    )
    assert post(writer, page, "save", payload).status_code == 200
    assert FlatPageDraft.objects.get().cover == payload["cover"]


def test_rich_revisions_use_the_new_schema_and_earlier_versions_remain_readable(
    page, writer, admin_client
):
    rich = [
        {
            "id": "faq",
            "type": "carousel",
            "label": "The outpost",
            "items": [
                [
                    "Where?",
                    [{"type": "p", "children": [{"text": "Here", "bold": True}]}],
                ]
            ],
            "children": [{"text": ""}],
        }
    ]
    assert (
        post(writer, page, "save", seen(page, 0) | BODY | {"blocks": rich}).status_code
        == 200
    )
    assert FlatPageDraft.objects.get().schema_version == 2
    assert post(admin_client, page, "publish", seen(page, 1)).status_code == 200
    page.refresh_from_db()
    assert list(
        FlatPageRevision.objects.order_by("number").values_list(
            "schema_version", flat=True
        )
    ) == [1, 2]
    assert (
        post(writer, page, "restore", seen(page, 2) | {"revision": 1}).status_code
        == 200
    )
    assert FlatPageDraft.objects.get().content == "<p>Live copy</p>"
    assert (
        post(writer, page, "restore", seen(page, 3) | {"revision": 2}).status_code
        == 200
    )
    assert FlatPageDraft.objects.get().blocks == rich
    FlatPageDraft.objects.update(schema_version=3)
    assert post(admin_client, page, "publish", seen(page, 4)).status_code == 400

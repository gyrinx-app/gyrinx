import pytest
from django.contrib.auth.models import Group, Permission
from django.contrib.flatpages.models import FlatPage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from gyrinx.pages.models import FlatPageRevision, FlatPageVisibility
from gyrinx.pages.revisions import load

pytestmark = pytest.mark.django_db


@pytest.fixture
def page(site, settings):
    settings.FLATPAGE_EDITOR_ENABLED = True
    settings.ADMIN_REQUIRE_MFA = False
    page = FlatPage.objects.create(
        url="/staff-test/", title="Original", content="<p>Before</p>"
    )
    page.sites.add(site)
    return page


def url(page, action="edit"):
    return reverse(f"flatpage-{action}", args=[page.pk])


def submit(client, page, action, **data):
    return client.post(
        url(page, action),
        data,
        content_type="application/json",
        HTTP_ACCEPT="application/json",
    )


def test_staff_permission_and_second_factor(client, user, page, settings):
    assert client.get(url(page)).status_code == 302
    user.is_staff = True
    user.save()
    client.force_login(user)
    assert client.get(url(page)).status_code == 403
    user.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="flatpages", codename="change_flatpage"
        )
    )
    assert client.get(url(page)).status_code == 200
    settings.ADMIN_REQUIRE_MFA = True
    assert client.get(url(page)).status_code == 302
    assert submit(client, page, "save").status_code == 302


def test_visibility_and_feature_flag(admin_client, page, settings):
    settings.FLATPAGE_EDITOR_ENABLED = False
    assert admin_client.get(url(page)).status_code == 404
    settings.FLATPAGE_EDITOR_ENABLED = True
    rule = FlatPageVisibility.objects.create(page=page)
    for action in ("save", "preview", "restore", "upload"):
        assert submit(admin_client, page, action).status_code == 404
    assert admin_client.get(url(page)).status_code == 404
    assert page.url not in admin_client.get(reverse("flatpage-list")).content.decode()
    rule.delete()
    page.sites.clear()
    assert admin_client.get(url(page)).status_code == 404


def test_open_preview_publish_and_restore(admin_client, page):
    assert page.title in admin_client.get(reverse("flatpage-list")).content.decode()
    response = admin_client.get(url(page))
    assert "no-store" in response["Cache-Control"]
    assert "flatpage-editor" in response.content.decode()
    draft = dict(
        title="My guide",
        version=load(page).version,
        blocks=[
            {"id": "intro", "type": "p", "children": [{"text": "After", "bold": True}]},
            {
                "id": "question",
                "type": "faq",
                "label": "Why?",
                "children": [{"text": "Because."}],
            },
        ],
    )
    preview = submit(admin_client, page, "preview", **draft).json()
    assert "<strong>After</strong>" in preview["body"]
    assert "<summary>Why?</summary>" in preview["html"]
    assert "<nav" not in preview["html"]
    assert "<footer" not in preview["html"]
    assert "flatpage-prose" in preview["html"]
    assert "My guide" in preview["html"]
    page.refresh_from_db()
    assert page.title == "Original"
    assert not FlatPageRevision.objects.exists()
    saved = submit(admin_client, page, "save", **draft).json()
    assert saved["blocks"] == draft["blocks"]
    conflict = submit(admin_client, page, "save", **draft)
    assert conflict.status_code == 409
    assert (
        conflict.json()["error"]
        == "The page or its audience changed. Copy your edits before reloading."
    )
    public = admin_client.get(page.url).content.decode()
    assert "After" in public and "flatpage-editor" not in public
    old = dict(revision=1, version=saved["version"])
    assert (
        submit(admin_client, page, "preview", **old).json()["body"] == "<p>Before</p>"
    )
    restored = submit(admin_client, page, "restore", **old).json()
    assert restored["title"] == "Original"
    assert len(restored["history"]) == 3
    page.refresh_from_db()
    assert page.content == "<p>Before</p>"


def test_legacy_fallback_and_validation(admin_client, page):
    assert admin_client.get(url(page, "save")).status_code == 405
    assert (
        submit(
            admin_client,
            page,
            "save",
            version=load(page).version,
            title="X",
            blocks=[{}],
        ).status_code
        == 400
    )
    assert (
        admin_client.post(
            url(page, "upload"),
            {"file": SimpleUploadedFile("a.jpg", b"bad", "image/jpeg")},
        ).status_code
        == 400
    )
    page.content = "<ul><ul><li>Broken</li></ul></ul>"
    page.save()
    assert "Open in admin" in admin_client.get(url(page)).content.decode()
    page.template_name = "custom.html"
    page.save()
    assert submit(admin_client, page, "preview").status_code == 404
    assert not FlatPageRevision.objects.exists()


def test_requires_csrf(admin_user, page):
    client = Client(enforce_csrf_checks=True)
    client.force_login(admin_user)
    for action in ("preview", "save", "restore", "upload"):
        assert submit(client, page, action).status_code == 403


def test_validated_image_uses_existing_media_storage(
    admin_client, page, settings, tmp_path
):
    from io import BytesIO

    from PIL import Image

    from n23.core.models import UploadedFile

    settings.MEDIA_ROOT = tmp_path
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    }
    pixels = BytesIO()
    Image.new("RGB", (4, 4)).save(pixels, format="PNG")
    response = admin_client.post(
        url(page, "upload"),
        {"file": SimpleUploadedFile("guide.png", pixels.getvalue(), "image/png")},
    )
    assert response.status_code == 200
    assert response.json()["location"] == UploadedFile.objects.get().file_url
    assert not FlatPageRevision.objects.exists()


def test_reader_query_count_is_independent_of_block_count(
    client, page, django_assert_num_queries
):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    client.get(page.url)
    with CaptureQueriesContext(connection) as queries:
        assert client.get(page.url).status_code == 200
    page.content = (
        '<aside class="feature hue-blue"><header><strong>Tip</strong></header><p>Body</p></aside>'
        * 100
    )
    page.save()
    with django_assert_num_queries(len(queries)):
        response = client.get(page.url)
    assert response.content.count(b"feature hue-blue") == 100


def test_directory_read_is_bounded_and_hides_unavailable_pages(
    admin_client, page, site, django_assert_num_queries, admin_user
):
    from django.test import RequestFactory

    from gyrinx.pages.editor import _directory

    request = RequestFactory().get(reverse("flatpage-list"))
    request.user = admin_user
    hidden = FlatPage.objects.create(title="Not shared", url="/not-shared/")
    hidden.sites.add(site)
    FlatPageVisibility.objects.create(page=hidden)
    for i in range(12):
        other = FlatPage.objects.create(
            title=f"Article {i}", url=f"/guide/{i}/", registration_required=True
        )
        other.sites.add(site)
    with django_assert_num_queries(1):
        rows = _directory(request)
    assert len(rows) == 13
    assert {row["access"] for row in rows} == {"Public", "Signed in"}
    assert b"Not shared" not in admin_client.get(url(page)).content
    assert b"Not shared" not in admin_client.get(reverse("flatpage-list")).content


def test_directory_and_editor_use_the_requested_page_id(admin_client, page, site):
    other = FlatPage.objects.create(
        url="/another/", title=page.title, content="<p>Another</p>"
    )
    other.sites.add(site)
    directory = admin_client.get(reverse("flatpage-list"))
    assert f'href="{reverse("flatpage-new")}"' in directory.content.decode()
    links = directory.context["directory"]["pages"]
    for target in (page, other):
        address = f"/n26/authoring/pages/{target.pk}/edit/"
        assert (
            next(row for row in links if row["description"] == target.url)["href"]
            == address
        )
        props = admin_client.get(address).context["editor"]
        assert props["endpoints"]["edit"] == props["pages"][0]["href"] == address
        assert props["endpoints"]["save"] == url(target, "save")
        assert props["url"] == target.url


def test_download_upload_saves_pdf_without_publishing(
    admin_client, page, settings, tmp_path
):
    from io import BytesIO

    from PIL import Image

    from n23.core.models import UploadedFile

    settings.MEDIA_ROOT = tmp_path
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    }
    settings.CDN_DOMAIN = "cdn.example.com"
    pdf = BytesIO()
    Image.new("RGB", (4, 4)).save(pdf, format="PDF")
    data = pdf.getvalue()
    response = admin_client.post(
        url(page, "upload"),
        {
            "kind": "download",
            "file": SimpleUploadedFile("rules.pdf", data, "application/pdf"),
        },
    )
    assert response.status_code == 200
    upload = UploadedFile.objects.get()
    assert upload.file.read() == data
    assert upload.file_size == len(data)
    assert upload.file.name.endswith(".pdf")
    assert response.json()["location"] == f"https://cdn.example.com/{upload.file.name}"
    assert not FlatPageRevision.objects.exists()
    document = load(page)
    download = {
        "id": "guide",
        "type": "download",
        "label": "Rules",
        "action": "Get the PDF",
        "href": upload.file_url,
        "children": [{"text": ""}],
    }
    saved = submit(
        admin_client,
        page,
        "save",
        title=page.title,
        version=document.version,
        blocks=[download],
    )
    assert saved.status_code == 200
    page.refresh_from_db()
    assert f'href="{upload.file_url}"' in page.content
    assert load(page).blocks == [download]


@pytest.mark.parametrize(
    ("filename", "mime", "content"),
    [
        ("rules.pdf", "application/pdf", b"<html>not a document</html>"),
        ("rules.pdf", "application/pdf", b"%PDF-1.4"),
        ("rules.svg", "application/pdf", b"%PDF-1.4\n%%EOF"),
        ("rules.pdf", "text/html", b"%PDF-1.4\n%%EOF"),
        (
            "rules.pdf",
            "application/pdf",
            b"%PDF-1.4" + b"x" * (10 * 1024 * 1024) + b"%%EOF",
        ),
    ],
)
def test_download_rejects_invalid_files(admin_client, page, filename, mime, content):
    from n23.core.models import UploadedFile

    response = admin_client.post(
        url(page, "upload"),
        {"kind": "download", "file": SimpleUploadedFile(filename, content, mime)},
    )
    assert response.status_code == 400
    assert not UploadedFile.objects.exists()


def test_download_uses_upload_quota_and_other_uploads_stay_image_only(
    admin_client, page, monkeypatch
):
    from n23.core.models import UploadedFile

    def pdf():
        return SimpleUploadedFile("guide.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")

    assert admin_client.post(url(page, "upload"), {"file": pdf()}).status_code == 400
    assert (
        admin_client.post(
            reverse("core:tinymce-upload"), {"kind": "download", "file": pdf()}
        ).status_code
        == 400
    )
    monkeypatch.setattr(
        UploadedFile, "get_user_usage_today", lambda user: 100 * 1024 * 1024
    )
    result = admin_client.post(url(page, "upload"), {"kind": "download", "file": pdf()})
    assert result.status_code == 400
    assert "Daily upload limit" in result.json()["error"]
    assert not UploadedFile.objects.exists()


def test_new_page_preview_publish_and_reopen(page, admin_client, site):
    new = reverse("flatpage-new")
    draft = admin_client.get(new).context["editor"]
    data = dict(
        title="First game",
        version=draft["version"],
        blocks=[{"id": "first", "type": "p", "children": [{"text": "Roll dice."}]}],
        path="/guide/first-game/",
        audience="signed-in",
    )

    def post(action):
        return admin_client.post(
            reverse(f"flatpage-new-{action}"), data, content_type="application/json"
        )

    assert "Roll dice." in post("preview").json()["html"]
    assert not FlatPage.objects.filter(url=data["path"]).exists()
    saved = post("save")
    created = FlatPage.objects.get(url=data["path"], sites=site)
    assert saved.json()["edit"] == url(created)
    assert created.registration_required
    assert created.content == "<p>Roll dice.</p>"
    assert load(created).blocks == data["blocks"]
    assert [row["number"] for row in load(created).history] == [1]
    assert post("save").status_code == 400
    assert admin_client.get(url(created)).status_code == 200


@pytest.mark.parametrize(
    "path", ["/admin/", "//bad/", "/../", "/staff-test/", "/guide/?x=2", "/"]
)
def test_new_page_rejects_taken_and_invalid_paths(page, admin_client, path):
    data = dict(
        title="New",
        version="",
        path=path,
        audience="public",
        blocks=[{"id": "p", "type": "p", "children": [{"text": "New"}]}],
    )
    assert (
        admin_client.post(
            reverse("flatpage-new-save"), data, content_type="application/json"
        ).status_code
        == 400
    )
    assert not FlatPage.objects.filter(title="New").exists()


def test_new_page_requires_add_permission(page, client, user):
    user.is_staff = True
    user.save()
    user.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="flatpages", codename="change_flatpage"
        )
    )
    client.force_login(user)
    directory = client.get(reverse("flatpage-list"))
    assert directory.context["directory"]["create"] is None
    assert b"New page" not in directory.content
    assert client.get(reverse("flatpage-new")).status_code == 403
    for action in ("upload", "preview", "save"):
        assert client.post(reverse(f"flatpage-new-{action}")).status_code == 403


def test_first_publish_requires_content_and_explicit_audience(page, admin_client):
    data = dict(
        title="New",
        version="",
        path="/guide/",
        blocks=[{"id": "new", "type": "p", "children": [{"text": " "}]}],
    )
    save = reverse("flatpage-new-save")
    assert (
        admin_client.post(save, data, content_type="application/json").status_code
        == 400
    )
    data["audience"] = "public"
    assert (
        admin_client.post(save, data, content_type="application/json").status_code
        == 400
    )
    assert not FlatPage.objects.filter(url="/guide/").exists()


def publish_for_groups(client, group_ids, audience="groups"):
    return client.post(
        reverse("flatpage-new-save"),
        dict(
            title="Secret guide",
            version="",
            path="/secret-guide/",
            audience=audience,
            groups=group_ids,
            blocks=[{"id": "p", "type": "p", "children": [{"text": "Guide"}]}],
        ),
        content_type="application/json",
    )


def test_publish_for_any_selected_group(page, admin_client, admin_user, client, user):
    first = Group.objects.create(name="Reviewers")
    second = Group.objects.create(name="Writers")
    admin_user.groups.add(first)
    props = admin_client.get(reverse("flatpage-new")).context["editor"]
    assert {"id": first.pk, "name": first.name, "member": True} in props["groups"]
    assert {"id": second.pk, "name": second.name, "member": False} in props["groups"]
    saved = publish_for_groups(admin_client, [first.pk, second.pk])
    created = FlatPage.objects.get(url="/secret-guide/")
    assert saved.json()["edit"] == url(created)
    assert admin_client.get(url(created)).status_code == 200
    assert client.get(created.url).status_code == 404
    client.force_login(user)
    assert client.get(created.url).status_code == 404
    user.groups.add(second)
    assert client.get(created.url).status_code == 200
    assert set(FlatPageVisibility.objects.get(page=created).groups.all()) == {
        first,
        second,
    }


def test_publish_for_other_groups_returns_to_directory(page, admin_client):
    group = Group.objects.create(name="Readers")
    saved = publish_for_groups(admin_client, [group.pk])
    assert saved.json()["edit"] == reverse("flatpage-list")
    assert (
        admin_client.get(url(FlatPage.objects.get(url="/secret-guide/"))).status_code
        == 404
    )


def test_group_publish_requires_visibility_permission(page, client, user):
    user.is_staff = True
    user.save()
    user.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="flatpages",
            codename__in=["change_flatpage", "add_flatpage"],
        )
    )
    client.force_login(user)
    group = Group.objects.create(name="Readers")
    assert "groups" not in client.get(reverse("flatpage-new")).context["editor"]
    assert publish_for_groups(client, [group.pk]).status_code == 403
    assert not FlatPage.objects.filter(url="/secret-guide/").exists()


def test_invalid_groups_cannot_publish_or_fall_back_to_public(page, admin_client):
    group = Group.objects.create(name="Readers")
    for ids in ([], None, [True], ["1"], [group.pk, 9999999]):
        assert publish_for_groups(admin_client, ids).status_code == 400
    assert publish_for_groups(admin_client, [group.pk], "public").status_code == 400
    assert not FlatPage.objects.filter(url="/secret-guide/").exists()


@pytest.mark.parametrize("kind,text", [("h2", ""), ("p", "\n")])
def test_first_publish_rejects_blank_formatting(page, admin_client, kind, text):
    data = dict(
        title="Empty",
        path="/empty/",
        version="",
        audience="public",
        blocks=[{"id": "blank", "type": kind, "children": [{"text": text}]}],
    )
    response = admin_client.post(
        reverse("flatpage-new-save"), data, content_type="application/json"
    )
    assert response.status_code == 400
    assert not FlatPage.objects.filter(url="/empty/").exists()


def test_first_publish_allows_an_image_without_text(page, admin_client):
    data = dict(
        title="Diagram",
        path="/diagram/",
        version="",
        audience="public",
        blocks=[
            {
                "id": "diagram",
                "type": "img",
                "src": "/diagram.gif",
                "alt": "",
                "children": [{"text": ""}],
            }
        ],
    )
    response = admin_client.post(
        reverse("flatpage-new-save"), data, content_type="application/json"
    )
    assert response.status_code == 200
    assert "<img" in FlatPage.objects.get(url="/diagram/").content


def test_admin_locks_site_before_duplicate_path_check(page, site):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from gyrinx.pages.admin import FlatPageAdminForm

    form = FlatPageAdminForm(
        data={"url": page.url, "title": "Duplicate", "sites": [str(site.pk)]}
    )
    with CaptureQueriesContext(connection) as queries:
        assert not form.is_valid()
    assert form.has_error("__all__", "duplicate_url")
    sql = [q["sql"] for q in queries]
    duplicate_check = next(
        i for i, query in enumerate(sql) if 'FROM "django_flatpage"' in query
    )
    assert any(
        'FROM "django_site"' in query and "FOR UPDATE" in query
        for query in sql[:duplicate_check]
    )


@pytest.mark.parametrize("change", ["registration", "groups", "site"])
def test_editor_rechecks_audience_before_saving(page, admin_client, admin_user, change):
    from django.contrib.sites.models import Site

    page.registration_required = True
    page.save()
    rule = FlatPageVisibility.objects.create(page=page)
    team = Group.objects.create(name="Writers")
    admin_user.groups.add(team)
    rule.groups.add(team)
    original = load(page)
    if change == "registration":
        page.registration_required = False
        page.save()
    elif change == "groups":
        rule.groups.add(Group.objects.create(name="Readers"))
    else:
        page.sites.add(Site.objects.create(domain="second.example"))
    response = submit(
        admin_client,
        page,
        "save",
        version=original.version,
        title="Changed",
        blocks=original.blocks,
    )
    assert response.status_code == 409
    assert not FlatPageRevision.objects.exists()


@pytest.mark.parametrize("parent", ["/", "/staff-test", "/staff-test/"])
def test_editor_checks_ancestor_audience(page, admin_client, parent):
    page.url = parent
    page.registration_required = True
    page.save()
    path = "/staff-test/deeper/child/"
    data = dict(
        title="Child",
        version="",
        path=path,
        audience="public",
        blocks=load(page).blocks,
    )

    def publish():
        return admin_client.post(
            reverse("flatpage-new-save"), data, content_type="application/json"
        )

    response = publish()
    assert response.status_code == 400
    assert not FlatPage.objects.filter(url=path).exists()
    data["audience"] = "signed-in"
    assert publish().status_code == 200


def test_group_ancestor_limits_every_selected_group(page, admin_client, admin_user):
    allowed = Group.objects.create(name="Editors")
    extra = Group.objects.create(name="Readers")
    admin_user.groups.add(allowed)
    FlatPageVisibility.objects.create(page=page).groups.add(allowed)
    data = dict(
        title="Child",
        version="",
        path="/staff-test/other/child/",
        audience="groups",
        blocks=load(page).blocks,
    )

    def publish(groups):
        return admin_client.post(
            reverse("flatpage-new-save"),
            dict(data, groups=groups),
            content_type="application/json",
        )

    assert publish([allowed.pk, extra.pk]).status_code == 400
    assert publish([allowed.pk]).status_code == 200


def test_staff_group_publication_and_recovery(
    page, user, client, django_assert_num_queries
):
    user.is_staff = True
    user.save()
    user.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="flatpages",
            codename__in=["change_flatpage", "add_flatpage"],
        ),
        Permission.objects.get(
            content_type__app_label="pages", codename="add_flatpagevisibility"
        ),
    )
    group = Group.objects.create(name="Staff readers")
    user.groups.add(group)
    client.force_login(user)
    assert publish_for_groups(client, [group.pk]).status_code == 200
    created = FlatPage.objects.get(url="/secret-guide/")
    initial = client.get(url(created)).context["editor"]
    edited = submit(
        client,
        created,
        "save",
        version=initial["version"],
        title="Edited",
        blocks=initial["blocks"],
    ).json()
    restored = submit(
        client, created, "restore", version=edited["version"], revision=1
    ).json()
    assert restored["title"] == initial["title"]
    rule = FlatPageVisibility.objects.get(page=created)
    rule.groups.add(
        *Group.objects.bulk_create([Group(name=f"Readers {i}") for i in range(30)])
    )
    with django_assert_num_queries(4):
        assert load(created).version != restored["version"]


def test_visibility_admin_locks_page_before_rule_write(page, admin_client):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    group = Group.objects.create(name="Authors")
    with CaptureQueriesContext(connection) as queries:
        response = admin_client.post(
            reverse("admin:pages_flatpagevisibility_add"),
            {"page": page.pk, "groups": [group.pk]},
        )
    assert response.status_code == 302
    assert FlatPageVisibility.objects.filter(page=page, groups=group).exists()
    statements = [query["sql"] for query in queries]
    insert = next(
        i
        for i, sql in enumerate(statements)
        if 'INSERT INTO "pages_flatpagevisibility"' in sql
    )
    assert any(
        'FROM "django_flatpage"' in sql and "FOR UPDATE" in sql
        for sql in statements[:insert]
    )
    assert any(
        'FROM "django_site"' in sql and "FOR UPDATE" in sql
        for sql in statements[:insert]
    )

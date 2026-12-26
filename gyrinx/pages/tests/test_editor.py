import pytest
from django.contrib.auth.models import Permission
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
        == "This page has changed. Copy your edits before reloading."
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
    links = admin_client.get(reverse("flatpage-list")).context["directory"]["pages"]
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

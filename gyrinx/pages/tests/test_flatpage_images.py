"""Exercise public images from the editor through to a signed-out request."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from threading import Barrier
from uuid import uuid4

import pytest
from bs4 import BeautifulSoup
from django.contrib.flatpages.models import FlatPage
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage, storages
from django.db import connection, connections
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from PIL import Image

from gyrinx.pages.models import FlatPageImage, FlatPageOptions, FlatPageVisibility
from gyrinx.pages.tasks import prepare_flatpage_images

pytestmark = pytest.mark.django_db

CDN = "https://cdn.example.org/"


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_URL = CDN
    settings.MEDIA_ROOT = tmp_path
    settings.BASE_URL = "https://gyrinx.example.org/"
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    }


@pytest.fixture
def publish(site):
    def create(content, *, introduction="", url="/guide/", **options):
        page = FlatPage.objects.create(
            url=url, title="Gang guide", content=content, **options
        )
        page.sites.add(site)
        if introduction:
            FlatPageOptions.objects.create(page=page, introduction=introduction)
        return page

    return create


def upload(size=(1600, 840)):
    buffer = BytesIO()
    Image.new("RGB", size, "#1d3557").save(buffer, format="PNG")
    return CDN + default_storage.save(f"{uuid4()}.png", ContentFile(buffer.getvalue()))


def guide(client, page):
    response = client.get(page.url)
    assert response.status_code == 200
    return BeautifulSoup(response.content, "html.parser")


def prepare():
    prepare_flatpage_images.call()


def test_intro_and_body_share_one_eager_image_before_processing(client, publish):
    src = upload()
    page = publish(
        f'<img src="{src}" width="320" alt="Printed cards" srcset="//evil.test/a 2x" loading="eager">',
        introduction='<img src="/smile.png" alt="">',
    )
    html = guide(client, page)
    first, second = html.select("article img")
    assert first.get("loading", "eager") == "eager"
    assert second["loading"] == "lazy"
    assert second["src"] == src and second["width"] == "320"
    assert not second.has_attr("srcset")
    assert not html.select('meta[property="og:image"]')


def test_admin_commit_queues_the_saved_page_and_rechecks_access(
    client, admin_user, publish, site, task_queue
):
    src = upload((800, 420))
    page = publish("<p>Text</p>")
    # The scheduled import sweep handles other pages independently.
    publish(f'<img src="{upload()}">', url="/other/")
    client.force_login(admin_user)
    url = f"/admin/flatpages/flatpage/{page.pk}/change/"
    assert "Use for link previews" in client.get(url).content.decode()
    data = {
        "title": page.title,
        "url": page.url,
        "sites": [str(site.pk)],
        "content": f'<img alt="A public gang" src="{src}">',
        "options-TOTAL_FORMS": "0",
        "options-INITIAL_FORMS": "0",
        "flatpagevisibility_set-TOTAL_FORMS": "0",
        "flatpagevisibility_set-INITIAL_FORMS": "0",
    }
    with task_queue.capture():
        response = client.post(url, data)
        assert response.status_code == 302
        assert task_queue.pending() == 0
    assert not FlatPageImage.objects.exists()
    rule = FlatPageVisibility.objects.create(page=page)
    task_queue.deliver_all()
    assert task_queue.succeeded() and not FlatPageImage.objects.exists()
    rule.delete()
    with task_queue.capture():
        assert client.post(url, data).status_code == 302
    task_queue.deliver_all()
    image = FlatPageImage.objects.get()
    assert image.source == src.removeprefix(CDN) and image.has_preview
    task_queue.redeliver_last()
    assert FlatPageImage.objects.get().modified == image.modified


def test_local_media_uses_canonical_origin_for_preview(client, settings, publish):
    settings.MEDIA_URL = "/media/"
    src = upload().replace(CDN, "/media/")
    page = publish(f'<img src="{src}" alt="Gang card">')
    prepare()
    html = guide(client, page)
    assert html.select_one('meta[property="og:image"]')["content"].startswith(
        settings.BASE_URL + "media/flatpages/"
    )
    assert html.select_one("article img")["srcset"].startswith("/media/flatpages/")


def test_retry_after_partial_writes_keeps_original_until_ready(
    client, publish, monkeypatch, tmp_path
):
    src = upload()
    page = publish(f'<img src="{src}" alt="Roster">')
    storage = storages["default"]
    save = storage.save

    def interrupted(name, content):
        if name.endswith("preview.jpg"):
            save(name, ContentFile(content.read(32)))
            raise OSError("Upload interrupted")
        return save(name, content)

    with monkeypatch.context() as patch:
        patch.setattr(storage, "save", interrupted)
        prepare()
    assert list(tmp_path.rglob("*.webp"))
    assert not guide(client, page).select(
        "article img[srcset], meta[property='og:image']"
    )
    FlatPageImage.objects.update(modified=timezone.now() - timedelta(hours=2))
    prepare()
    assert len(list(tmp_path.rglob("*.webp"))) == 3
    assert guide(client, page).select_one('meta[property="og:image"]')
    [preview] = tmp_path.rglob("preview.jpg")
    with Image.open(preview) as card:
        card.load()
        assert card.size == (1200, 630)


def test_public_guide_has_responsive_images_and_one_preview(
    client, publish, monkeypatch
):
    src = upload()
    page = publish(
        f'<img src="{src}" alt="A &amp; B &lt;/script&gt;">'
        f'<img src="{src}" alt="Close-up" width="320" height="168">'
    )
    prepare()
    for method in ("open", "exists", "url", "size", "save"):
        monkeypatch.setattr(
            storages["default"],
            method,
            lambda *a, **kw: pytest.fail("storage during GET"),
        )
    html = guide(client, page)
    first, second = html.select("article img")
    assert first["src"] == second["src"] == src
    assert (first["width"], first["height"]) == ("1600", "840")
    assert (second["width"], second["height"]) == ("320", "168")
    assert "480w" in first["srcset"] and src + " 1600w" in first["srcset"]
    assert first["sizes"] == "min(43rem, 100vw - 2rem)"
    assert second["sizes"] == "auto, min(43rem, 100vw - 2rem, 320px)"
    assert second["loading"] == "lazy"
    tags = {m["property"]: m["content"] for m in html.select("meta[property]")}
    assert tags["og:image"].startswith(CDN + "flatpages/")
    assert tags["og:image:alt"] == "A & B </script>"
    assert (tags["og:image:width"], tags["og:image:height"]) == ("1200", "630")
    assert (
        html.select_one('meta[name="twitter:card"]')["content"] == "summary_large_image"
    )
    assert html.select_one('meta[name="twitter:image"]')["content"] == tags["og:image"]
    [script] = html.select('script[type="application/ld+json"]')
    image = json.loads(script.string)["primaryImageOfPage"]
    assert image["url"] == tags["og:image"] and image["width"] == 1200
    markdown = client.get(page.url + "index.md").content.decode()
    assert src in markdown and "srcset" not in markdown


def test_square_upload_leaves_preview_to_next_landscape_image(client, publish):
    square = upload((800, 800))
    landscape = upload((600, 315))
    page = publish(
        f'<img src="{square}" alt="Gang logo"><img src="{landscape}" alt="Gang roster">'
    )
    prepare()
    html = guide(client, page)
    assert html.select_one('[property="og:image:alt"]')["content"] == "Gang roster"
    assert html.select_one("article img")["src"] == square


def test_editor_selection_uses_the_current_description_and_order(client, publish):
    first, second = upload(), upload()
    page = publish(
        f'<img src="{second}" alt="After hiring" class="link-preview">',
        introduction=f'<img src="{first}" alt="Before hiring">',
    )
    prepare()
    html = guide(client, page)
    assert html.select_one('[property="og:image:alt"]')["content"] == "After hiring"
    preview = html.select_one('[property="og:image"]')["content"]
    assert second.removeprefix(CDN) in preview
    with (
        default_storage.open(preview.removeprefix(CDN)) as stored,
        Image.open(stored) as image,
    ):
        assert image.size == (1200, 630) and image.format == "JPEG"

    page.content = f'<img src="{second}" alt="After hiring">'
    page.save()
    assert (
        guide(client, page).select_one('[property="og:image:alt"]')["content"]
        == "Before hiring"
    )
    page.options.introduction = (
        f'<img src="{first}" alt="Before hiring" class="no-preview">'
    )
    page.options.save()
    page.content = f'<img src="{second}" alt=" ">'
    page.save()
    html = guide(client, page)
    assert not html.select('meta[property^="og:image"], meta[name^="twitter:image"]')
    assert html.select_one('meta[name="twitter:card"]')["content"] == "summary"
    assert (
        "primaryImageOfPage"
        not in html.select_one('script[type="application/ld+json"]').string
    )


def test_lazy_images_keep_percentage_widths_and_their_aspect_ratio(client, publish):
    src = upload()
    page = publish(
        f'<img src="{src}"><img src="{src}" width="100%" height="">'
        f'<img src="{src}" width="66%" style="border: 1px solid black">'
    )
    prepare()
    _, full, inset = guide(client, page).select("article img")
    assert full["width"] == "100%" and inset["width"] == "66%"
    for tag in (full, inset):
        assert tag["loading"] == "lazy"
        assert not tag["sizes"].startswith("auto")
        assert "aspect-ratio: auto 1600 / 840" in tag["style"]
    assert "border" in inset["style"]


def test_unsafe_or_external_sources_never_reach_storage_or_previews(
    client, publish, monkeypatch
):
    key = f"{uuid4()}.png"
    addresses = [
        "https://cdn.example.org.invalid/" + key,
        "//cdn.example.org/" + key,
        CDN + key + "?signature=secret",
        CDN + key + "#part",
        CDN + "other/../" + key,
        CDN + "%2e%2e/" + key,
        CDN + "portraits/" + key,
        CDN + key + ".svg",
        "http://localhost/" + key,
    ]
    page = publish(
        "".join(
            f'<img src="{src}" class="link-preview" alt="Crew">' for src in addresses
        )
    )
    monkeypatch.setattr(
        storages["default"], "open", lambda *a, **kw: pytest.fail("untrusted source")
    )
    prepare()
    assert not FlatPageImage.objects.exists()
    assert not guide(client, page).select("img[srcset], [property='og:image']")


def test_private_pages_do_not_publish_or_prepare_images(client, publish, user):
    private = upload()
    hidden = publish(f'<img src="{private}" alt="Hidden">')
    rule = FlatPageVisibility.objects.create(page=hidden)
    publish(
        f'<img src="{upload()}" alt="Sign in">',
        url="/members/",
        registration_required=True,
    )
    publish(
        f'<img src="{upload()}" alt="Custom">',
        url="/custom/",
        template_name="custom.html",
    )
    publish(f'<img src="{upload()}" alt="Shadowed">', url="/changelog/")
    prepare()
    assert not FlatPageImage.objects.exists()

    rule.delete()
    prepare()
    assert guide(client, hidden).select_one('meta[property="og:image"]')
    hidden.registration_required = True
    hidden.save()
    assert client.get(hidden.url).status_code == 302
    client.force_login(user)
    html = guide(client, hidden)
    assert html.select_one('meta[name="robots"]')["content"] == "noindex"
    assert not html.select(
        'meta[property^="og:"], meta[name^="twitter:"], script[type="application/ld+json"]'
    )


def test_animation_retains_all_frames_and_small_images_stay_small(client, publish):
    buffer = BytesIO()
    first, last = (Image.new("RGB", (800, 420), colour) for colour in ("red", "blue"))
    first.save(buffer, "GIF", append_images=[last], save_all=True, duration=100)
    gif = CDN + default_storage.save(f"{uuid4()}.gif", ContentFile(buffer.getvalue()))
    small = upload((80, 100))
    page = publish(
        f'<img src="{small}" alt="Icon"><img src="{gif}" alt="Moving a fighter">'
    )
    prepare()
    html = guide(client, page)
    icon, animation = html.select("article img")
    assert (icon["width"], icon["height"]) == ("80", "100")
    assert (animation["width"], animation["height"]) == ("800", "420")
    assert animation["loading"] == "lazy" and animation["src"] == gif
    assert not html.select('img[srcset], meta[property="og:image"]')
    with default_storage.open(gif.removeprefix(CDN)) as saved:
        assert saved.read() == buffer.getvalue()


def test_webp_keeps_colour_key_transparency(client, publish):
    buffer = BytesIO()
    image = Image.new("RGB", (1200, 640), "red")
    image.paste("blue", (600, 0, 1200, 640))
    image.save(buffer, "PNG", transparency=(255, 0, 0))
    key = default_storage.save(f"{uuid4()}.png", ContentFile(buffer.getvalue()))
    page = publish(f'<img src="{CDN}{key}" width="100%">')
    prepare()
    tag = guide(client, page).select_one("article img")
    path = tag["srcset"].split()[0].removeprefix(CDN)
    with default_storage.open(path) as file, Image.open(file) as small:
        assert small.format == "WEBP"
        assert small.convert("RGBA").getpixel((10, 10))[3] == 0
        assert small.convert("RGBA").getpixel((470, 10))[3] == 255
    assert tag["sizes"] == "min(43rem, 100vw - 2rem)"


def test_query_count_is_constant_for_repeated_and_distinct_images(client, publish):
    sources = [upload((120, 90)) for _ in range(12)]
    page = publish("".join(f'<img src="{src}">' for src in sources))
    prepare()
    guide(client, page)

    def queries(images):
        page.content = "".join(f'<img src="{src}">' for src in images)
        page.save()
        with CaptureQueriesContext(connection) as sql:
            response = guide(client, page)
        assert len(response.select('article img[width="120"]')) == len(images)
        assert sum("pages_flatpageimage" in q["sql"] for q in sql) == 1
        assert not any('FROM "pages_flatpageoptions"' in q["sql"] for q in sql)
        return len(sql)

    assert queries(sources[:1]) == queries(sources * 3)


def test_task_retries_failed_uploads_and_keeps_work_bounded(publish, monkeypatch):
    from gyrinx.pages import tasks

    monkeypatch.setattr(tasks, "BATCH_SIZE", 1)
    broken = "00000000-0000-4000-8000-000000000000.png"
    valid = upload((90, 60))
    publish(f'<img src="{CDN}{broken}"><img src="{valid}">')
    prepare()
    assert list(FlatPageImage.objects.values_list("width", flat=True)) == [0]
    FlatPageImage.objects.update(modified=timezone.now() - timedelta(hours=2))
    prepare()
    assert FlatPageImage.objects.get(width=90).height == 60
    original = default_storage.open(valid.removeprefix(CDN))
    with original:
        default_storage.save(broken, original)
    FlatPageImage.objects.filter(source=broken).update(
        modified=timezone.now() - timedelta(hours=2)
    )
    prepare()
    assert FlatPageImage.objects.filter(width=90).count() == 2


def test_rotated_photo_uses_display_dimensions_and_leaves_original_intact(
    client, publish
):
    data = BytesIO()
    exif = Image.Exif()
    exif[274] = 6  # Rotate 90 degrees clockwise for display.
    Image.new("RGB", (420, 800)).save(data, "JPEG", exif=exif)
    key = default_storage.save(f"{uuid4()}.jpg", ContentFile(data.getvalue()))
    page = publish(f'<img src="{CDN}{key}" alt="Fighters in cover">')
    prepare()
    html = guide(client, page)
    tag = html.select_one("article img")
    assert (tag["width"], tag["height"]) == ("800", "420")
    assert html.select_one('meta[property="og:image"]')
    with default_storage.open(key) as src:
        assert src.read() == data.getvalue()


def test_oversized_upload_is_rejected_before_download(publish, monkeypatch):
    from gyrinx.pages import tasks

    publish(f'<img src="{upload()}">')
    oversized = ContentFile(b"oversized")
    monkeypatch.setattr(tasks, "MAX_BYTES", oversized.size - 1)
    monkeypatch.setattr(
        oversized.file, "read", lambda *args: pytest.fail("downloaded oversized file")
    )
    monkeypatch.setattr(storages["default"], "open", lambda *args: oversized)
    prepare()
    assert FlatPageImage.objects.get().rejected


def test_invalid_and_oversized_uploads_leave_usable_article(
    client, publish, monkeypatch
):
    from gyrinx.pages import tasks

    monkeypatch.setattr(tasks, "MAX_PIXELS", 10_000)
    monkeypatch.setattr(tasks, "MAX_BYTES", 1024)
    invalid = default_storage.save(f"{uuid4()}.png", ContentFile(b"invalid"))
    page = publish(
        f'<img src="{CDN}{invalid}" alt="Map">'
        f'<img src="{upload()}" alt="Full roster">'
        f'<img src="{upload((200, 200))}" alt="Players">'
        f'<img src="{upload((50, 50))}" alt="Counter">'
    )
    prepare()
    html = guide(client, page)
    assert [tag.get("width") for tag in html.select("article img")] == [
        None,
        None,
        None,
        "50",
    ]
    assert not html.select("article img[srcset], meta[property='og:image']")
    assert FlatPageImage.objects.filter(rejected=True).count() == 3
    FlatPageImage.objects.update(modified=timezone.now() - timedelta(hours=2))
    monkeypatch.setattr(
        storages["default"],
        "open",
        lambda *a, **kw: pytest.fail("retried invalid file"),
    )
    prepare()


def test_tall_screenshot_keeps_dimensions_when_too_tall_for_webp(client, publish):
    src = upload((500, 17500))
    page = publish(f'<img src="{src}" alt="Timeline">')
    prepare()
    tag = guide(client, page).select_one("article img")
    assert (tag["width"], tag["height"]) == ("500", "17500")
    assert tag["src"] == src and not tag.has_attr("srcset")


@pytest.mark.django_db(transaction=True)
def test_simultaneous_preparation_publishes_one_set_of_files(publish, tmp_path):
    src = upload((680, 420))
    publish(f'<img src="{src}" alt="A gang">')
    barrier = Barrier(2)

    def worker():
        try:
            barrier.wait(timeout=10)
            prepare()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(worker) for _ in range(2)]
        for job in jobs:
            job.result(timeout=15)

    assert FlatPageImage.objects.get().has_preview
    assert sorted(
        item.name for item in tmp_path.rglob("*") if item.is_file()
    ) == sorted([src.removeprefix(CDN), "480.webp", "preview.jpg"])


def test_mobile_image_width_can_exceed_a_fixed_desktop_size(client, publish):
    src = upload((1400, 800))
    page = publish(
        f'<img src="{src}" width="160" height="92" alt="Map" class="no-preview mobile-width-100">'
    )
    prepare()
    html = guide(client, page)
    image = html.select_one("article img")
    assert image["width"] == "160"
    assert (
        image["sizes"]
        == "(width < 40rem) calc(100vw - 2rem), min(43rem, 100vw - 2rem, 160px)"
    )
    assert not html.select_one('[property="og:image"]')


def test_only_a_published_public_cover_supplies_link_metadata(
    client, publish, admin_user
):
    from gyrinx.pages import revisions

    article, cover = upload(), upload()
    page = publish(f'<img src="{article}" alt="Fighters" class="link-preview">')
    current = revisions.current_revision(page)
    proposal = {"src": cover, "alt": "The trading post"}
    candidate = revisions.edit_revision(
        current, page.title, current.blocks, cover=proposal
    )
    original = page.content
    prepare()
    assert not FlatPageImage.objects.filter(source=cover.removeprefix(CDN)).exists()
    assert (
        guide(client, page).select_one('[property="og:image:alt"]')["content"]
        == "Fighters"
    )

    revisions.publish_revision(page, current, candidate, admin_user)
    assert page.content == original
    prepare()
    html = guide(client, page)
    assert not html.select(f'article img[src="{cover}"]')
    assert html.select_one("article img").get("loading", "eager") == "eager"
    assert html.select_one('[property="og:image:alt"]')["content"] == proposal["alt"]
    assert (
        cover.removeprefix(CDN) in html.select_one('[name="twitter:image"]')["content"]
    )
    latest = revisions.current_revision(page)
    revisions.publish_revision(
        page,
        latest,
        revisions.edit_revision(latest, page.title, latest.blocks, cover=None),
        admin_user,
    )
    assert (
        guide(client, page).select_one('[property="og:image:alt"]')["content"]
        == "Fighters"
    )


def test_restricted_pages_never_queue_covers(client, publish, admin_user):
    from gyrinx.pages import revisions

    cover = upload()
    page = publish("<p>Private guide</p>", registration_required=True)
    current = revisions.current_revision(page)
    candidate = revisions.edit_revision(
        current, page.title, current.blocks, cover={"src": cover, "alt": "Map"}
    )
    revisions.publish_revision(page, current, candidate, admin_user)
    prepare()
    assert not FlatPageImage.objects.exists()
    client.force_login(admin_user)
    assert not guide(client, page).select_one('[property="og:image"]')


def test_published_cover_uses_one_image_lookup_as_the_history_grows(
    client, publish, admin_user
):
    from gyrinx.pages import revisions

    src = upload()
    cover = upload()
    page = publish(f'<img src="{src}" alt="Map">' * 16)
    prepare()
    guide(client, page)

    def read_guide():
        with CaptureQueriesContext(connection) as sql:
            result = guide(client, page)
        assert sum("pages_flatpageimage" in q["sql"] for q in sql) == 1
        assert not any("page_drafts_" in q["sql"] for q in sql)
        return result, len(sql)

    _, baseline = read_guide()
    current = revisions.current_revision(page)
    for i in range(12):
        candidate = revisions.edit_revision(
            current,
            page.title,
            current.blocks,
            cover={"src": cover, "alt": f"Outpost {i + 1}"},
        )
        current = revisions.publish_revision(page, current, candidate, admin_user)
    pending, count = read_guide()
    assert count == baseline
    assert not pending.select_one('[property="og:image"]')
    prepare()
    ready, count = read_guide()
    assert count == baseline
    assert ready.select_one('[property="og:image:alt"]')["content"] == "Outpost 12"
    assert len(ready.select("article img")) == 16


def test_changelog_cover_requires_published_revision(client):
    from django.urls import reverse

    from gyrinx.pages.changelog.models import ChangelogDraft, ChangelogRevision
    from gyrinx.pages.tasks import prepare_changelog_cover
    from gyrinx.site.models import ChangelogEntry

    entry = ChangelogEntry.objects.create(
        title="New entries", date=timezone.localdate()
    )
    cover = {"src": upload(), "alt": "The market"}
    ChangelogDraft.objects.create(entry=entry, active=True, cover=cover)
    url = reverse("changelog-entry", args=[entry.pk])

    def metadata():
        result = client.get(url)
        assert result.status_code == 200
        return BeautifulSoup(result.content, "html.parser").select_one(
            'meta[property="og:image:alt"]'
        )

    prepare_changelog_cover.call(str(entry.pk))
    assert not FlatPageImage.objects.exists()
    assert metadata() is None
    ChangelogRevision.objects.create(entry=entry, number=1, cover=cover)
    prepare_changelog_cover.call(str(entry.pk))
    prepare_changelog_cover.call(str(entry.pk))
    assert FlatPageImage.objects.count() == 1
    assert metadata()["content"] == "The market"
    ChangelogRevision.objects.create(entry=entry, number=2, cover=None)
    assert metadata() is None
    ChangelogRevision.objects.create(
        entry=entry, number=3, cover={"src": upload(), "alt": "Hidden"}
    )
    entry.archived = True
    entry.save()
    prepare_changelog_cover.call(str(entry.pk))
    assert FlatPageImage.objects.count() == 1
    assert client.get(url).status_code == 404


def test_scheduled_scan_retries_only_current_public_changelog_covers(monkeypatch):
    from gyrinx.pages.changelog.models import ChangelogRevision
    from gyrinx.pages.tasks import prepare_changelog_cover
    from gyrinx.site.models import ChangelogEntry

    entry = ChangelogEntry.objects.create(title="Cards", date=timezone.localdate())
    for number in (1, 2):
        ChangelogRevision.objects.create(
            entry=entry, number=number, cover={"src": upload(), "alt": "Cards"}
        )

    def interrupted(*args, **kwargs):
        raise OSError("Storage unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(storages["default"], "open", interrupted)
        prepare_changelog_cover.call(str(entry.pk))
    assert not FlatPageImage.objects.get().width
    FlatPageImage.objects.update(modified=timezone.now() - timedelta(hours=2))
    prepare()
    assert FlatPageImage.objects.get().has_preview
    ChangelogRevision.objects.create(entry=entry, number=3, cover=None)
    FlatPageImage.objects.all().delete()
    prepare()
    assert not FlatPageImage.objects.exists()

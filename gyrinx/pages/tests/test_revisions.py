import pytest
from django.contrib.flatpages.models import FlatPage
from django.core.exceptions import PermissionDenied, ValidationError

from gyrinx.pages import revisions
from gyrinx.pages.models import FlatPageDocument, FlatPageRevision, FlatPageVisibility

pytestmark = pytest.mark.django_db

ORIGINAL = "<p>Before</p>\n\n<p>Second</p>"
EDIT = [{"id": "intro", "type": "p", "children": [{"text": "After"}]}]


@pytest.fixture
def page(site, settings):
    settings.FLATPAGE_EDITOR_ENABLED = True
    page = FlatPage.objects.create(
        url="/guide/", title="Guide", content=ORIGINAL, registration_required=True
    )
    page.sites.add(site)
    return page


def publish(page, user):
    document = revisions.load(page)
    return revisions.save(
        page, user=user, title="Edited", version=document.version, blocks=EDIT
    )


def test_open_preview_and_unchanged_save_leave_legacy_page_alone(page, user):
    original = revisions.load(page)
    assert original.history == []
    draft = revisions.preview(
        page, version=original.version, title="Edited", blocks=EDIT
    )
    assert draft.content == "<p>After</p>"
    assert page.content == ORIGINAL
    assert (
        revisions.save(
            page,
            version=original.version,
            title=original.title,
            blocks=original.blocks,
            user=user,
        )
        == original
    )
    assert not FlatPageDocument.objects.filter(page=page).exists()
    page.refresh_from_db()
    assert page.content == ORIGINAL


def test_restore_appends_exact_source_and_retains_access(
    page, user, site, django_assert_num_queries
):
    published = publish(page, user)
    page.refresh_from_db()
    assert page.content == "<p>After</p>"
    assert [row["number"] for row in published.history] == [2, 1]
    assert published.history[0]["author"] == user.username
    original = revisions.preview_revision(page, number=1)
    assert original.content == ORIGINAL
    assert page.content == "<p>After</p>"
    restored = revisions.restore(page, version=published.version, number=1, user=user)
    assert [row["number"] for row in restored.history] == [3, 2, 1]
    page.refresh_from_db()
    assert page.content == ORIGINAL and page.title == "Guide"
    assert page.registration_required and page.sites.get() == site
    # Latest revision, history, sites and visibility rules (including groups).
    with django_assert_num_queries(4):
        assert revisions.load(page) == restored
    assert revisions.preview_revision(page, number=2).content == "<p>After</p>"


def test_title_only_edit_preserves_original_markup(page, user):
    original = revisions.load(page)
    revisions.save(
        page, version=original.version, title="New", blocks=original.blocks, user=user
    )
    page.refresh_from_db()
    assert page.title == "New" and page.content == ORIGINAL


def test_stale_page_cannot_overwrite_or_restore_even_after_round_trip(page, user):
    original = revisions.load(page)
    saved = publish(page, user)
    restored = revisions.restore(page, version=saved.version, number=1, user=user)
    assert restored.version != original.version
    with pytest.raises(revisions.Conflict):
        revisions.save(
            page, version=original.version, title="Oops", blocks=EDIT, user=user
        )
    with pytest.raises(revisions.Conflict):
        revisions.restore(page, version=saved.version, number=2, user=user)
    assert FlatPageRevision.objects.filter(document__page=page).count() == 3


def test_external_change_cannot_be_silently_overwritten(page, user):
    version = revisions.load(page).version
    FlatPage.objects.filter(pk=page.pk).update(content="<p>Admin edit</p>")
    with pytest.raises(revisions.Conflict):
        revisions.save(page, version=version, title="Oops", blocks=EDIT, user=user)
    page.refresh_from_db()
    saved = publish(page, user)
    FlatPage.objects.filter(pk=page.pk).update(title="Another edit")
    with pytest.raises(revisions.Conflict):
        revisions.restore(page, version=saved.version, number=1, user=user)


def test_reject_invalid_input_before_publishing(page, user):
    version = revisions.load(page).version
    for title in [" ", "a" * 201, None, "a\x00b", "\ud800"]:
        with pytest.raises(ValidationError):
            revisions.save(page, version=version, title=title, blocks=EDIT, user=user)
    with pytest.raises(ValidationError):
        revisions.restore(page, version=version, number=1, user=user)
    assert not FlatPageDocument.objects.filter(page=page).exists()
    page.template_name = "custom.html"
    with pytest.raises(ValidationError):
        revisions.load(page)


def test_failed_publication_rolls_back_new_document(page, user, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("failed write")

    monkeypatch.setattr(FlatPage, "save", fail)
    with pytest.raises(RuntimeError, match="failed write"):
        publish(page, user)
    assert not FlatPageDocument.objects.filter(page=page).exists()


def test_admin_stale_tinymce_post_rejected_after_conversion_even_with_flag_off(
    page, admin_client, admin_user, site, settings
):
    url = f"/admin/flatpages/flatpage/{page.pk}/change/"
    assert b'id="id_content"' in admin_client.get(url).content
    publish(page, admin_user)
    settings.FLATPAGE_EDITOR_ENABLED = False
    assert b'id="id_content"' not in admin_client.get(url).content
    data = {
        "url": "/new-guide/",
        "sites": [str(site.pk)],
        "options-TOTAL_FORMS": "0",
        "options-INITIAL_FORMS": "0",
        "flatpagevisibility_set-TOTAL_FORMS": "0",
        "flatpagevisibility_set-INITIAL_FORMS": "0",
    }
    stale = admin_client.post(url, {**data, "title": "Old", "content": ORIGINAL})
    assert b"This page now uses Plate" in stale.content
    page.refresh_from_db()
    assert page.url == "/guide/"
    assert admin_client.post(url, data).status_code == 302
    page.refresh_from_db()
    assert page.url == "/new-guide/"
    assert page.title == "Edited" and page.content == "<p>After</p>"


def test_admin_edit_link_requires_feature_and_default_template(
    page, admin_client, settings
):
    settings.FLATPAGE_EDITOR_ENABLED = True
    url = f"/admin/flatpages/flatpage/{page.pk}/change/"
    assert b"Edit in Plate" in admin_client.get(url).content
    page.template_name = "custom.html"
    page.save()
    assert b"Edit in Plate" not in admin_client.get(url).content


def test_save_and_restore_recheck_site_and_visibility_after_lock(page, user):
    saved = publish(page, user)
    visibility = FlatPageVisibility.objects.create(page=page)
    with pytest.raises(PermissionDenied):
        revisions.restore(page, version=saved.version, number=1, user=user)
    visibility.delete()
    page.sites.clear()
    with pytest.raises(PermissionDenied):
        revisions.save(
            page, version=saved.version, title="Oops", blocks=EDIT, user=user
        )


def test_unchanged_units_keep_original_source_after_edit_and_reorder(page, user):
    first = "<p><b>One</b> &amp; two</p>"
    page.content = first + "<p>Last</p>"
    page.save()
    document = revisions.load(page)
    document.blocks[1]["children"][0]["text"] = "New"
    revisions.save(
        page,
        version=document.version,
        title=page.title,
        blocks=document.blocks[::-1],
        user=user,
    )
    page.refresh_from_db()
    assert page.content == "<p>New</p>\n" + first


def test_protected_excerpt_is_text_only_and_never_written_back(page, user):
    page.content = "<div class='legacy'><b>Original</b></div>"
    page.save()
    document = revisions.load(page)
    assert document.blocks[0]["reason"] == "Original"
    document.blocks[0]["reason"] = "Fake"
    saved = revisions.save(
        page, version=document.version, title="New", blocks=document.blocks, user=user
    )
    assert saved.blocks[0]["reason"] == "Original"
    page.refresh_from_db()
    assert page.content == "<div class='legacy'><b>Original</b></div>"


def test_disabled_editor_prevents_revision_writes(page, user, settings):
    settings.FLATPAGE_EDITOR_ENABLED = False
    with pytest.raises(PermissionDenied):
        publish(page, user)
    assert not FlatPageDocument.objects.exists()
    settings.FLATPAGE_EDITOR_ENABLED = True
    saved = publish(page, user)
    settings.FLATPAGE_EDITOR_ENABLED = False
    with pytest.raises(PermissionDenied):
        revisions.restore(page, version=saved.version, number=1, user=user)
    assert FlatPageRevision.objects.count() == 2


def test_previously_protected_image_is_editable_without_rewriting_history(page, user):
    image = '<p dir="ltr"><strong><img alt="" src="/one.jpg"/></strong></p>'
    other = '<div class="custom">Keep this</div>'
    page.content = image + "\n" + other
    page.save()
    revision = FlatPageRevision.objects.create(
        document=FlatPageDocument.objects.create(page=page),
        number=1,
        title=page.title,
        content=page.content,
        protected={"old": image, "other": other},
        blocks=[
            {
                "id": key,
                "type": "protected",
                "ref": key,
                "reason": "Existing formatting",
                "children": [{"text": ""}],
            }
            for key in ("old", "other")
        ],
    )
    draft = revisions.load(page)
    assert [b["type"] for b in draft.blocks] == ["img", "protected"]
    assert draft.blocks[0]["id"] == "old"
    assert (
        revisions.preview(
            page, title="New", version=draft.version, blocks=draft.blocks
        ).content
        == page.content
    )
    draft.blocks[0]["alt"] = "New"
    revisions.save(
        page, title=page.title, version=draft.version, blocks=draft.blocks, user=user
    )
    page.refresh_from_db()
    assert (
        page.content
        == '<p dir="ltr"><strong><img src="/one.jpg" alt="New"></strong></p>\n' + other
    )
    revision.refresh_from_db()
    assert revision.protected["old"] == image


def test_upgrade_saved_heading_and_preserve_its_source_on_sibling_edit(page, user):
    heading = "<h2><strong>Try <a href='/new/'>this</a>.</strong></h2>"
    page.content = heading + "\n<p>Before</p>"
    page.save()
    old = FlatPageRevision.objects.create(
        document=FlatPageDocument.objects.create(page=page),
        number=1,
        title=page.title,
        content=page.content,
        protected={"old": heading},
        blocks=[
            {
                "id": "kept",
                "type": "protected",
                "ref": "old",
                "children": [{"text": ""}],
            },
            {"id": "next", "type": "p", "children": [{"text": "Before"}]},
        ],
    )
    draft = revisions.load(page)
    first, second = draft.blocks
    assert (first["id"], first["type"]) == ("kept", "h2")
    first["children"][1]["id"] = "plate-link-id"
    second["children"][0]["text"] = "After"
    revisions.save(
        page, title=page.title, version=draft.version, blocks=draft.blocks, user=user
    )
    page.refresh_from_db()
    assert page.content == heading + "\n<p>After</p>"
    old.refresh_from_db()
    assert old.protected == {"old": heading}


def test_admin_edit_link_requires_page_access(page, admin_client, settings):
    settings.FLATPAGE_EDITOR_ENABLED = True
    url = f"/admin/flatpages/flatpage/{page.pk}/change/"
    visibility = FlatPageVisibility.objects.create(page=page)
    assert b"Edit in Plate" not in admin_client.get(url).content
    visibility.delete()
    page.sites.clear()
    assert b"Edit in Plate" not in admin_client.get(url).content

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.db import connection, connections
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from gyrinx.pages.changelog import api, documents, services
from gyrinx.pages.changelog.models import (
    ChangelogDraft,
    ChangelogDraftSnapshot,
    ChangelogRevision,
)
from gyrinx.pages.drafts.tasks import prune_page_drafts
from gyrinx.pages.revisions import Conflict
from gyrinx.site.models import ChangelogEntry, ChangelogEntryTag

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def enable(settings, site):
    settings.ADMIN_REQUIRE_MFA = False
    settings.CHANGELOG_EDITOR_ENABLED = True


@pytest.fixture
def writer(make_user):
    def create(name="reporter"):
        user = make_user(name, "password")
        user.is_staff = True
        user.save()
        user.user_permissions.add(
            *Permission.objects.filter(
                content_type__app_label="changelog_drafts",
                codename__in=["add_changelogdraft", "change_changelogdraft"],
            )
        )
        client = Client()
        client.force_login(user)
        return client

    return create


@pytest.fixture
def entry():
    row = ChangelogEntry.objects.create(
        title="Original title",
        date=date(2026, 1, 3),
        body="<p>Original body</p>\n",
        flair_text="Original",
        second_flair_text="Fix",
    )
    row.tags.add(ChangelogEntryTag.objects.create(name="N23"))
    return row


@pytest.fixture
def body():
    tag = ChangelogEntryTag.objects.create(name="N26")
    return {
        "title": "New tools",
        "blocks": [
            {
                "id": "question",
                "type": "faq",
                "label": "When?",
                "children": [{"text": "Today", "bold": True}],
            }
        ],
        "details": {
            "date": "2027-01-01",
            "tags": [str(tag.pk)],
            "flairs": [
                {"text": "New", "colour": "green", "pulse": True, "active": True},
                {"text": "Soon", "colour": "red", "pulse": False, "active": False},
            ],
        },
    }


def path(target, action):
    ids = (
        {"entry_id": target.pk}
        if isinstance(target, ChangelogEntry)
        else {"draft_id": target}
    )
    return reverse(f"changelog-draft-{action}", kwargs=ids)


def seen(target, n=0):
    return {
        "version": documents.live_version(
            target if isinstance(target, ChangelogEntry) else None
        ),
        "draftVersion": n,
    }


def post(client, target, action, data):
    return client.post(path(target, action), data, content_type="application/json")


def test_new_draft_is_private_and_publishing_is_idempotent(
    writer, admin_client, body, client
):
    reporter = writer()
    others = writer("second")
    props = reporter.get(reverse("changelog-new")).context["editor"]
    assert props["creating"] and not props["canPublish"]
    assert props["details"]["date"] == timezone.localdate().isoformat()
    assert not any(f["active"] for f in props["details"]["flairs"])
    assert not ChangelogDraft.objects.exists()
    assert (
        reporter.get(props["resume"]).context["editor"]["endpoints"]
        == props["endpoints"]
    )
    assert others.get(props["resume"]).status_code == 404
    draft_id = uuid4()
    data = seen(draft_id) | body
    response = post(reporter, draft_id, "save", data)
    assert response.json()["draftVersion"] == 1
    assert "no-store" in response["Cache-Control"]
    assert post(reporter, draft_id, "save", data).json() == response.json()
    assert not ChangelogEntry.objects.exists()
    assert not ChangelogRevision.objects.exists()
    assert b"New tools" not in client.get(reverse("changelog")).content
    assert b"New tools" in admin_client.get(reverse("changelog-list")).content
    assert b"New tools" not in others.get(reverse("changelog-list")).content
    assert others.get(path(draft_id, "history")).status_code == 404
    assert (
        others.get(reverse("changelog-draft-edit", args=[draft_id])).status_code == 404
    )
    assert post(others, draft_id, "save", data).status_code == 409
    assert post(reporter, draft_id, "publish", seen(draft_id, 1)).status_code == 403
    assert post(admin_client, draft_id, "publish", seen(draft_id)).status_code == 409
    published = post(admin_client, draft_id, "publish", seen(draft_id, 1))
    assert published.status_code == 200
    assert (
        post(admin_client, draft_id, "publish", seen(draft_id, 1)).json()
        == published.json()
    )
    entry = ChangelogEntry.objects.get()
    assert published.json()["edit"] == reverse("changelog-edit", args=[entry.pk])
    assert (
        reporter.get(reverse("changelog-draft-edit", args=[draft_id])).url
        == published.json()["edit"]
    )
    assert entry.cms_revisions.get().number == 1
    assert documents.entry_details(entry) == body["details"]
    assert (
        entry.body
        == "<details><summary>When?</summary><p><strong>Today</strong></p></details>"
    )
    assert (
        b"New tools" in client.get(reverse("changelog-entry", args=[entry.pk])).content
    )
    assert b"New tools" in client.get(reverse("changelog") + "?tag=n26").content


def test_existing_entry_preview_publish_and_restore_preserve_versions(
    entry, body, admin_client, writer, settings
):
    settings.MEDIA_URL = "https://cdn.example.org/"
    cover = {"src": settings.MEDIA_URL + str(uuid4()) + ".jpg", "alt": "Dock"}
    original = entry.body
    before = documents.entry_details(entry)
    editor = writer()
    data = seen(entry) | body | {"cover": cover}
    preview = post(editor, entry, "preview", data | {"dark": True}).json()
    assert "<details><summary>When?</summary>" in preview["html"]
    assert 'class="dark"' in preview["html"]
    assert "1 January 2027" in preview["html"] and "N26" in preview["html"]
    assert preview["cover"] == cover
    assert not ChangelogDraft.objects.exists()
    assert post(editor, entry, "save", data).json()["draftVersion"] == 1
    assert post(editor, entry, "save", data | {"cover": None}).status_code == 409
    changed = body["details"] | {"date": "2027-01-02"}
    assert post(editor, entry, "save", data | {"details": changed}).status_code == 409
    entry.refresh_from_db()
    assert entry.body == original
    assert documents.entry_details(entry) == before
    assert (
        post(
            admin_client, entry, "publish", seen(entry, 1) | {"title": "unsaved"}
        ).status_code
        == 400
    )
    confirmation = seen(entry, 1)
    published = post(admin_client, entry, "publish", confirmation)
    assert published.status_code == 200
    assert post(admin_client, entry, "publish", confirmation).json() == published.json()
    entry.refresh_from_db()
    assert documents.entry_details(entry) == body["details"]
    assert entry.cms_revisions.get(number=1).content == original
    assert entry.cms_revisions.get(number=2).cover == cover
    history = editor.get(path(entry, "history")).json()
    assert [row["number"] for row in history["published"]] == [2, 1]
    restore = seen(entry, 2) | {"revision": 1}
    assert post(editor, entry, "preview", restore).json()["cover"] is None
    assert post(editor, entry, "restore", restore).json()["draftVersion"] == 3
    entry.refresh_from_db()
    assert entry.title == body["title"]
    assert post(admin_client, entry, "publish", seen(entry, 3)).status_code == 200
    entry.refresh_from_db()
    assert entry.body == original
    assert documents.entry_details(entry) == before
    assert entry.cms_revisions.get(number=3).cover is None


def test_admin_tag_change_requires_publisher_review(entry, body, admin_client, writer):
    editor = writer()
    before = seen(entry)
    assert post(editor, entry, "save", before | body).status_code == 200
    entry.tags.clear()
    stale = before | {"draftVersion": 1}
    assert post(admin_client, entry, "publish", stale).status_code == 409
    assert post(editor, entry, "save", before | body).status_code == 409
    assert editor.get(reverse("changelog-edit", args=[entry.pk])).context["editor"][
        "needsReview"
    ]
    current = seen(entry, 1)
    assert post(admin_client, entry, "publish", current).status_code == 409
    assert post(editor, entry, "review", current).status_code == 403
    assert post(admin_client, entry, "review", current).status_code == 200
    assert post(admin_client, entry, "publish", current).status_code == 409
    assert post(admin_client, entry, "publish", seen(entry, 2)).status_code == 200
    assert entry.cms_revisions.get(number=1).details["tags"] == []


def test_archived_entry_cannot_be_changed_or_restored(
    entry, body, admin_client, writer
):
    assert post(admin_client, entry, "save", seen(entry) | body).status_code == 200
    entry.archive()
    assert post(admin_client, entry, "publish", seen(entry, 1)).status_code == 404
    assert (
        admin_client.get(reverse("changelog-edit", args=[entry.pk])).status_code == 404
    )
    assert (
        admin_client.get(reverse("changelog-list")).context["library"]["items"][0][
            "status"
        ]
        == "archived"
    )
    assert not writer().get(reverse("changelog-list")).context["library"]["items"]


def test_discard_recovery_and_retention(admin_client, body):
    target = uuid4()
    assert post(admin_client, target, "save", seen(target) | body).status_code == 200
    assert post(admin_client, target, "discard", seen(target, 1)).status_code == 200
    assert (
        admin_client.get(reverse("changelog-list")).context["library"]["items"][0][
            "status"
        ]
        == "discarded"
    )
    assert (
        post(admin_client, target, "restore", seen(target, 2) | {"snapshot": 1}).json()[
            "draftVersion"
        ]
        == 3
    )
    assert post(admin_client, target, "discard", seen(target, 3)).status_code == 200
    cutoff = timezone.now() - timedelta(days=31)
    ChangelogDraftSnapshot.objects.update(created=cutoff)
    assert (
        post(
            admin_client, target, "restore", seen(target, 4) | {"snapshot": 1}
        ).status_code
        == 400
    )
    ChangelogDraft.objects.update(modified=cutoff)
    assert admin_client.get(path(target, "history")).status_code == 404
    prune_page_drafts.call()
    prune_page_drafts.call()
    assert not ChangelogDraftSnapshot.objects.exists()
    assert not ChangelogDraft.objects.exists()


def test_directory_query_count_stays_flat(entry, admin_client, body):
    def count():
        with CaptureQueriesContext(connection) as sql:
            assert admin_client.get(reverse("changelog-list")).status_code == 200
        return len(sql)

    count()
    baseline = count()
    for i in range(8):
        row = ChangelogEntry.objects.create(title=str(i), date=entry.date)
        row.tags.add(*entry.tags.all())
        assert post(admin_client, row, "save", seen(row) | body).status_code == 200
    assert count() == baseline


def test_staff_mfa_csrf_and_flag(admin_client, admin_user, client, settings):
    secure = Client(enforce_csrf_checks=True)
    secure.force_login(admin_user)
    for action in api.actions:
        url = path(uuid4(), action)
        if action != "history":
            assert secure.post(url, HTTP_ACCEPT="application/json").status_code == 403
            assert admin_client.get(url).status_code == 405
        assert client.get(url).status_code == 302
        settings.ADMIN_REQUIRE_MFA = True
        assert admin_client.get(url).status_code == 302
        settings.ADMIN_REQUIRE_MFA = False
        settings.CHANGELOG_EDITOR_ENABLED = False
        assert (
            admin_client.get(url) if action == "history" else admin_client.post(url)
        ).status_code == 404
        settings.CHANGELOG_EDITOR_ENABLED = True


def test_invalid_payloads_leave_no_drafts(admin_client, body):
    draft_id = uuid4()
    data = seen(draft_id) | body
    details = body["details"]
    for extra in (
        {"title": "x" * 256},
        {"title": None},
        {"blocks": []},
        {"blocks": [{"type": "unknown"}]},
        {"details": None},
        {"details": details | {"date": "2026-02-30"}},
        {"details": details | {"tags": ["no"]}},
        {"details": details | {"tags": [str(uuid4())]}},
        {"details": details | {"tags": details["tags"] * 2}},
        {"details": details | {"flairs": [None, None]}},
        {"cover": {"src": "https://elsewhere.invalid/a.png", "alt": "Test"}},
        {"version": True},
        {"draftVersion": -1},
        {"proposal": {}},
    ):
        assert post(admin_client, draft_id, "save", data | extra).status_code == 400
    assert not ChangelogDraft.objects.exists()


def test_date_and_title_can_be_blank_until_publication(admin_client, body):
    draft_id = uuid4()
    data = (
        seen(draft_id) | body | {"title": "", "details": body["details"] | {"date": ""}}
    )
    assert post(admin_client, draft_id, "save", data).status_code == 200
    assert post(admin_client, draft_id, "publish", seen(draft_id, 1)).status_code == 400
    assert (
        post(
            admin_client, draft_id, "save", data | {"title": "Draft", "draftVersion": 1}
        ).status_code
        == 200
    )
    assert post(admin_client, draft_id, "publish", seen(draft_id, 2)).status_code == 400
    assert not ChangelogEntry.objects.exists()


def test_title_only_edit_preserves_legacy_html_and_history(entry, admin_client):
    entry.body = "<p><b>One</b>   <em>two</em></p>\n<p>Three</p>\n"
    entry.save()
    original = entry.body
    url = reverse("changelog-edit", args=[entry.pk])
    props = admin_client.get(url).context["editor"]
    assert not ChangelogRevision.objects.exists()
    data = {key: props[key] for key in ("blocks", "details", "version", "draftVersion")}
    assert (
        post(admin_client, entry, "save", data | {"title": "Revised"}).status_code
        == 200
    )
    assert post(admin_client, entry, "publish", seen(entry, 1)).status_code == 200
    entry.refresh_from_db()
    assert entry.body == original
    assert entry.title == "Revised"
    assert list(
        entry.cms_revisions.order_by("number").values_list("content", flat=True)
    ) == [original, original]


def test_tag_deleted_after_draft_save_prevents_publishing(body, admin_client):
    target = uuid4()
    assert post(admin_client, target, "save", seen(target) | body).status_code == 200
    ChangelogEntryTag.objects.get(pk=body["details"]["tags"][0]).delete()
    assert post(admin_client, target, "publish", seen(target, 1)).status_code == 400
    assert not ChangelogEntry.objects.exists()
    assert ChangelogDraft.objects.get().active


def test_authors_overwriting_one_another_checkpoint_first(
    entry, body, writer, admin_client
):
    reporter = writer()
    assert post(reporter, entry, "save", seen(entry) | body).status_code == 200
    assert (
        post(
            admin_client, entry, "save", seen(entry, 1) | body | {"title": "Correction"}
        ).status_code
        == 200
    )
    row = ChangelogDraftSnapshot.objects.get()
    assert row.version == 1 and row.title == body["title"]
    assert post(reporter, entry, "save", seen(entry, 1) | body).status_code == 409
    assert (
        post(reporter, entry, "restore", seen(entry, 2) | {"snapshot": 1}).status_code
        == 200
    )
    assert ChangelogDraft.objects.get().title == body["title"]
    assert ChangelogDraftSnapshot.objects.get(version=2).title == "Correction"


def test_failed_publish_rolls_back_all_writes(body, entry, admin_client, monkeypatch):
    def fail(**kwargs):
        raise RuntimeError("Revision unavailable")

    assert post(admin_client, entry, "save", seen(entry) | body).status_code == 200
    monkeypatch.setattr(ChangelogRevision.objects, "create", fail)
    with pytest.raises(RuntimeError, match="Revision unavailable"):
        post(admin_client, entry, "publish", seen(entry, 1))
    entry.refresh_from_db()
    assert entry.title == "Original title" and entry.tags.get().name == "N23"
    assert ChangelogDraft.objects.get().active
    assert not ChangelogRevision.objects.exists()


def race(*actions):
    ready = Barrier(len(actions))

    def run(action):
        try:
            ready.wait(timeout=10)
            return action()
        except Conflict:
            return None
        finally:
            connections.close_all()

    with ThreadPoolExecutor(len(actions)) as pool:
        return list(pool.map(run, actions))


@pytest.mark.django_db(transaction=True)
def test_identical_simultaneous_new_saves_share_a_receipt(
    admin_user, body, monkeypatch
):
    target = services.Target(draft_id=uuid4())
    initial = services.Version(documents.live_version(None), 0)
    ready = Barrier(2)
    original = ChangelogDraft.objects.get_or_create

    def wait_before_create(**kwargs):
        ready.wait(timeout=10)
        return original(**kwargs)

    monkeypatch.setattr(ChangelogDraft.objects, "get_or_create", wait_before_create)

    def save():
        return services.save(target, admin_user, initial, body).modified

    first, retry = race(save, save)
    assert first == retry == ChangelogDraft.objects.get().modified
    assert ChangelogDraft.objects.get().version == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("new", [False, True])
def test_competing_edits_and_duplicate_publication(new, entry, admin_user, body):
    target = (
        services.Target(draft_id=uuid4()) if new else services.Target(entry_id=entry.pk)
    )
    live = documents.live_version(None if new else entry)
    initial = services.Version(live, 0)
    edits = race(
        lambda: services.save(target, admin_user, initial, body),
        lambda: services.save(target, admin_user, initial, body | {"title": "Changed"}),
    )
    assert edits.count(None) == 1
    winner = ChangelogDraft.objects.get()
    assert winner.version == 1

    def publish():
        return services.publish(target, admin_user, services.Version(live, 1))

    first, retry = race(publish, publish)
    assert first == retry
    assert first.title == winner.title
    assert ChangelogRevision.objects.count() == (1 if new else 2)


@pytest.mark.django_db(transaction=True)
def test_writer_save_racing_publisher_never_publishes_unreviewed_changes(
    entry, admin_user, writer, body
):
    reporter = writer()
    author = reporter.get(reverse("changelog-list")).wsgi_request.user
    target = services.Target(entry_id=entry.pk)
    live = documents.live_version(entry)
    services.save(target, author, services.Version(live, 0), body)
    reviewed = services.Version(live, 1)
    updated, published = race(
        lambda: services.save(target, author, reviewed, body | {"title": "Unreviewed"}),
        lambda: services.publish(target, admin_user, reviewed),
    )
    assert bool(updated) != bool(published)
    entry.refresh_from_db()
    assert entry.title == (body["title"] if published else "Original title")
    draft = ChangelogDraft.objects.get()
    assert draft.active == bool(updated)
    if updated:
        assert draft.title == "Unreviewed"


def test_copy_only_published_version_as_fresh_draft(entry, admin_client, writer, body):
    editor = writer()
    assert post(admin_client, entry, "save", seen(entry) | body).status_code == 200
    library = editor.get(reverse("changelog-list")).context["library"]
    item = library["items"][0]
    assert library["csrfToken"] and item["copy"] and not item["admin"]
    admin_item = admin_client.get(reverse("changelog-list")).context["library"][
        "items"
    ][0]
    assert admin_item["admin"] == reverse(
        "admin:gyrinxsite_changelogentry_change", args=[entry.pk]
    )
    assert editor.get(item["copy"]).status_code == 405
    assert not ChangelogDraft.objects.filter(entry=None).exists()
    result = editor.post(item["copy"])
    draft = ChangelogDraft.objects.get(entry=None)
    assert result.url == reverse("changelog-draft-edit", args=[draft.pk])
    assert draft.active and draft.version == 1
    assert draft.title == entry.title and draft.content == entry.body
    assert draft.details == documents.entry_details(entry) | {
        "date": timezone.localdate().isoformat()
    }
    assert not draft.snapshots.exists()
    assert not ChangelogRevision.objects.exists()
    assert writer("other").get(result.url).status_code == 404
    assert ChangelogEntry.objects.count() == 1
    entry.archive()
    assert editor.post(item["copy"]).status_code == 404


def test_copy_rechecks_permissions_and_csrf(entry, writer):
    editor = writer()
    url = reverse("changelog-new", query={"copy": entry.pk})
    user = editor.get(reverse("changelog-list")).wsgi_request.user
    secured = Client(enforce_csrf_checks=True)
    secured.force_login(user)
    assert secured.post(url, HTTP_ACCEPT="application/json").status_code == 403
    user.user_permissions.remove(Permission.objects.get(codename="add_changelogdraft"))
    assert editor.post(url).status_code == 403
    assert not ChangelogDraft.objects.exists()

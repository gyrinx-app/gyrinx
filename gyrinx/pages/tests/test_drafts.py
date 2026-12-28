from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, Permission
from django.contrib.flatpages.models import FlatPage
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.db import connections
from django.utils import timezone

from gyrinx.pages import revisions
from gyrinx.pages.drafts import services as drafts
from gyrinx.pages.drafts.models import FlatPageDraft, FlatPageDraftSnapshot
from gyrinx.pages.drafts.services import Proposal, Target, Version
from gyrinx.pages.drafts.tasks import prune_page_drafts
from gyrinx.pages.models import (
    FlatPageDocument,
    FlatPageRevision,
    FlatPageVisibility,
)

pytestmark = pytest.mark.django_db

ORIGINAL = "<p>First</p>\n\n<p>Second</p>"
EDIT = [{"id": "intro", "type": "p", "children": [{"text": "Latest"}]}]


@pytest.fixture(autouse=True)
def enabled(settings):
    settings.FLATPAGE_EDITOR_ENABLED = True


@pytest.fixture
def page(site):
    page = FlatPage.objects.create(url="/guide/", title="Guide", content=ORIGINAL)
    page.sites.add(site)
    return page


@pytest.fixture
def author(user):
    user.is_staff = True
    user.save()
    user.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="page_drafts",
            codename__in=["change_flatpagedraft", "add_flatpagedraft"],
        )
    )
    return user


def version(target, user):
    page, draft = target.open(user, start=True)
    return Version(revisions.page_version(page), draft.version)


def save(target, user, title="Guide", **kwargs):
    kwargs.setdefault("version", version(target, user))
    kwargs.setdefault("blocks", EDIT)
    return drafts.save(target, user=user, title=title, **kwargs)


def test_legacy_draft_does_not_convert_or_publish(
    page, author, admin_user, client, django_capture_on_commit_callbacks
):
    target = Target(page_id=page.pk)
    original = revisions.load(page)
    with django_capture_on_commit_callbacks() as callbacks:
        draft = save(target, author, title="", blocks=original.blocks)
    assert not callbacks
    assert draft.content == ORIGINAL and draft.active
    assert not FlatPageDocument.objects.exists()
    assert not FlatPageRevision.objects.exists()
    page.refresh_from_db()
    assert (page.title, page.content) == ("Guide", ORIGINAL)
    assert b"First" in client.get(page.url).content
    with pytest.raises(ValidationError, match="title"):
        drafts.publish(target, user=admin_user, version=version(target, admin_user))
    draft = save(target, author, "Edited guide", blocks=original.blocks)
    reviewed = version(target, admin_user)
    with pytest.raises(PermissionDenied):
        drafts.publish(target, user=author, version=reviewed)
    with django_capture_on_commit_callbacks() as callbacks:
        published = drafts.publish(target, user=admin_user, version=reviewed)
        retry = drafts.publish(target, user=admin_user, version=reviewed)
    assert len(callbacks) == 1
    assert published.pk == retry.pk == page.pk
    assert published.title == "Edited guide" and published.content == ORIGINAL
    assert list(
        FlatPageRevision.objects.order_by("number").values_list("number", "title")
    ) == [(1, "Guide"), (2, "Edited guide")]
    draft.refresh_from_db()
    assert not draft.active and draft.blocks == [] and draft.content == ""
    with pytest.raises(revisions.Conflict):
        drafts.save(target, user=author, version=reviewed, title="Late", blocks=EDIT)


def test_new_draft_is_private_and_needs_no_path_or_title(
    site, author, admin_user, make_user
):
    target = Target(draft_id=uuid4())
    first = version(target, author)
    assert not FlatPageDraft.objects.exists()
    draft = save(
        target,
        author,
        "",
        blocks=[{"id": "p", "type": "p", "children": [{"text": ""}]}],
    )
    assert first.draft == 0
    assert not FlatPage.objects.exists()
    _, publisher_copy = target.open(admin_user)
    _, writer_copy = target.open(author)
    assert publisher_copy.pk == writer_copy.pk == draft.pk
    other = make_user("other", "password")
    other.is_staff = True
    other.save()
    other.user_permissions.add(*author.user_permissions.all())
    with pytest.raises(FlatPageDraft.DoesNotExist):
        target.open(other)
    with pytest.raises(revisions.Conflict):
        drafts.save(target, user=other, version=first, title="Overwrite", blocks=EDIT)
    with pytest.raises(ValidationError):
        drafts.publish(target, user=admin_user, version=version(target, admin_user))
    assert not FlatPage.objects.exists()


def test_first_publication_checks_latest_path_and_groups_then_replays(
    site, author, admin_user
):
    target = Target(draft_id=uuid4())
    save(target, author, proposal=Proposal("/intro/", "signed-in"))
    taken = FlatPage.objects.create(url="/intro/", title="Taken")
    taken.sites.add(site)
    with pytest.raises(ValidationError, match="already in use"):
        drafts.publish(target, user=admin_user, version=version(target, admin_user))
    group = Group.objects.create(name="Readers")
    proposal = Proposal("/new-guide/", "groups", [group.pk])
    with pytest.raises(PermissionDenied):
        save(target, author, proposal=proposal)
    draft = save(target, admin_user, proposal=proposal)
    group.delete()
    with pytest.raises(ValidationError, match="no longer exists"):
        drafts.publish(target, user=admin_user, version=version(target, admin_user))
    assert not FlatPage.objects.filter(url="/new-guide/").exists()
    assert draft.snapshots.count() == 1
    save(target, admin_user, proposal=Proposal("/new-guide/", "public"))
    reviewed = version(target, admin_user)
    published = drafts.publish(target, user=admin_user, version=reviewed)
    assert drafts.publish(target, user=admin_user, version=reviewed).pk == published.pk
    assert FlatPageRevision.objects.count() == 1
    assert FlatPage.objects.filter(url="/new-guide/").count() == 1
    assert not drafts.unpublished(admin_user).exists()
    assert published.content == "<p>Latest</p>"
    with pytest.raises(FlatPageDraft.DoesNotExist):
        target.open(author)


def test_body_only_save_cannot_acknowledge_a_different_audience(site, admin_user):
    target = Target(draft_id=uuid4())
    group = Group.objects.create(name="Editors")
    restricted = Proposal("/secret/", "groups", [group.pk])
    save(target, admin_user, proposal=restricted)
    before = version(target, admin_user)
    public = Proposal("/guide/", "public")
    latest = save(target, admin_user, "Updated", proposal=public, version=before)

    with pytest.raises(revisions.Conflict):
        save(target, admin_user, "Updated", version=before)
    with pytest.raises(revisions.Conflict):
        drafts.publish(target, user=admin_user, version=before)
    retry = save(target, admin_user, "Updated", proposal=public, version=before)
    assert retry.version == latest.version
    assert not FlatPage.objects.exists()


def test_restore_is_never_a_matching_autosave(site, admin_user):
    target = Target(draft_id=uuid4())
    first = save(target, admin_user, proposal=Proposal("/start/", "public"))
    drafts.discard(target, user=admin_user, version=version(target, admin_user))
    save(target, admin_user, "Revised", proposal=Proposal("/edit/", "signed-in"))
    before = version(target, admin_user)
    restored = drafts.restore(
        target, user=admin_user, version=before, snapshot=first.version
    )
    assert restored.audience == "public"
    with pytest.raises(revisions.Conflict):
        save(target, admin_user, first.title, version=before)
    assert not FlatPage.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_identical_first_saves_share_one_receipt(site, admin_user, monkeypatch):
    target = Target(draft_id=uuid4())
    initial = version(target, admin_user)
    barrier = Barrier(2)
    original_lock = drafts.Site.objects.select_for_update

    def wait_for_both_requests(*args, **kwargs):
        barrier.wait(timeout=10)
        return original_lock(*args, **kwargs)

    monkeypatch.setattr(
        drafts.Site.objects, "select_for_update", wait_for_both_requests
    )

    def submit(_):
        try:
            accepted = drafts.save(
                target, user=admin_user, version=initial, title="Guide", blocks=EDIT
            )
            return accepted.version, accepted.modified
        finally:
            connections.close_all()

    with ThreadPoolExecutor(2) as pool:
        first, retry = pool.map(submit, range(2))
    assert first == retry
    assert FlatPageDraft.objects.get().version == 1


def test_stale_commands_and_exact_retries(page, admin_user, author):
    target = Target(page_id=page.pk)
    old = version(target, author)
    draft = save(target, author)
    retry = drafts.save(target, user=author, version=old, title="Guide", blocks=EDIT)
    assert retry.version == 1
    with pytest.raises(revisions.Conflict):
        drafts.save(target, user=author, version=old, title="Stale", blocks=EDIT)
    with pytest.raises(revisions.Conflict):
        drafts.save(target, user=admin_user, version=old, title="Guide", blocks=EDIT)
    reviewed = version(target, admin_user)
    save(target, author, "More changes")
    for command in (drafts.discard, drafts.publish, drafts.restore):
        with pytest.raises(revisions.Conflict):
            command(target, user=admin_user, version=reviewed)
    draft.refresh_from_db()
    assert draft.title == "More changes" and draft.version == 2
    assert not FlatPageRevision.objects.exists()


def test_stale_live_page_requires_explicit_review_and_checks_again(
    page, admin_user, author
):
    target = Target(page_id=page.pk)
    save(target, author)
    before = version(target, admin_user)
    page.registration_required = True
    page.save()
    latest = version(target, admin_user)
    assert latest.live != before.live
    for stale in (before, latest):
        with pytest.raises(revisions.Conflict):
            drafts.publish(target, user=admin_user, version=stale)
    with pytest.raises(PermissionDenied):
        drafts.accept_live_change(target, user=author, version=latest)
    page.title = "Updated in admin"
    page.save()
    with pytest.raises(revisions.Conflict):
        drafts.accept_live_change(target, user=admin_user, version=latest)
    drafts.accept_live_change(
        target, user=admin_user, version=version(target, admin_user)
    )
    published = drafts.publish(
        target, user=admin_user, version=version(target, admin_user)
    )
    assert published.registration_required
    assert FlatPageRevision.objects.get(number=1).title == "Updated in admin"


def test_group_and_site_access_are_checked_on_every_write(page, admin_user, settings):
    target = Target(page_id=page.pk)
    save(target, admin_user)
    seen = version(target, admin_user)
    rule = FlatPageVisibility.objects.create(page=page)
    with pytest.raises(FlatPage.DoesNotExist):
        target.open(admin_user)
    for command in (drafts.publish, drafts.restore, drafts.discard):
        with pytest.raises(PermissionDenied):
            command(target, user=admin_user, version=seen)
    rule.delete()
    page.sites.clear()
    with pytest.raises(PermissionDenied):
        drafts.save(target, user=admin_user, version=seen, title="Late", blocks=EDIT)
    settings.FLATPAGE_EDITOR_ENABLED = False
    with pytest.raises(PermissionDenied):
        drafts.publish(target, user=admin_user, version=seen)


def test_checkpoints_record_interval_handoff_and_restore_without_publication(
    page, author, admin_user
):
    target = Target(page_id=page.pk)
    draft = save(target, author, "First")
    save(target, author, "Second")
    assert not drafts.history(draft).exists()
    FlatPageDraft.objects.update(checkpoint_at=timezone.now() - timedelta(minutes=16))
    save(target, author, "Third")
    save(target, admin_user, "Fourth")
    assert list(drafts.history(draft).values_list("title", flat=True)) == [
        "Third",
        "Second",
    ]
    restored = drafts.restore(
        target, user=admin_user, version=version(target, admin_user), snapshot=2
    )
    assert restored.title == "Second"
    assert drafts.history(draft)[0].title == "Fourth"
    assert not FlatPageRevision.objects.exists()
    drafts.publish(target, user=admin_user, version=version(target, admin_user))
    seen = version(target, author)
    original = drafts.restore(target, user=author, version=seen, revision=1)
    assert original.content == ORIGINAL and original.active
    page.refresh_from_db()
    assert page.title == "Second" and page.content == "<p>Latest</p>"
    assert FlatPageRevision.objects.count() == 2
    drafts.publish(target, user=admin_user, version=version(target, admin_user))
    assert FlatPageRevision.objects.get(number=3).content == ORIGINAL


def test_discard_and_recover_new_draft_preserves_proposal(site, admin_user):
    target = Target(draft_id=uuid4())
    draft = save(target, admin_user, "Plans", proposal=Proposal("/plans/", "signed-in"))
    before = version(target, admin_user)
    drafts.discard(target, user=admin_user, version=before)
    draft.refresh_from_db()
    assert not draft.active
    with pytest.raises(revisions.Conflict):
        drafts.save(target, user=admin_user, version=before, title="Stale", blocks=EDIT)
    restored = drafts.restore(
        target, user=admin_user, version=version(target, admin_user), snapshot=1
    )
    assert restored.active and restored.title == "Plans"
    assert restored.path == "/plans/" and restored.audience == "signed-in"
    assert not FlatPage.objects.exists()


def test_retention_only_prunes_old_history_and_abandoned_new_drafts(page, admin_user):
    existing = Target(page_id=page.pk)
    discarded = Target(draft_id=uuid4())
    active = Target(draft_id=uuid4())
    recent = Target(draft_id=uuid4())
    for target in (existing, discarded, active):
        save(target, admin_user)
        drafts.discard(target, user=admin_user, version=version(target, admin_user))
    save(active, admin_user, "Keep")
    old = timezone.now() - timedelta(days=31)
    FlatPageDraft.objects.update(modified=old)
    FlatPageDraftSnapshot.objects.update(created=old)
    save(recent, admin_user)
    drafts.discard(recent, user=admin_user, version=version(recent, admin_user))
    with pytest.raises(ValidationError):
        drafts.restore(
            existing, user=admin_user, version=version(existing, admin_user), snapshot=1
        )
    prune_page_drafts.call()
    prune_page_drafts.call()
    assert FlatPageDraftSnapshot.objects.get().draft_id == recent.draft_id
    assert FlatPageDraft.objects.get(page=page).version == 2
    assert FlatPageDraft.objects.get(pk=active.draft_id).title == "Keep"
    assert not FlatPageDraft.objects.filter(pk=discarded.draft_id).exists()


def test_draft_cannot_forge_or_drop_protected_sections(page, author, admin_user):
    page.content = "<div class='legacy'>Preserve me</div>"
    page.save()
    target = Target(page_id=page.pk)
    initial = revisions.load(page)
    with pytest.raises(ValidationError):
        save(target, author)
    draft = save(target, author, blocks=initial.blocks + EDIT)
    assert draft.content.startswith(page.content)
    with pytest.raises(ValidationError):
        save(target, author, blocks=[{**initial.blocks[0], "ref": "fake"}])
    published = drafts.publish(
        target, user=admin_user, version=version(target, admin_user)
    )
    assert published.content == page.content + "\n<p>Latest</p>"


def test_failed_publish_retains_working_copy(page, admin_user, monkeypatch):
    target = Target(page_id=page.pk)
    draft = save(target, admin_user)

    def fail(*args, **kwargs):
        raise RuntimeError("write aborted")

    monkeypatch.setattr(FlatPageDraft, "save", fail)
    with pytest.raises(RuntimeError):
        drafts.publish(target, user=admin_user, version=version(target, admin_user))
    page.refresh_from_db()
    draft.refresh_from_db()
    assert draft.active and page.content == ORIGINAL
    assert not FlatPageDocument.objects.exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("new", [False, True])
def test_two_simultaneous_first_edits_and_duplicate_publication(new, page, admin_user):
    target = Target(draft_id=uuid4()) if new else Target(page_id=page.pk)
    proposal = Proposal("/new/", "public") if new else Proposal()
    barrier = Barrier(2)
    original = version(target, admin_user)

    def compete(title):
        try:
            barrier.wait(timeout=10)
            drafts.save(
                target,
                user=admin_user,
                version=original,
                title=title,
                blocks=EDIT,
                proposal=proposal,
            )
            return True
        except revisions.Conflict:
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(compete, ["First", "Second"])) == [False, True]
    assert FlatPageDraft.objects.count() == 1
    reviewed = version(target, admin_user)

    def publish(_):
        try:
            barrier.wait(timeout=10)
            return drafts.publish(target, user=admin_user, version=reviewed).pk
        finally:
            connections.close_all()

    with ThreadPoolExecutor(2) as pool:
        assert len(set(pool.map(publish, range(2)))) == 1
    assert FlatPageRevision.objects.count() == (1 if new else 2)


def test_writer_can_continue_after_a_publisher_selects_groups(site, author, admin_user):
    target = Target(draft_id=uuid4())
    save(target, author)
    group = Group.objects.create(name="Members")
    save(target, admin_user, proposal=Proposal("/members/", "groups", [group.pk]))
    edited = save(target, author, "Updated copy")
    assert edited.audience == "groups" and edited.group_ids == [group.pk]
    drafts.discard(target, user=author, version=version(target, author))
    recovered = drafts.restore(
        target, user=author, version=version(target, author), snapshot=edited.version
    )
    assert recovered.audience == "groups" and recovered.group_ids == [group.pk]
    with pytest.raises(PermissionDenied):
        drafts.publish(target, user=author, version=version(target, author))
    published = drafts.publish(
        target, user=admin_user, version=version(target, admin_user)
    )
    assert FlatPageVisibility.objects.get(page=published).groups.get() == group


def test_save_cost_does_not_grow_with_history(
    page, admin_user, django_assert_num_queries
):
    target = Target(page_id=page.pk)
    draft = save(target, admin_user)
    for count in (0, 20):
        FlatPageDraftSnapshot.objects.bulk_create(
            FlatPageDraftSnapshot(draft=draft, version=i, saved_at=draft.modified)
            for i in range(1, count + 1)
        )
        FlatPageDraft.objects.filter(pk=draft.pk).update(version=count + 1)
        assert drafts.history(draft).count() == count
        seen = version(target, admin_user)
        with django_assert_num_queries(9):
            drafts.save(
                target,
                user=admin_user,
                version=seen,
                title=f"Edit {count}",
                blocks=EDIT,
            )


def test_content_export_leaves_out_drafts_and_recovery_copies(page, admin_user):
    target = Target(page_id=page.pk)
    save(target, admin_user, "Private checkpoint")
    drafts.discard(target, user=admin_user, version=version(target, admin_user))
    save(target, admin_user, "Unpublished changes")
    output = StringIO()
    call_command("dumpdata", "pages", "flatpages", stdout=output)
    assert "Guide" in output.getvalue()
    assert "Private checkpoint" not in output.getvalue()
    assert "Unpublished changes" not in output.getvalue()
    assert "page_drafts." not in output.getvalue()

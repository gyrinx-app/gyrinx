from django.tasks import task
from django.utils import timezone

from gyrinx.pages.drafts.models import (
    DRAFT_RETENTION,
    FlatPageDraft,
    FlatPageDraftSnapshot,
)
from gyrinx.tasks import TaskRoute


@task
def prune_page_drafts():
    """Expire recovery copies. Keep live-page counters to reject stale editors."""
    cutoff = timezone.now() - DRAFT_RETENTION
    FlatPageDraftSnapshot.objects.filter(created__lt=cutoff).delete()
    FlatPageDraft.objects.filter(page=None, active=False, modified__lt=cutoff).delete()


task_routes = [
    TaskRoute(prune_page_drafts, schedule="37 3 * * *"),
]

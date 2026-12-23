"""N26 boundary for recording and reading player creation activity."""

from gyrinx.accounts.creation_counts import record_creation, register_creation_source
from n26.core.models import LedgerEvent


def record_founding(actor, gang):
    record_creation(actor, "gangs_n26", gang.pk.to_uuid())


def record_fighter(actor, miniature, profile):
    if profile.profile_type.name == "Fighter":
        record_creation(actor, "fighters_n26", miniature.pk.to_uuid())


def historical_creations():
    # Bulk copies open with CLONED assignment events. A player copying a
    # single fighter additionally gets one standalone event for the primary.
    events = LedgerEvent.objects.filter(actor__isnull=False).order_by()
    openings = events.filter(
        kind__in=[LedgerEvent.Kind.ADDED, LedgerEvent.Kind.PURCHASED],
        action_record__isnull=True,
        assignment__caused_by__isnull=True,
    )
    gangs = openings.filter(assignment__founded__isnull=False)
    for actor, pk in gangs.values_list("actor_id", "gang_id").iterator():
        yield actor, "gangs_n26", pk.to_uuid()
    hires = openings.filter(
        assignment__member__isnull=False,
        assignment__profile__profile_type__name="Fighter",
    )
    for actor, pk in hires.values_list("actor_id", "assignment__member__pk").iterator():
        yield actor, "fighters_n26", pk.to_uuid()
    copies = events.filter(
        kind=LedgerEvent.Kind.CLONED,
        miniature__membership__profile__profile_type__name="Fighter",
    )
    for actor, pk in copies.values_list("actor_id", "miniature_id").iterator():
        yield actor, "fighters_n26", pk.to_uuid()


register_creation_source(historical_creations)

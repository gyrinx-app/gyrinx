"""Read editor values and versions together from the existing edit journal."""

from dataclasses import dataclass

from django.db.models import Count, Subquery
from django.db.models.functions import Coalesce

from n26.core.models import Gang, LedgerEvent, Miniature

_EDIT_KINDS = {
    "notes": (LedgerEvent.Kind.NOTED,),
    "lore": (LedgerEvent.Kind.LORE_EDITED,),
    "picture": (LedgerEvent.Kind.IMAGE_SET, LedgerEvent.Kind.IMAGE_CLEARED),
}


@dataclass(frozen=True)
class EditSnapshot:
    subject: Gang | Miniature
    revisions: dict[str, str]


def edit_snapshot(gang, *, miniature=None):
    """Read the saved values and their per-field journal versions in one statement."""
    subject = miniature if miniature is not None else gang
    events = LedgerEvent.objects.filter(
        gang_id=gang.pk, miniature_id=miniature.pk if miniature is not None else None
    )
    # Counting append-only events distinguishes A→B→A without relying on clock
    # ordering. Each edit field advances only its own version.
    versions = {
        f"_edit_{field}": Coalesce(
            Subquery(
                events.filter(kind__in=kinds)
                .order_by()
                .values("gang_id")
                .annotate(total=Count("pk"))
                .values("total")
            ),
            0,
        )
        for field, kinds in _EDIT_KINDS.items()
    }
    saved = (
        type(subject)
        ._base_manager.only("notes", "lore", "image")
        .annotate(**versions)
        .get(pk=subject.pk)
    )
    return EditSnapshot(
        saved, {field: str(getattr(saved, f"_edit_{field}")) for field in _EDIT_KINDS}
    )

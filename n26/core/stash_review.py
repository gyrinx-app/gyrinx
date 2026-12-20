"""What leaves the stash and where an owner can move it."""

from dataclasses import dataclass

from django.db.models import Prefetch, Q, prefetch_related_objects

from n26.core.card import hydrate_rows
from n26.core.gang_sheet_changes import SheetChanged, review_signature
from n26.core.models import Assignment, Miniature
from n26.core.operations import (
    FieldRefusal,
    detachable_children,
    refund_of,
    trade_points_in,
)
from n26.core.owned import is_built_in_profile, is_possession, thing_key
from n26.core.status import Status, label_for
from n26.core.tier_choices import augmentation_bound_items
from n26.library.models import marked_name

ACTIONS = ("sell", "reassign", "refund", "remove")
CHANGED = "The stash or the available destinations have changed. Review the roster before trying again."


def _load_contents(item):
    """Batch both kinds of dependent at each depth for the existing pricing rules.

    A grant can be both a child and a consequence. Follow the same paths as
    subtree(), including archived intermediates that still have live grants.
    """
    rows = Assignment.objects.select_related("ledger_entry").order_by("pk")
    pending = [item]
    seen = {item.pk}
    while pending:
        prefetch_related_objects(
            pending,
            Prefetch("children", queryset=rows),
            Prefetch("caused", queryset=rows),
        )
        children = {}
        for row in pending:
            for child in (*row.children.all(), *row.caused.all()):
                if child.pk not in seen:
                    children.setdefault(child.pk, child)
        pending = list(children.values())
        seen.update(children)
    contents, _ = refund_of(item)
    hydrate_rows(contents)
    return contents


@dataclass(frozen=True)
class Destination:
    pk: str
    label: str
    status: str
    dead: bool

    @property
    def name(self):
        return f"{self.label} · {self.status}" if self.status else self.label


def _destinations(gang, item, parts):
    if item.weapon_accessory_id:
        weapons = (
            Assignment.objects.filter(
                gang_root=gang, archived=False, weapon__isnull=False
            )
            .filter(
                Q(stash_root__gang=gang)
                | Q(
                    miniature_root__membership__gang=gang,
                    miniature_root__membership__archived=False,
                )
            )
            .exclude(pk__in=[row.pk for row in parts])
            .select_related(
                "weapon", "miniature_root__membership__profile__profile_type"
            )
            .order_by("miniature_root__name", "weapon__name", "pk")
        )
        for weapon in weapons:
            bearer = weapon.miniature_root
            label = f"{marked_name(weapon.assignable)} ({bearer.name if bearer else 'stash'})"
            yield weapon, label, bearer
    else:
        models = (
            Miniature.objects.filter(membership__gang=gang, membership__archived=False)
            .select_related("membership__profile__profile_type")
            .order_by("name", "pk")
        )
        for model in models:
            yield model, model.name, model


@dataclass(frozen=True)
class StashReview:
    revision: str
    rating: int
    attached: tuple[str, ...]
    destination: str
    choices: tuple[Destination, ...]
    sell_options: bool

    def validate(self, data):
        if data.get("revision") != self.revision:
            raise SheetChanged(CHANGED)
        if self.destination:
            weapon = self.destination == "weapon"
            field = "weapon" if weapon else "miniature"
            if data.get("to") != self.destination or data.get(field) not in {
                choice.pk for choice in self.choices
            }:
                raise FieldRefusal(
                    field, "Choose a weapon." if weapon else "Choose a model."
                )
        if self.sell_options and data.get("accessories") not in {"stash", "sell"}:
            raise FieldRefusal("accessories", "Choose whether to keep the accessories.")


def review_for(gang, item, action):
    """Bind approval to this copy, its entire price and eligible recipients."""
    if (
        action not in ACTIONS
        or item is None
        or not item.stash_id
        or item.gang_root_id != gang.pk
        or item.stash_root_id != item.stash_id
        or item.archived
        or not is_possession(item.assignable)
        or is_built_in_profile(item)
    ):
        raise SheetChanged(CHANGED)
    parts = _load_contents(item)
    if action == "reassign" and item.pk in augmentation_bound_items(parts):
        raise SheetChanged(CHANGED)
    if action == "refund" and gang.credits_unlimited and not trade_points_in(parts):
        raise SheetChanged(CHANGED)
    contents = []
    attached = []
    for row in sorted(parts, key=lambda row: row.pk):
        entry = getattr(row, "ledger_entry", None)
        thing = row.assignable
        contents.append(
            (
                row.pk,
                row.parent_id,
                row.caused_by_id,
                thing_key(thing),
                str(thing),
                row.rating,
                entry.paid if entry else 0,
                entry.trade_points if entry else 0,
                entry.activity_id if entry else None,
                entry.spent_by_id if entry else None,
            )
        )
        if row.pk != item.pk and is_possession(thing) and not is_built_in_profile(row):
            attached.append(marked_name(thing))
    choices = []
    recipients = []
    destination = ""
    if action == "reassign":
        destination = "weapon" if item.weapon_accessory_id else "model"
        for target, label, bearer in _destinations(gang, item, parts):
            status = ""
            if bearer and bearer.status != Status.ACTIVE:
                vehicle = bearer.membership.profile.profile_type.name == "Vehicle"
                status = label_for(bearer.status, vehicle)
            dead = bool(bearer and bearer.status == Status.DEAD)
            choices.append(Destination(str(target.pk), label, status, dead))
            recipients.append(
                (
                    target.pk,
                    label,
                    status,
                    bearer and bearer.pk,
                    bearer and bearer.status_revision,
                )
            )
    return StashReview(
        revision=review_signature(
            gang, "stash", action, item.pk, gang.credits_unlimited, contents, recipients
        ),
        rating=sum(row.rating for row in parts),
        attached=tuple(attached),
        destination=destination,
        choices=tuple(choices),
        sell_options=action == "sell" and bool(detachable_children(item)),
    )

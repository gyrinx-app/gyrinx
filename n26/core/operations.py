"""Atomic writes to player data and its journal.

Each operation groups related changes in one transaction. On exit, it
recomputes affected model ratings and the gang's rating and credits from
the ledger. ``n26.core.reconcile`` checks those cached totals independently.

Renames, notes and characteristic overrides also use operations so the
journal records who changed them. Device preferences, including print
configurations and display sets, use ordinary saves.

Use it as a context manager::

    with operation(gang, actor=player) as op:
        yolanda = op.hire(hunt_champion, "Yolanda", paid=130)
        op.give_weapon(yolanda, combat_shotgun, paid=60)
"""

from collections.abc import Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q, Sum
from ulid import ULID

from n26.core.builtins import ReconcileOutcome
from n26.core.models import (
    ActionRecord,
    Activity,
    Assignment,
    Campaign,
    CampaignAsset,
    CampaignMembership,
    EquipReceipt,
    Gang,
    HireReceipt,
    LedgerEntry,
    LedgerEvent,
    Miniature,
    ModelChoiceReceipt,
    PostBattleRevision,
    ProfileRole,
    Reason,
    Stash,
)
from n26.library.models import (
    Action,
    Assignable,
    CollectionEntry,
    DefaultAssignment,
    DefaultAssignmentSet,
    GangType,
    OffersChoice,
    Pickable,
    Profile,
    Slot,
    Weapon,
    WeaponProfile,
)

# Both modules import Refusal from this module.
if TYPE_CHECKING:
    from n26.core.cycle_context import CycleContext
    from n26.core.trading import Visitor
from n26.core.status import Status
from n26.errors import UserFacingError

#: Minimum proceeds for a sale with a non-negative rating.
MINIMUM_PROCEEDS = 5


@dataclass(frozen=True)
class HireRole:
    """A choice fixed by the recruitment source for this membership."""

    slot: Slot
    pick: Pickable

    def resolve(self, actor):
        from n26.library.staged import sees_staged

        # Ordinary choices permit off-list picks. A source must name a
        # specific, non-dismissible role from the configured list.
        include_staged = sees_staged(actor)
        slots = Slot.objects.select_related("picklist").filter(
            pk=self.slot.pk,
            archived=False,
            pack__archived=False,
            picklist__archived=False,
            picklist__pack__archived=False,
            hidden=True,
            allow_dismissal=False,
            follows_status=False,
            mode=Slot.Mode.STANDARD,
            assigned_to=Slot.WillBeAssignedTo.BEARER,
            min_picks=1,
            max_picks=1,
        )
        if not include_staged:
            slots = slots.filter(staged=False, picklist__staged=False)
        slot = slots.first()
        if slot is None or slot.picklist.slot_type_id != slot.slot_type_id:
            raise ValueError("Invalid recruitment role.")
        member = (
            slot.picklist.available_members(include_staged=include_staged)
            .filter(
                pickable_id=self.pick.pk,
                pickable__slot_type_id=slot.slot_type_id,
                pickable__record_only=False,
            )
            .first()
        )
        if member is None:
            raise ValueError("Invalid recruitment role.")
        return HireRole(slot, member.pickable)


@dataclass(frozen=True)
class _CloneResult:
    """Destination assignments and models made from a clone plan."""

    primary: Miniature | None
    assignments: dict[object, Assignment]
    miniatures: dict[object, Miniature]


def proceeds_for(rating: int) -> int:
    """Return sale proceeds calculated from rating.

    Non-negative ratings return half, rounded up, with a minimum of
    :data:`MINIMUM_PROCEEDS`. Negative ratings return zero, preventing repeated
    sales of negative-rating upgrades from generating credits.
    """
    if rating < 0:
        return 0
    return max(MINIMUM_PROCEEDS, -(-rating // 2))


def sale_of(
    assignment: Assignment, keeping: Iterable[Assignment] = ()
) -> tuple[list[Assignment], int, int]:
    """Return live assignments to sell, their total rating, and the proceeds.

    Confirmation pages and settlement share this calculation. ``keeping``
    excludes each retained child's subtree, which can be moved into the stash.
    """
    kept = {row.pk for child in keeping for row in [child, *subtree(child)]}
    rows = [
        row
        for row in [assignment, *subtree(assignment)]
        if not row.archived and row.pk not in kept
    ]
    rating = sum(row.rating for row in rows)
    return rows, rating, proceeds_for(rating)


def detachable_children(assignment: Assignment) -> list[Assignment]:
    """Return live children that can be kept when selling their parent.

    Weapon profiles and equipment granted by the parent cannot be detached.
    See :func:`n26.core.owned.can_unbolt`.
    """
    from n26.core.owned import can_unbolt

    return [
        child
        for child in assignment.children.all()
        if not child.archived and can_unbolt(child)
    ]


def refund_of(assignment: Assignment) -> tuple[list[Assignment], int]:
    """Return live assignments in the subtree and their total paid credits.

    Confirmation pages and settlement share this calculation. Trade Points
    are calculated separately by :func:`trade_points_refund_of`; a purchase
    may have spent both currencies.
    """
    rows = [row for row in [assignment, *subtree(assignment)] if not row.archived]
    paid = sum(
        entry.paid
        for row in rows
        if (entry := getattr(row, "ledger_entry", None)) is not None
    )
    return rows, paid


def option_grants(
    carrier: Assignment, default_set: DefaultAssignmentSet
) -> list[Assignment]:
    """Find live assignments materialised by a selected set for this carrier.

    Provenance includes archived set members, whose surviving copies must
    still leave when the option is removed. Ammunition without provenance
    uses :func:`_ammo_rows_without_provenance`.
    """
    from n26.core.builtins import copies_of_set

    tagged = list(copies_of_set(default_set, carrier))
    rows = [copy for copy in tagged if not copy.archived]
    rows.extend(_ammo_rows_without_provenance(carrier, default_set, tagged))
    return rows


def _ammo_rows_without_provenance(carrier, default_set, tagged):
    """Find ammunition grants whose assignments have no recorded provenance.

    Granted profiles share the representation of free weapon profiles. Match
    the newest live copies caused by a weapon on the same host, up to the
    set's remaining required quantity. Other assignable kinds require provenance.

    Tagged copies, including archived copies, count towards that quantity so
    removing an earlier grant cannot cause an unrelated copy to be removed.
    Only live set members can require additional matches.
    """
    from n26.core.models import Reason

    wanted = {}
    for member in default_set.members.filter(archived=False):
        if member.weapon_profile_id is not None:
            wanted[member.weapon_profile_id] = (
                wanted.get(member.weapon_profile_id, 0) + 1
            )
    for copy in tagged:
        if copy.weapon_profile_id in wanted:
            wanted[copy.weapon_profile_id] -= 1

    needed = {profile_id: count for profile_id, count in wanted.items() if count > 0}
    if not needed:
        return []
    matches = Assignment.objects.filter(
        weapon_profile_id__in=needed,
        archived=False,
        materialised_from__isnull=True,
        ledger_entry__reason=Reason.DEFAULT,
        gang_root=carrier.gang_root,
        miniature_root=carrier.miniature_root,
        # Granted ammo is caused by its gun, not by the carrier.
        caused_by__isnull=False,
    ).order_by("-pk")
    by_profile = {profile_id: [] for profile_id in needed}
    for row in matches:
        if needed[row.weapon_profile_id] > 0:
            by_profile[row.weapon_profile_id].append(row)
            needed[row.weapon_profile_id] -= 1
    return [row for profile_id in by_profile for row in by_profile[profile_id]]


def option_refunds(
    carrier: Assignment, default_sets: Iterable[DefaultAssignmentSet]
) -> dict[object, tuple[Assignment, ...]]:
    """Refundable assignments under each held option's grants.

    Departing options may share descendants. Keep their identities so a
    preview can count each refunded assignment once, as settlement does.
    """
    roots = {
        default_set.pk: {row.pk for row in option_grants(carrier, default_set)}
        for default_set in default_sets
    }
    frontier = set().union(*roots.values()) if roots else set()
    rows = {
        row.pk: row
        for row in Assignment.objects.filter(pk__in=frontier).select_related(
            "ledger_entry"
        )
    }
    children = {}
    # Batch each depth of the refund graph, rather than querying each grant.
    # Archived intermediates may still have live descendants to refund.
    while frontier:
        found = list(
            Assignment.objects.filter(
                Q(parent_id__in=frontier) | Q(caused_by_id__in=frontier)
            ).select_related("ledger_entry")
        )
        for row in found:
            for parent in (row.parent_id, row.caused_by_id):
                if parent is not None:
                    children.setdefault(parent, set()).add(row.pk)
        frontier = {row.pk for row in found if row.pk not in rows}
        rows.update((row.pk, row) for row in found)
    refunds = {}
    for key, granted in roots.items():
        pending = list(granted)
        seen = set()
        while pending:
            pk = pending.pop()
            if pk in seen:
                continue
            seen.add(pk)
            pending.extend(children.get(pk, ()))
        refunds[key] = tuple(
            rows[pk] for pk in seen if pk in rows and not rows[pk].archived
        )
    return refunds


def trade_points_in(assignments: Iterable[Assignment]) -> int:
    """Sum Trade Points paid for these assignments.

    Accepts the assignments from :func:`refund_of` so a confirmation needing
    both currencies traverses the subtree once.
    """
    return sum(
        entry.trade_points
        for assignment in assignments
        if (entry := getattr(assignment, "ledger_entry", None)) is not None
    )


def trade_points_refund_of(assignment: Assignment) -> int:
    """Return the Trade Points refundable from this assignment's live subtree.

    These points return to the purchase's original allowance. Gangs without
    a credit budget use this total when deciding whether to offer a refund.
    """
    return trade_points_in(refund_of(assignment)[0])


def trade_points_carried_by(miniature: Miniature) -> int:
    """Sum Trade Points paid for all live assignments on this model.

    Includes the hire and equipment in one query, for refund availability checks.
    """
    from django.db.models import Sum

    total = Assignment.objects.filter(
        miniature_root=miniature, archived=False
    ).aggregate(total=Sum("ledger_entry__trade_points"))["total"]
    # Sum of an integer column is an int, or None when no row matches.
    return total if isinstance(total, int) else 0


class Refusal(UserFacingError):
    """A player action cannot be completed; ``public_message`` explains why.

    Raising inside an operation rolls back its transaction. Views display the
    message and redirect. Content defects and caller mistakes must propagate
    as ordinary exceptions so their tracebacks remain available.
    """


class FieldRefusal(Refusal):
    """A refused action the player can correct by editing one field."""

    def __init__(self, field, public_message):
        self.field = field
        super().__init__(public_message)


class LibraryError(Exception):
    """Content requires an operation that cannot be performed.

    This exception rolls back the operation and retains its traceback.
    Views must not present it as a player validation error.
    """


class NotEnoughCredits(Refusal):
    """Settlement would leave a gang with a credit budget below zero.

    Raised at the operation boundary so assignments, payments and events all
    roll back together. Raising or clearing the budget permits the expenditure.
    """

    def __init__(self, gang: Gang, shortfall: int) -> None:
        self.gang = gang
        self.shortfall = shortfall
        super().__init__(
            f"Not enough credits: this spend leaves {gang.name} {shortfall}¢ "
            f"short of their {gang.starting_credits}¢ budget."
        )


class AlreadyInACampaign(Refusal):
    """Joining would give the gang two open campaign memberships.

    A single active membership determines which campaign receives gang events.
    """

    def __init__(self, gang: Gang, campaign: Campaign) -> None:
        self.gang = gang
        self.campaign = campaign
        super().__init__(
            f"{gang.name} is already playing {campaign.name}. "
            "A gang plays one campaign at a time — leave that one first."
        )


class NotOnOffer(Refusal):
    """The selected assignable's kind cannot resolve the offered choice.

    Choices resolve only when the selected kind matches the offer. See
    ``n26.core.browse.offered_by`` for the choices presented by the picker.
    """

    def __init__(
        self,
        anchor: Assignment | CampaignAsset,
        chosen: Assignable,
        message: str = "",
    ) -> None:
        self.anchor = anchor
        self.chosen = chosen
        if not message:
            offered_by = anchor.assignable if isinstance(anchor, Assignment) else anchor
            message = (
                f"{offered_by} does not offer a choice of "
                f"{type(chosen)._meta.verbose_name}."
            )
        super().__init__(message)


#: Distinguish an unqueried campaign from a cached absence of membership.
_UNASKED = object()

#: Distinguish manually entered rolls from generated rolls in the journal.
ROLL_ENTERED = "Manual roll."

#: Also recognise this stored note as a manually entered roll.
ROLL_ENTERED_BEFORE = "Rolled at the table and entered here."

#: Identify status changes caused by Clean House in the history.
CLEAN_HOUSE = "Clean House"


def _fit_note(note):
    from django.db import models

    if not isinstance(note, str):
        return note
    field = LedgerEvent._meta.get_field("note")
    assert isinstance(field, models.CharField)
    assert field.max_length is not None
    limit = field.max_length
    if len(note) <= limit:
        return note
    if limit < 1:
        return ""
    return note[: limit - 1] + "…"


def _movement_note(moved, reason):
    """Combine a counter movement and reason within the event note limit.

    Truncate the reason first so the recorded numeric movement remains intact.
    """
    from django.db import models

    from n26.core.models import LedgerEvent

    if not reason:
        return moved
    note = LedgerEvent._meta.get_field("note")
    assert isinstance(note, models.CharField)
    assert note.max_length is not None
    room = note.max_length - len(moved) - len(": ")
    if len(reason) > room:
        reason = reason[: max(0, room - 1)] + "…"
    return f"{moved}: {reason}"


class Operation:
    """Track changed miniatures for recomputation at settlement."""

    #: Bound recursive model grants to reject cyclic content.
    MAX_STORED_EFFECT_DEPTH = 3

    def __init__(
        self,
        gang,
        actor=None,
        batch=None,
        post_battle_revision=None,
        cycle_context=None,
    ):
        self.gang = gang
        self.actor = actor
        # Share the batch across participating gangs so their events can
        # be grouped as one operation in history.
        self.batch = batch or uuid4()
        self.post_battle_revision = post_battle_revision
        self.post_battle_occurrence = None
        self.cycle_context = cycle_context
        self._miniatures = {}
        self._card_status_changes = []
        self._departures = set()
        self.delegation_injury = None
        self.forming_alliance = None
        self._retired_members = set()
        self._removed_picks = set()
        self._event_models = set()
        self._effect_depth = 0
        self._campaign = _UNASKED
        #: Created assignment IDs, as strings. ``n26.core.arrivals`` uses
        #: these anchors to find choices introduced by this operation.
        self.written = set()

    def touched(self, miniature: Miniature | None) -> None:
        if miniature is not None:
            self._miniatures[miniature.pk] = miniature

    @cached_property
    def _departed_memberships(self):
        return set(
            Miniature.objects.filter(
                membership__gang=self.gang,
                membership__archived=False,
                status=Status.LEFT,
            )
            .exclude(pk__in=self._retired_members)
            .values_list("membership_id", flat=True)
        )

    @cached_property
    def _xp_restricted(self):
        from n26.core.hire_policy import xp_restricted_ids

        return xp_restricted_ids(self.gang)

    def require_equipment_change(self, *fighter_ids):
        """Check both bearers before a voluntary transfer or purchase."""
        from n26.core.hire_policy import fixed_equipment

        targets = {pk for pk in fighter_ids if pk is not None}
        if (
            targets
            and fixed_equipment(self.gang).filter(miniature_id__in=targets).exists()
        ):
            raise Refusal("This model cannot change equipment in this role.")

    @cached_property
    def counter_tracking_active(self) -> bool:
        from n26.core.counter_tracking import is_active

        return is_active()

    @cached_property
    def cycle_tracking_active(self) -> bool:
        from n26 import flags

        return flags.enabled(flags.CYCLE_TRACKING, self.actor)

    # --- primitives ------------------------------------------------------

    def assign(
        self,
        assignable: Assignable,
        *,
        gang: Gang | None = None,
        miniature: Miniature | None = None,
        parent: Assignment | None = None,
        stash: Stash | None = None,
        caused_by: Assignment | None = None,
        chosen_for: Assignment | None = None,
        chosen_for_slot: Slot | None = None,
        chosen_for_offer: OffersChoice | None = None,
        chosen_for_status_revision: int | None = None,
        chosen_for_holding: CampaignAsset | None = None,
        chosen_for_holding_revision: int | None = None,
        materialised_from: DefaultAssignment | None = None,
        materialised_for: Assignment | None = None,
        paid: int = 0,
        list_price: int | None = None,
        discount: int = 0,
        trade_points: int = 0,
        rating: int | None = None,
        reason: str | None = None,
        bought_from: CollectionEntry | None = None,
        activity: Activity | None = None,
        spent_by: Miniature | None = None,
        note: str = "",
        removes: bool = False,
        kind: str | None = None,
        roll: LedgerEvent | None = None,
        action_record: ActionRecord | None = None,
        _defer_stored_effects: bool = False,
    ) -> Assignment:
        """Create an assignment, ledger entry and opening event together.

        ``assignable`` identifies the content; the host is a model, gang, stash
        or parent assignment. ``caused_by`` links dependants for recursive removal.

        ``chosen_for`` identifies the assignment providing a choice.
        ``chosen_for_slot`` and ``chosen_for_offer`` distinguish multiple choices
        on that assignment. ``roll`` links the recorded roll validated by
        ``_choose_for_slot``.

        ``materialised_from`` and ``materialised_for`` identify a built-in's set
        member and carrier. ``reconcile_defaults`` supplies these provenance fields.

        ``activity`` identifies the allowance used. ``spent_by`` identifies the
        model whose Trade Points were spent, even if equipment later moves.
        """
        if isinstance(assignable, Pickable) and self.forming_alliance != assignable.pk:
            from n26.core.alliances import require_unmanaged_choice

            require_unmanaged_choice(
                chosen_for or caused_by, chosen_for_slot, assignable
            )
            if (
                chosen_for_slot
                and chosen_for_slot.slot_type.is_lasting_effect
                and miniature
                and self.delegation_injury != miniature.pk
                and not self.post_battle_occurrence
            ):
                from n26.core.alliances import require_ordinary_injury

                require_ordinary_injury(miniature)
        assignment = Assignment.objects.create(
            assignable=assignable,
            gang=gang,
            miniature=miniature,
            parent=parent,
            stash=stash,
            caused_by=caused_by,
            chosen_for=chosen_for,
            chosen_for_slot=chosen_for_slot,
            chosen_for_offer=chosen_for_offer,
            chosen_for_status_revision=chosen_for_status_revision,
            chosen_for_holding=chosen_for_holding,
            chosen_for_holding_revision=chosen_for_holding_revision,
            materialised_from=materialised_from,
            materialised_for=materialised_for,
            removes=removes,
            roll=roll,
        )
        if list_price is None:
            list_price = paid + discount
        if rating is None:
            # Rating defaults to list_price, which defaults to paid + discount.
            # Moving equipment retains this rating.
            rating = list_price
        if reason is None:
            reason = _reason_for(paid, caused_by)

        LedgerEntry.objects.create(
            assignment=assignment,
            list_price=list_price,
            discount=discount,
            paid=paid,
            trade_points=trade_points,
            rating_contribution=rating,
            reason=reason,
            bought_from=bought_from,
            activity=activity,
            spent_by=spent_by,
            note=note,
        )
        self.event(
            assignment,
            kind if kind is not None else _kind_for(paid, caused_by),
            credits_delta=paid,
            trade_points_delta=trade_points,
            rating_delta=rating,
            note=note,
            action_record=action_record,
        )
        self.touched(assignment.miniature_root)
        self.written.add(str(assignment.pk))
        if assignment.pickable_id:
            self.__dict__.pop("_xp_restricted", None)
        # Removal assignments must not trigger acquisition effects.
        if not removes:
            if not _defer_stored_effects:
                self._run_stored_effects(assignment, assignable)
            self._default_asset_income(assignment, assignable)
        return assignment

    def _default_asset_income(self, assignment, assignable):
        """Record a declared Income selection when an owned asset arrives."""
        from n26.library.models import Asset

        if (
            not isinstance(assignable, Asset)
            or not getattr(assignable, "base_income_modifier_id", None)
            or self.gang is None
            or assignment.gang_root_id != self.gang.pk
        ):
            return
        from n26.core.card import build_gang_card, build_modifier_index, carriers
        from n26.core.effects import compute_gang
        from n26.core.models import DismissedOffer
        from n26.core.models.dismissed_offer import GANG_SLOT_HOST, slot_key
        from n26.library.income_choices import declared_income_choice

        declared = declared_income_choice(assignable)
        if declared is None:
            return
        if (
            Assignment.objects.filter(
                chosen_for=assignment, chosen_for_slot=declared.slot
            ).exists()
            or DismissedOffer.objects.filter(
                gang=self.gang,
                slot_key=slot_key(GANG_SLOT_HOST, assignment.pk, declared.slot.pk),
            ).exists()
        ):
            return
        card = build_gang_card(self.gang)
        computed = compute_gang(card, build_modifier_index(carriers(card)))
        choice = next(
            (
                choice
                for choice in computed.choices
                if choice.slot is not None
                and choice.slot.pk == declared.slot.pk
                and getattr(choice.anchor, "key", None) == assignment.pk
            ),
            None,
        )
        if choice is None or choice.picks:
            return
        member = (
            declared.slot.picklist.available_members(include_staged=True)
            .filter(pickable=declared.pickable, pickable__record_only=False)
            .first()
        )
        if member is not None:
            self.choose(assignment, member.pickable, slot=declared.slot)

    def _run_stored_effects(self, assignment, assignable):
        """Run the assignable's effects that write persistent state.

        Each effect implements ``perform`` and receives this operation.
        """
        modifiers = getattr(assignable, "modifiers", None)
        if modifiers is None or self._effect_depth >= self.MAX_STORED_EFFECT_DEPTH:
            return
        self._effect_depth += 1
        try:
            for modifier in modifiers.all():
                effect = modifier.effect
                if effect is not None and getattr(effect, "is_stored", False):
                    effect.perform(self, assignment)
        finally:
            self._effect_depth -= 1

    def gain_asset(self, holding: CampaignAsset, **deltas) -> None:
        """Record a campaign holding's arrival in the gang's history.

        The campaign operation has already set the holder under its lock.
        Assigning it to the same holder again does not record another arrival.
        """
        if self.gang is None:
            raise ValueError("The holding must have arrived at this operation's gang.")
        holder = holding.holder
        if holder is None:
            raise AttributeError("'NoneType' object has no attribute 'gang_id'")
        if holder.gang_id != self.gang.pk:
            raise ValueError("The holding must have arrived at this operation's gang.")
        self.event(
            holding,
            LedgerEvent.Kind.GAINED,
            note=str(holding),
            # CampaignAsset.asset is a ForeignKey descriptor to the type checker.
            received_asset_type=holding.asset.asset_type_id,
            **deltas,
        )
        self._default_holding_picks(holding)

    def _default_holding_picks(self, holding):
        """Apply the first available option to required one-pick holding choices.

        Acquisition is the only trigger. Reading a holding, removing its
        pick or changing content never recreates a selection. Each default
        uses ordinary choosing, including its ledger and stored effects.
        """
        from n26.library.models import Slot
        from n26.library.staged import sees_staged

        include_staged = sees_staged(self.gang.owner)
        from n26.core.models import DismissedOffer
        from n26.core.models.dismissed_offer import holding_slot_key
        from n26.library.income_choices import declared_income_choice

        declared = (
            declared_income_choice(holding.asset)
            if getattr(holding.asset, "base_income_modifier_id", None)
            else None
        )

        def declared_slot(slot):
            return declared is not None and slot.pk == declared.slot.pk

        def eligible(choice):
            slot = choice.slot
            return (
                slot is not None
                and choice.min_picks == choice.max_picks == 1
                and slot.mode == Slot.Mode.STANDARD
                and not slot.hidden
                and not slot.follows_status
                and not slot.picklist.dice
                and (
                    declared_slot(slot)
                    or include_staged
                    or not (slot.staged or slot.picklist.staged)
                )
            )

        slots = [
            choice.slot for choice in self._holding_choices(holding) if eligible(choice)
        ]
        for slot in slots:
            # A previous default may remove another offered choice. Read
            # the current card before applying each subsequent selection.
            choice = next(
                (
                    current
                    for current in self._holding_choices(holding)
                    if current.slot.pk == slot.pk
                ),
                None,
            )
            if choice is None or choice.picks or not eligible(choice):
                continue
            if Assignment.objects.filter(
                gang_root=self.gang,
                chosen_for_holding=holding,
                chosen_for_holding_revision=holding.ownership_revision,
                chosen_for_slot=slot,
            ).exists():
                continue
            if DismissedOffer.objects.filter(
                gang=self.gang, slot_key=holding_slot_key(holding, slot.pk)
            ).exists():
                continue
            members = slot.picklist.available_members(
                include_staged=include_staged or declared_slot(slot)
            ).filter(pickable__record_only=False)
            if declared is not None and declared_slot(slot):
                members = members.filter(pickable=declared.pickable)
            member = members.first()
            if member is not None:
                self.choose(holding, member.pickable, slot=slot)

    def _holding_choices(self, holding):
        """Derive the choices offered for this holding's ownership period."""
        from n26.core.card import build_gang_card, build_modifier_index, carriers
        from n26.core.effects import compute_gang

        card = build_gang_card(self.gang)
        computed = compute_gang(card, build_modifier_index(carriers(card)))
        return [
            choice
            for choice in computed.choices
            if choice.holding is not None
            and choice.holding.pk == holding.pk
            and choice.holding.ownership_revision == holding.ownership_revision
            and choice.slot is not None
        ]

    def event(
        self,
        about: Assignment | Miniature | CampaignAsset | None,
        kind: str,
        **deltas,
    ) -> LedgerEvent:
        """Append an event linked to its gang and current campaign.

        ``about`` may be an assignment, model, campaign asset or None for a gang
        change. When no operation gang is set, derive it from the assignment or
        model membership. Post-battle events use the report's campaign; other
        events resolve the gang's current membership here.
        """
        assignment = about if isinstance(about, Assignment) else None
        if assignment and assignment.archived and assignment.pickable_id:
            self._removed_picks.add(assignment.pk)
        if assignment and assignment.miniature_root_id:
            self._event_models.add(assignment.miniature_root_id)
        elif isinstance(about, Miniature):
            self._event_models.add(about.pk)
        gang = self.gang
        if gang is None and assignment is not None:
            gang = assignment.gang_root
        if gang is None and isinstance(about, Miniature):
            membership = getattr(about, "membership", None)
            gang = membership.gang if membership else None
        report = self.post_battle_revision.report if self.post_battle_revision else None
        if report is not None:
            deltas.setdefault("post_battle_revision", self.post_battle_revision)
            deltas.setdefault("post_battle_occurrence", self.post_battle_occurrence)
            deltas.setdefault("battle", report.battle)
        record = deltas.get("action_record")
        context = self.cycle_context
        if record is not None:
            from n26.core.cycle_context import CycleContext

            if record.gang_id != getattr(gang, "pk", None):
                raise Refusal("That action use does not belong to this gang.")
            context = CycleContext.from_cycle(record.cycle) if record.cycle_id else None
        if context is not None:
            if not self.cycle_tracking_active:
                raise Refusal("Cycle tracking is not available to this account.")
            if (
                report
                and report.battle_id
                and str(report.battle.campaign_id) != context.campaign_id
            ):
                raise Refusal("The action and battle belong to different campaigns.")
            from n26.core.fields import to_ulid

            deltas["cycle_id"] = to_ulid(context.cycle_id)
        from n26.request_context import current_request_correlation

        correlation = current_request_correlation()
        if "note" in deltas:
            deltas["note"] = _fit_note(deltas["note"])
        return LedgerEvent.objects.create(
            assignment=assignment,
            miniature=about if isinstance(about, Miniature) else None,
            campaign_asset=about if isinstance(about, CampaignAsset) else None,
            gang=gang,
            campaign_id=(
                context.campaign_id
                if context
                else report.battle.campaign_id
                if report and report.battle_id
                else getattr(self._campaign_of(gang), "pk", None)
            ),
            kind=kind,
            batch=self.batch,
            actor=self.actor,
            request_id=correlation.request_id if correlation else None,
            trace_id=correlation.trace_id if correlation else None,
            **deltas,
        )

    def _campaign_of(self, gang):
        """Resolve the gang's current campaign once per operation.

        Delay the lookup until needed so a newly created membership is visible.
        """
        from n26.core.models import CampaignMembership

        if gang is None:
            return None
        if self._campaign is _UNASKED:
            membership = (
                CampaignMembership.objects.filter(gang=gang, left__isnull=True)
                .select_related("campaign")
                .first()
            )
            self._campaign = membership.campaign if membership else None
        return self._campaign

    def join_campaign(
        self, campaign: Campaign, *, request_key: UUID | None = None
    ) -> CampaignMembership:
        """Join a campaign and record its types as granted gang assignments.

        A second active campaign raises ``AlreadyInACampaign``. Rejoining the
        same campaign returns the existing membership. An unlimited gang adopts
        the campaign budget if it covers the roster and stash.

        The membership records both the campaign type and additions carriers.
        Their built-ins arrive through normal reconciliation. The join event
        appears in both the gang and campaign histories.
        """
        from n26.core.models import CampaignMembership

        gang = self.gang
        # Check archival under the gang lock; the form may be stale.
        if type(gang).objects.filter(pk=gang.pk, archived=True).exists():
            raise Refusal(
                f"{gang.name} has been deleted, so it cannot join a campaign."
            )
        open_now = CampaignMembership.objects.filter(
            gang=gang, left__isnull=True
        ).select_related("campaign")
        already = open_now.first()
        if already is not None:
            if already.campaign_id == campaign.pk:
                return already
            raise AlreadyInACampaign(gang, already.campaign)

        membership = CampaignMembership.objects.create(campaign=campaign, gang=gang)
        # The join and subsequent grant events must name this campaign.
        self._campaign = campaign
        self.event(None, LedgerEvent.Kind.JOINED_CAMPAIGN, request_key=request_key)
        if gang.credits_unlimited and campaign.budget is not None:
            self.set_budget(campaign.budget, on_join=True)
        membership.type_carrier = self._carry(campaign.campaign_type)
        membership.additions_carrier = self._carry(campaign.additions)
        membership.save(update_fields=["type_carrier", "additions_carrier", "modified"])
        return membership

    def _carry(self, campaign_type):
        """Grant a campaign type and its built-ins to this gang.

        The carrier is gang-hosted, free, and contributes no model rating.
        """
        carrier = self.assign(
            campaign_type,
            gang=self.gang,
            paid=0,
            reason=Reason.GRANTED,
            kind=LedgerEvent.Kind.GRANTED,
        )
        self.reconcile_defaults(carrier, gang=self.gang)
        return carrier

    def leave_campaign(
        self, *, request_key: UUID | None = None
    ) -> CampaignMembership | None:
        """Close the membership and remove the campaign's grants and holdings.

        Release each asset with a LOST event, then remove both campaign type
        carriers and their dependants. Preserve the membership and event history.
        Return None if no membership is open.

        Call through ``CampaignOperation.remove_gang`` so the campaign lock is
        acquired before the gang lock, matching other asset ownership writers.
        """
        from n26.core.models import CampaignMembership

        membership = (
            CampaignMembership.objects.filter(gang=self.gang, left__isnull=True)
            .select_related("campaign", "type_carrier", "additions_carrier")
            .first()
        )
        if membership is None:
            return None

        # Cache the campaign before closing membership so departure events
        # remain linked to it.
        self._campaign = membership.campaign
        from n26.core.alliances import end
        from n26.core.models.alliance import AllianceAgreement

        for agreement in AllianceAgreement.objects.filter(
            membership=membership, ended=""
        ):
            end(self, agreement, AllianceAgreement.End.LEFT)
        for campaign_asset in membership.held.select_related("asset").order_by(
            "created"
        ):
            self.remove_holding_picks(campaign_asset)
            campaign_asset.holder = None
            campaign_asset.ownership_revision += 1
            campaign_asset.save(
                update_fields=["holder", "ownership_revision", "modified"]
            )
            self.event(campaign_asset, LedgerEvent.Kind.LOST, note=str(campaign_asset))
        # A lost delegation's remaining cards belong to its injury history.
        # Removing the campaign carriers must not traverse the archived agreement.
        lost = set(
            AllianceAgreement.objects.filter(
                membership=membership, ended=AllianceAgreement.End.LOSS
            ).values_list("source_id", flat=True)
        )
        for carrier in (membership.type_carrier, membership.additions_carrier):
            if carrier is not None:
                self.remove(carrier, preserve=lost)
        membership.left = _now()
        membership.save(update_fields=["left", "modified"])
        self.event(None, LedgerEvent.Kind.LEFT_CAMPAIGN, request_key=request_key)
        self._campaign = None
        return membership

    def archive_gang(self) -> Gang:
        """Archive this gang without overwriting its cached totals.

        Update only the archive columns; the caller's other fields may be stale.
        """
        now = _now()
        type(self.gang).objects.filter(pk=self.gang.pk).update(
            archived=True, archived_at=now
        )
        self.gang.archived = True
        self.gang.archived_at = now
        return self.gang

    def set_base_rating(self, miniature: Miniature, rating: int | None) -> bool:
        """Change the hire's rating contribution, preserving its payment.

        Reload the membership under the gang lock so repeated saves compare
        against the current contribution and emit no duplicate event.
        Passing None removes the override and keeps any hire option changes.
        """
        membership = _under_the_lock(miniature.membership)
        if membership.archived or membership.gang_root_id != self.gang.pk:
            raise Refusal("You cannot change this model's base rating.")
        entry = membership.ledger_entry
        resetting = rating is None
        if resetting:
            rating = entry.rating_without_override
        # A refund negates this contribution in an integer ledger delta.
        if not isinstance(rating, int) or not -(2**31) < rating < 2**31:
            raise Refusal("Enter a whole number between -2147483647 and 2147483647.")
        before = entry.rating_contribution
        if rating == before:
            return False
        if not -(2**31) <= rating - before < 2**31:
            raise Refusal("This rating change is too large. Enter a smaller change.")
        entry.rating_contribution = rating
        entry.save(update_fields=["rating_contribution", "modified"])
        from n26.core.reconcile import sum_rating

        underlying = sum_rating(miniature_root=miniature, include_dead=True)
        counted = sum_rating(miniature_root=miniature)
        # A dead model can return to Active; its underlying total must fit then too.
        totals = (
            underlying,
            self.gang.recompute_rating() + underlying - counted,
        )
        if any(not -(2**31) <= total < 2**31 for total in totals):
            raise Refusal(
                "This would make the model or gang rating too large. Enter a smaller rating."
            )
        self.event(
            membership,
            LedgerEvent.Kind.RATING_RESET if resetting else LedgerEvent.Kind.RATING_SET,
            rating_delta=rating - before,
            note=f"Base rating {before}¢ → {rating}¢",
        )
        self.touched(miniature)
        return True

    def rename(self, miniature: Miniature, name: str) -> Miniature:
        """Rename a model and record its old and new names in a journal event."""
        was = miniature.name
        if was == name:
            return miniature
        miniature.name = name
        miniature.save(update_fields=["name", "modified"])
        self.event(miniature, LedgerEvent.Kind.RENAMED, note=f"{was} → {name}"[:255])
        return miniature

    def set_status(
        self,
        miniature: Miniature,
        status: str,
        note: str = "",
        *,
        action_record: ActionRecord | None = None,
        request_key: UUID | None = None,
        restore_departure: bool = False,
    ) -> Miniature:
        """Change a model's status and journal the old and new statuses.

        The note includes the cause when supplied. Mark the model for rating
        recomputation because death affects its contribution. An unchanged status
        produces no event.
        """
        status = Status(status)
        # Reload under the gang lock to avoid duplicate status events from
        # concurrent submissions.
        miniature.refresh_from_db(fields=["status", "status_revision"])
        was = Status(miniature.status)
        if was == status:
            return miniature
        if (
            status in (Status.DEAD, Status.LEFT)
            and self.delegation_injury != miniature.pk
            and not self.post_battle_occurrence
        ):
            from n26.core.alliances import require_ordinary_injury

            require_ordinary_injury(miniature)
        if was == Status.LEFT and not restore_departure:
            if self.post_battle_occurrence and miniature.pk in self._departures:
                # A second wound in this batch cannot bring a departed model back.
                return miniature
            raise Refusal("Correct the original departure to restore this model.")
        if status == Status.LEFT:
            from n26 import flags
            from n26.core.alliance_settlement import confirms_release

            if not flags.enabled(flags.DEPARTURES, self.actor) and not confirms_release(
                self, miniature
            ):
                raise Refusal(
                    "Recording a model leaving the gang is not available yet."
                )
            self._departures.add(miniature.pk)
        if Status.LEFT in (was, status):
            self.__dict__.pop("_departed_memberships", None)
        if Status.DEAD in (was, status):
            self._card_status_changes.append((str(miniature.pk), status == Status.DEAD))
        miniature.status = status
        miniature.status_revision += 1
        miniature.save(update_fields=["status", "status_revision", "modified"])
        self.touched(miniature)
        self.event(
            miniature,
            LedgerEvent.Kind.STATUS_SET,
            action_record=action_record,
            request_key=request_key,
            note=_movement_note(f"{was} → {status}", note),
        )
        return miniature

    def transfer(
        self,
        to: Gang | None,
        credits: int,
        note: str = "",
        about: Assignment | Miniature | None = None,
    ) -> LedgerEvent:
        """Pay credits to another gang and journal both sides atomically.

        The payer records a positive spend delta. The recipient's nested
        operation records the receipt and repins its totals. Settlement rolls
        back both sides if the payer would overspend. Unlimited-budget gangs
        record events without changing an available-credit balance.

        ``to=None`` records a payment outside Gyrinx. ``about`` optionally names
        the model concerned. Include ``to`` in the enclosing operation's ``also``
        gangs so both locks are acquired in a consistent order.
        """
        if credits <= 0:
            raise Refusal("A transfer has to move at least one credit.")
        if to is not None and to.pk == self.gang.pk:
            raise Refusal("A gang cannot pay itself.")
        paid = self.event(
            about,
            LedgerEvent.Kind.TRANSFERRED,
            credits_delta=credits,
            counterpart=to,
            note=note,
        )
        if to is not None:
            with operation(to, actor=self.actor) as theirs:
                theirs.event(
                    None,
                    LedgerEvent.Kind.TRANSFERRED,
                    credits_delta=-credits,
                    counterpart=self.gang,
                    note=note,
                )
        return paid

    def receive_credits(
        self, amount: int, note: str, *, action_record: ActionRecord | None = None
    ) -> LedgerEvent | None:
        """Record signed income, including an exact correction of an earlier receipt."""
        if not amount:
            return None
        if not note.strip():
            raise Refusal("Enter a reason for the credits.")
        return self.event(
            None,
            LedgerEvent.Kind.INCOME,
            credits_delta=-amount,
            note=note[:255],
            action_record=action_record,
        )

    def adjust_credits(
        self, amount: int, note: str = "", *, request_key: UUID | None = None
    ) -> LedgerEvent:
        """Add credits (positive) or remove them (negative) by hand.

        ``settle`` refuses a removal that would leave a gang with a budget
        below zero. A gang with unlimited credits records it and counts
        nothing.
        """
        if not amount:
            raise Refusal("Enter a number of credits.")
        return self.event(
            None,
            LedgerEvent.Kind.CREDITS_ADJUSTED,
            credits_delta=-amount,
            note=note.strip()[:255],
            request_key=request_key,
        )

    def arrange_cards(self, layout):
        """Save the reviewed display order without changing roster membership."""
        self.gang.card_layout = layout
        self.gang.save(update_fields=["card_layout"])

    def clean_house(self, *, request_key: UUID | None = None) -> list[Miniature]:
        """Return every model In Recovery to Active and return the changed models.

        Their events share this operation's batch and form one history entry.
        """
        from n26.core.models import Miniature

        cleared = list(
            Miniature.objects.filter(
                membership__gang=self.gang,
                membership__archived=False,
                status=Status.RECOVERY,
            )
        )
        for index, miniature in enumerate(cleared):
            self.set_status(
                miniature,
                Status.ACTIVE,
                note=CLEAN_HOUSE,
                request_key=request_key if index == 0 else None,
            )
        return cleared

    def rename_gang(self, name: str) -> Gang:
        """Rename this operation's gang and record both names in its history."""
        gang = self.gang
        was = gang.name
        if was == name:
            return gang
        gang.name = name
        gang.save(update_fields=["name", "modified"])
        self.event(None, LedgerEvent.Kind.RENAMED, note=f"{was} → {name}"[:255])
        return gang

    def set_budget(
        self,
        credits: int | None,
        *,
        request_key: UUID | None = None,
        on_join: bool = False,
    ) -> Gang:
        """Change the gang's credit budget and journal both values.

        ``credits=None`` means unlimited. Settlement recomputes the remaining
        balance and rejects a budget below existing spending. When joining,
        keep unlimited credits if the campaign budget cannot cover the gang.

        When setting a budget on an unlimited-budget gang, adjust recorded spend
        to current wealth so sold or deleted possessions do not consume the new
        budget. Changes between finite budgets retain the existing spending total.
        """
        from n26.core.reconcile import total_spent

        gang = self.gang
        was = gang.starting_credits
        if was == credits:
            return gang
        opening = 0
        if was is None and credits is not None:
            stash = getattr(gang, "stash", None)
            held = gang.recompute_rating() + (
                stash.recompute_rating() if stash is not None else 0
            )
            if on_join and held > credits:
                return gang
            opening = held - total_spent(gang)
        gang.starting_credits = credits
        gang.save(update_fields=["starting_credits", "modified"])
        self.event(
            None,
            LedgerEvent.Kind.BUDGET_SET,
            note=f"{_budget_word(was)} → {_budget_word(credits)}"[:255],
            credits_delta=opening,
            request_key=request_key,
        )
        return gang

    def _refuse_if_open(self, kind, miniature=None):
        """Refuse a second open activity of the same kind under the gang lock.

        Purchases must refer unambiguously to the activity they count against.
        """
        already = self.gang.open_activity(kind, miniature)
        if already is not None:
            raise Refusal(
                f"Complete the open {already.get_kind_display()} activity "
                "before starting another."
            )

    def open_activity(
        self,
        kind: str,
        trade_points: int | None = None,
        *,
        miniature: Miniature | None = None,
        action_record: ActionRecord | None = None,
        request_key: UUID | None = None,
    ) -> Activity:
        """Open an activity and record its starting Trade Points in the journal.

        The activity references its opening event. Purchases record the activity
        whose allowance they use; opening it moves no money.
        """
        from n26.core.models import Activity
        from n26.core.models.activity import note_for

        gang = self.gang
        if (kind == Activity.Kind.HIRE_TIME) != (miniature is not None):
            raise ValueError("Only hire-time activities have a model target.")
        if miniature is not None:
            membership = miniature.membership
            if membership is None:
                raise AttributeError("'NoneType' object has no attribute 'gang_id'")
            if membership.gang_id != gang.pk:
                raise Refusal("That model does not belong to this gang.")
        self._refuse_if_open(kind, miniature)
        opened = self.event(
            miniature,
            LedgerEvent.Kind.ACTION_OPENED,
            note=note_for(kind, trade_points),
            action_record=action_record,
            request_key=request_key,
        )
        activity = Activity.objects.create(
            gang=gang,
            kind=kind,
            opened=opened,
            trade_points=trade_points,
            miniature=miniature,
        )
        gang.forget_open_activities()
        return activity

    def close_activity(
        self, activity: Activity, *, request_key: UUID | None = None
    ) -> Activity | None:
        """Close this gang's activity and record its remaining Trade Points.

        Reload under the gang lock to prevent duplicate closing events. An
        already closed activity, or one belonging to another gang, returns None.
        Closing allows a new activity of the same kind to open.
        """
        from n26.core.models import Activity
        from n26.core.models.activity import note_for
        from n26.core.reconcile import trade_points_spent_for

        fresh = (
            Activity.objects.filter(pk=activity.pk, gang=self.gang, closed__isnull=True)
            .select_related("miniature")
            .first()
        )
        if fresh is None:
            return None
        left = None
        if fresh.trade_points is not None:
            left = fresh.trade_points - trade_points_spent_for(fresh)
        # Activity.miniature and Activity.closed are ForeignKey descriptors here.
        closed = self.event(
            fresh.miniature,
            LedgerEvent.Kind.ACTION_CLOSED,
            note=note_for(fresh.kind, left),
            request_key=request_key,
        )
        fresh.closed = closed
        fresh.save(update_fields=["closed", "modified"])
        self.gang.forget_open_activities()
        return fresh

    def start_hire_time_tp(
        self, miniature: Miniature, *, reopen: bool = False
    ) -> Activity | None:
        """Enable one recruit's existing allowance, retaining lifetime spend."""
        return self.change_hire_time_tp(miniature.pk, "reopen" if reopen else "start")

    def change_hire_time_tp(
        self,
        miniature_id: ULID | UUID,
        act: str,
        *,
        expected: str | None = None,
        revision: str | None = None,
        request_key: UUID | None = None,
    ) -> Activity | None:
        """Check this recruit's activity and balance after acquiring the gang lock."""
        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute
        from n26.core.founding import hire_time_review
        from n26.core.models import Activity

        miniature = (
            Miniature.objects.select_related("membership")
            .filter(
                pk=miniature_id, membership__gang=self.gang, membership__archived=False
            )
            .first()
        )
        if miniature is None:
            raise Refusal("That model does not belong to this gang.")
        card = build_card(miniature)
        folded = compute(card, build_modifier_index(carriers(card)))
        review = hire_time_review(self.gang, miniature, folded)
        if review is None:
            raise Refusal("This model has no available hire-time Trade Points action.")
        state = review.state
        if (revision is not None and revision != review.revision) or (
            expected is not None and expected != state.activity_id
        ):
            raise Refusal(
                "This action or its balance has changed. Check the current Trade Points."
            )
        if act == "finish":
            if state.act != "finish" or state.activity is None:
                raise Refusal("This hire-time action is no longer open.")
            return self.close_activity(state.activity, request_key=request_key)
        if state.act == "finish" and revision is None:
            return None
        if state.act != act:
            raise Refusal(
                "Reopen the completed action for correction to use its remaining Trade Points."
            )
        return self.open_activity(
            Activity.Kind.HIRE_TIME, miniature=miniature, request_key=request_key
        )

    def visit_trading_post(
        self,
        visitors: Iterable[Visitor] = (),
        brought: int | None = None,
        *,
        request_key: UUID | None = None,
    ) -> Gang:
        """Open a Trading Post visit with these fighters and their Trade Points.

        A fighter can attend without contributing points. Each attendance event
        shares the opening event's batch. Purchases reference the visit to charge
        its allowance; closing it ends access to any remaining points.

        ``brought`` overrides the total contributed by the fighters.
        """
        from n26.core.models import Activity
        from n26.core.trading import minted

        kind = Activity.Kind.TRADING_POST_VISIT
        # A second open visit would make allowance attribution ambiguous.
        self._refuse_if_open(kind)
        going = [visitor for visitor in visitors if visitor.visiting]
        amount = minted(going) if brought is None else brought
        visit = self.open_activity(kind, trade_points=amount, request_key=request_key)
        for visitor in going:
            self.event(
                visitor.miniature,
                LedgerEvent.Kind.VISITED_TRADING_POST,
                trading_post_visit=visit,
                note=visitor.rank[:255],
            )
        return self.gang

    def contribute_to_cycle_visit(self, record, *, amount, source):
        """Apply a reviewed fighter contribution to the gang's spending allowance.

        The operation holds the gang lock across attendance, allowance changes
        and purchases. After a visit closes, its unspent points expire.
        """
        from n26.core.models import Activity
        from n26.core.trading import cycle_visit

        if record.gang_id != self.gang.pk or not record.cycle_id:
            raise Refusal("Choose a post-cycle action for this gang.")
        if record.fighter.membership.gang_id != self.gang.pk:
            raise Refusal("That model does not belong to this gang.")
        if amount <= 0:
            raise Refusal("The contribution must add at least one Trade Point.")
        visit = cycle_visit(self.gang, record.cycle_id)
        allowance = (visit.trade_points if visit else 0) + amount
        if allowance > 2_147_483_647:
            raise Refusal("This contribution exceeds the Trading Post allowance limit.")
        if visit is None:
            visit = self.open_activity(
                Activity.Kind.TRADING_POST_VISIT, allowance, action_record=record
            )
        else:
            visit.trade_points = allowance
            visit.save(update_fields=["trade_points", "modified"])
            self.gang.forget_open_activities()
        return self.event(
            record.fighter,
            LedgerEvent.Kind.VISITED_TRADING_POST,
            action_record=record,
            trading_post_visit=visit,
            note=source[:255],
        )

    def leave_trading_post(self, *, request_key: UUID | None = None) -> Gang:
        """Close the current Trading Post visit and record its unused allowance.

        Purchases made without an open visit remain permitted after confirmation
        and count against no activity. A closed visit differs from an open visit
        with no remaining points. Return the gang whether or not a visit was open.
        With no open visit, write nothing. The enclosing gang lock prevents
        duplicate closing events.
        """
        from n26.core.models import Activity

        open_now = self.gang.open_activity(Activity.Kind.TRADING_POST_VISIT)
        if open_now is None:
            return self.gang
        self.close_activity(open_now, request_key=request_key)
        return self.gang

    def edit_notes(self, miniature: Miniature, notes: str) -> Miniature:
        """Save the model's notes and record that they changed.

        The journal omits the notes' contents.
        """
        return self._write_prose(miniature, "notes", notes, LedgerEvent.Kind.NOTED)

    def append_note(
        self, miniature: Miniature, paragraph: str, note: str = ""
    ) -> Miniature:
        """Append an HTML paragraph already escaped by the caller to the model's notes.

        The journal records ``note`` as the reason for the change without
        copying the paragraph.
        """
        return self._write_prose(
            miniature,
            "notes",
            paragraph,
            LedgerEvent.Kind.NOTED,
            append=True,
            note=note,
        )

    def edit_lore(self, miniature: Miniature, lore: str) -> Miniature:
        """Save the model's lore and journal the change without copying the prose."""
        return self._write_prose(miniature, "lore", lore, LedgerEvent.Kind.LORE_EDITED)

    def set_image(
        self, miniature: Miniature, upload: object | None, clear: bool = False
    ) -> Miniature:
        """Give one model a picture, or take it away.

        ``upload`` replaces whatever was there; ``clear`` alone removes
        it. Neither given, nothing happens — the common case of saving
        the form around the picture.
        """
        return self._write_picture(miniature, upload, clear)

    def edit_gang_notes(self, notes: str) -> Gang:
        """The gang's own notes, as ``edit_notes`` keeps a model's."""
        return self._write_prose(self.gang, "notes", notes, LedgerEvent.Kind.NOTED)

    def edit_gang_lore(self, lore: str) -> Gang:
        """The gang's story, as ``edit_lore`` keeps a model's."""
        return self._write_prose(self.gang, "lore", lore, LedgerEvent.Kind.LORE_EDITED)

    def gain_tactic(
        self,
        *,
        picklist,
        pickable,
        roll,
        dice,
        source,
        note,
        kind=None,
        bonus=False,
        action_record=None,
    ):
        """Add one rolled Gang Tactic to the gang, and say so.

        ``n26.core.tactics.roll_tactics`` decides what was rolled and
        whose share it spends; this only writes it down.
        """
        from n26.core.models import GangTactic

        gained = GangTactic.objects.create(
            gang=self.gang,
            picklist=picklist,
            pickable=pickable,
            roll=roll,
            source=source,
            bonus=bonus,
            action_record=action_record,
        )
        self.event(
            source if action_record and kind is None else None,
            kind or LedgerEvent.Kind.TACTIC_GAINED,
            action_record=action_record if kind is None else None,
            roll=roll,
            dice=dice,
            note=note,
        )
        return gained

    def discard_tactic(self, held, note):
        """Discard one of the gang's Gang Tactics, and say so.

        Archived rather than deleted, so the record of the roll stays; the
        token it spent is free to roll again.
        """
        from n26.core.models import GangTactic

        held = GangTactic.objects.select_for_update().get(pk=held.pk, gang=self.gang)
        if held.archived:
            raise Refusal("That Gang Tactic has already gone.")
        held.archive()
        self.event(None, LedgerEvent.Kind.TACTIC_DISCARDED, note=note)
        return held

    def edit_tactic_notes(self, held_pk, revision, notes):
        """Check the held card and its note revision under the gang lock."""
        from n26.core.models import GangTactic, GangTacticNotes
        from n26.core.tactics import TacticNotesConflict

        held = (
            GangTactic.objects.select_related("pickable")
            .filter(
                pk=held_pk,
                gang=self.gang,
                archived=False,
                gang__owner=self.actor,
                gang__archived=False,
            )
            .first()
        )
        if held is None:
            raise Refusal("This card is no longer available to edit.")
        stored = GangTacticNotes.objects.filter(
            gang=self.gang, pickable=held.pickable
        ).first()
        current = stored.notes if stored else ""
        version = stored.revision if stored else 0
        if current == notes:
            return current, version
        if revision != version:
            raise TacticNotesConflict(current, version)
        if stored is None:
            stored = GangTacticNotes(gang=self.gang, pickable=held.pickable)
        stored.notes = notes
        stored.revision = version + 1
        stored.save()
        self.event(None, LedgerEvent.Kind.TACTIC_NOTES_EDITED, note=held.pickable.name)
        return stored.notes, stored.revision

    def reroll_tactic(self, held, table, rng=None):
        """Swap one Gang Tactic for a new roll (``n26.core.tactics``)."""
        from n26.core.tactics import reroll_tactic

        return reroll_tactic(self, held, table, rng)

    def roll_bonus_tactics(self, table, count, rng=None):
        """Draw ``count`` bonus tactics from any table (``n26.core.tactics``)."""
        from n26.core.tactics import roll_bonus_tactics

        return roll_bonus_tactics(self, table, count, rng)

    def roll_tactics(self, table, count, rng=None):
        """Roll ``count`` Gang Tactics on one table (``n26.core.tactics``)."""
        from n26.core.tactics import roll_tactics

        return roll_tactics(self, table, count, rng)

    def set_gang_image(self, upload: object | None, clear: bool = False) -> Gang:
        """The gang's picture, handled as ``set_image`` handles a model's."""
        return self._write_picture(self.gang, upload, clear)

    def _write_prose(self, subject, field, value, kind, *, append=False, note=""):
        """Save one prose field under the gang lock and record content changes."""
        subject.refresh_from_db(fields=[field, "edit_versions"])
        previous = getattr(subject, field)
        if append:
            value = previous + value
        return self._save_editor_field(
            subject, field, value, kind if value != previous else None, note=note
        )

    def _write_picture(self, subject, upload, clear):
        """Save an explicit picture edit and keep old files for shared URLs."""
        if not upload and not clear:
            return subject
        subject.refresh_from_db(fields=["image", "edit_versions"])
        if upload:
            kind = LedgerEvent.Kind.IMAGE_SET
        elif subject.image:
            kind = LedgerEvent.Kind.IMAGE_CLEARED
        else:
            kind = None
        return self._save_editor_field(subject, "image", upload or "", kind)

    def _save_editor_field(self, subject, field, value, kind, *, note=""):
        """Advance the save order even when the player's content stays the same."""
        from n26.core.edit_revisions import bump_edit_version

        bump_edit_version(subject, field)
        if kind is None:
            subject.save(update_fields=["edit_versions"])
            return subject
        setattr(subject, field, value)
        subject.save(update_fields=[field, "edit_versions", "modified"])
        about = subject if isinstance(subject, Miniature) else None
        self.event(about, kind, note=note)
        return subject

    def set_stats(
        self, miniature: Miniature, changes: Iterable[tuple[object, str, str]]
    ) -> Miniature:
        """Apply characteristic overrides and journal each changed value.

        ``changes`` contains ``(type_stat, value, said)`` tuples. An empty value
        clears the override; ``said`` is the history text. Overrides do not alter rating.
        """
        from n26.core.models import StatOverride

        for type_stat, value, said in changes:
            held = StatOverride.objects.filter(
                miniature=miniature, statline_type_stat=type_stat
            )
            if not value:
                held.delete()
                self.event(miniature, LedgerEvent.Kind.STAT_CLEARED, note=said)
                continue
            override = held.first() or StatOverride(
                miniature=miniature, statline_type_stat=type_stat
            )
            override.value = value
            override.save()
            self.event(miniature, LedgerEvent.Kind.STAT_SET, note=said)
        return miniature

    def take_away(self, miniature: Miniature, thing: Assignable) -> Assignment:
        """The owner removes a subtype or rule from what the model shows.

        Stored as an assignment with ``removes`` set — the carrier of
        the owner's decision, ledgered like any acquisition — and
        compiled at read time to an unconditional removal, so what it
        cancels is suppressed rather than written to. Archiving this
        assignment brings the thing back; a purchase in the thing's
        name is never hidden by it (``n26.core.effects``).
        """
        return self.assign(
            thing,
            miniature=miniature,
            paid=0,
            reason=Reason.EDITED,
            removes=True,
            kind=LedgerEvent.Kind.TOOK_AWAY,
        )

    def reset_edits(self, miniature: Miniature, field: str) -> list[Assignment]:
        """Archive the owner's own edits of one kind, adds and removals
        both, so the model reads as the content says again.

        ``field`` is the assignable column the section holds —
        ``"subtype"`` or ``"rule"``. Each archive writes its own event,
        so the reset is in the history like everything else.
        """
        edits = list(
            Assignment.objects.filter(
                miniature_root=miniature,
                archived=False,
                ledger_entry__reason=Reason.EDITED,
                **{f"{field}__isnull": False},
            )
        )
        for assignment in edits:
            self.remove(assignment, note="reset")
        return edits

    def _close_hire_time_tp_for(self, assignment):
        """Leaving the roster ends a model's open spending opportunity."""
        from n26.core.models import Activity

        if assignment.gang_id is None or assignment.miniature_root_id is None:
            return
        model = Miniature.objects.filter(membership=assignment).first()
        if model is not None:
            active = self.gang.open_activity(Activity.Kind.HIRE_TIME, model)
            if active is not None:
                self.close_activity(active)

    def retire_agreement(self, agreement):
        """Archive only the paid pick and the temporary assignments it caused."""
        if agreement.end_batch != self.batch or not agreement.ended:
            raise ValueError("End the agreement before removing its pick.")
        self._retired_members.update(
            Miniature.objects.filter(
                membership__caused_by=agreement.source,
                membership__gang=self.gang,
            ).values_list("pk", flat=True)
        )
        self.__dict__.pop("_departed_memberships", None)
        # Involuntary loss leaves the original cards addressable for corrections.
        # Only the agreement and its own benefits go away.
        leaving = set()
        if agreement.ended == agreement.End.LOSS:
            leaving.update(
                Miniature.objects.filter(
                    membership__caused_by=agreement.source,
                    membership__gang=self.gang,
                    status=Status.LEFT,
                ).values_list("membership_id", flat=True)
            )
        self.remove(
            agreement.source, note=agreement.get_ended_display(), preserve=leaving
        )

    def remove(
        self, assignment: Assignment, note: str = "", *, preserve=(), **event_fields
    ) -> Assignment | None:
        """Archive an assignment and its dependants, preserving their ledger history.

        Archived assignments stop contributing to rating. Entries retain their
        rating and expenditure. An archived root is a no-op; see
        :func:`_under_the_lock`.
        """
        assignment = _under_the_lock(assignment)
        if assignment.archived:
            return None
        descendant_event_fields = {
            key: value
            for key, value in event_fields.items()
            if key not in {"before_pick", "after_pick"}
        }
        preserve = self._departed_memberships.union(preserve)
        for target in [assignment, *subtree(assignment, preserve=preserve)]:
            if target.archived:
                continue
            if target.pickable_id:
                self.__dict__.pop("_xp_restricted", None)
            self._close_hire_time_tp_for(target)
            self.touched(target.miniature_root)
            target.archived = True
            target.archived_at = _now()
            target.save(update_fields=["archived", "archived_at", "modified"])
            self.event(
                target,
                LedgerEvent.Kind.REMOVED,
                note=note,
                **(
                    event_fields
                    if target.pk == assignment.pk
                    else descendant_event_fields
                ),
            )
        return assignment

    def restore(
        self, assignment: Assignment, note: str = "", **event_fields
    ) -> Assignment | None:
        """Restore this archived assignment without restoring its dependants.

        Callers restore each required assignment explicitly, since a dependant
        may have been removed independently. An already live assignment is a no-op.
        """
        assignment = _under_the_lock(assignment)
        if not assignment.archived:
            return None
        self.touched(assignment.miniature_root)
        assignment.archived = False
        assignment.archived_at = None
        assignment.save(update_fields=["archived", "archived_at", "modified"])
        self.event(assignment, LedgerEvent.Kind.RESTORED, note=note, **event_fields)
        return assignment

    def refund(self, assignment: Assignment, note: str = "") -> Assignment | None:
        """Archive the assignment's subtree and return its credits and Trade Points.

        Zero each refunded entry with a matching event so folding events still
        reproduces the entry. Assignments with no payment are simply removed.
        Trade Points return to the purchase's original activity; they cannot
        increase a later visit's allowance.

        An already archived root returns None; see :func:`_under_the_lock`.
        """
        assignment = _under_the_lock(assignment)
        if assignment.archived:
            return None
        from n26.core.owned import is_possession

        if is_possession(assignment.assignable):
            self.require_equipment_change(assignment.miniature_root_id)
        rows, _ = refund_of(assignment)
        for target in rows:
            if target.pickable_id:
                self.__dict__.pop("_xp_restricted", None)
            self._close_hire_time_tp_for(target)
            self.touched(target.miniature_root)
            target.archived = True
            target.archived_at = _now()
            target.save(update_fields=["archived", "archived_at", "modified"])

            entry = getattr(target, "ledger_entry", None)
            if entry is None or not (entry.paid or entry.trade_points):
                self.event(target, LedgerEvent.Kind.REMOVED, note=note)
                continue
            self.event(
                target,
                LedgerEvent.Kind.REFUNDED,
                credits_delta=-entry.paid,
                trade_points_delta=-entry.trade_points,
                rating_delta=-entry.rating_contribution,
                note=note,
            )
            # Settle the entry: the discount absorbs what was paid, so
            # paid = list_price - discount still holds at zero.
            entry.discount += entry.paid
            entry.paid = 0
            entry.trade_points = 0
            entry.rating_contribution = 0
            entry.save(
                update_fields=[
                    "discount",
                    "paid",
                    "trade_points",
                    "rating_contribution",
                    "modified",
                ]
            )
        return assignment

    def sell(self, assignment: Assignment, note: str = "") -> int | None:
        """Archive the sold subtree and return proceeds based on its total rating.

        Retained children are moved into the stash first. Record the entire
        payment on the root entry, reducing ``paid`` and adjusting ``discount``
        to preserve ``paid = list_price - discount``. Entries keep their rating
        contributions, which cease to count while archived.

        Return the credits received, or None for an archived root. See
        :func:`proceeds_for` and :func:`_under_the_lock`.
        """
        assignment = _under_the_lock(assignment)
        if assignment.archived:
            return None
        from n26.core.owned import is_possession

        if is_possession(assignment.assignable):
            self.require_equipment_change(assignment.miniature_root_id)
        rows, _, proceeds = sale_of(assignment)
        for target in rows:
            self.touched(target.miniature_root)
            target.archived = True
            target.archived_at = _now()
            target.save(update_fields=["archived", "archived_at", "modified"])
            # Record the entire subtree's proceeds on the root entry once.
            self.event(
                target,
                LedgerEvent.Kind.SOLD,
                credits_delta=-proceeds if target is assignment else 0,
                note=note,
            )
        entry = getattr(assignment, "ledger_entry", None)
        if entry is not None:
            entry.paid -= proceeds
            entry.discount += proceeds
            entry.save(update_fields=["discount", "paid", "modified"])
        return proceeds

    # --- composites ------------------------------------------------------

    def clone_miniature(
        self,
        source: Miniature,
        *,
        name: str | None = None,
        reviewed: dict | None = None,
    ) -> Miniature:
        """Copy a model's current state into this operation's gang.

        Write fresh assignments and ledger openings without replaying stored
        acquisition effects.
        """
        from n26.core.cloning import (
            HoldingDependentClone,
            clone_event_note,
            clone_name,
            plan_miniature_clone,
        )

        membership = source.membership
        if membership is None:
            raise AttributeError("'NoneType' object has no attribute 'gang_id'")
        if membership.gang_id != self.gang.pk:
            raise ValueError("A model can only be cloned within its own gang.")
        locked = (
            Miniature.objects.select_related(
                "membership__gang",
                "membership__caused_by__miniature_root__membership",
            )
            .filter(
                pk=source.pk,
                membership__gang=self.gang,
                membership__archived=False,
                membership__gang__archived=False,
            )
            .first()
        )
        if locked is None:
            raise Refusal("That model can no longer be cloned.")
        source = locked
        try:
            plan = plan_miniature_clone(source)
        except HoldingDependentClone:
            raise Refusal(
                f"{source.name} cannot be cloned while it belongs to a holding's choice."
            ) from None
        source = plan.primary
        if source is None:
            raise ValueError("A model clone plan needs a primary model.")
        if source.membership.caused_by_id is not None:
            owner = source.owned_by
            next_step = (
                f"Clone {owner.name} to include both models."
                if owner is not None and not owner.membership.archived
                else "Clone the gang to include this model."
            )
            raise Refusal(f"{source.name} cannot be cloned on its own. {next_step}")
        if reviewed is not None:
            current = plan.quote()
            for field, label in (
                ("count", "number of models"),
                ("price", "price of the copy"),
                ("available", "gang’s balance"),
            ):
                if reviewed.get(field) != current[field]:
                    raise Refusal(
                        f"The {label} has changed. Check the new figures before cloning."
                    )
        result = self._materialise_clone_plan(
            plan,
            primary_name=name or clone_name(source.name),
        )
        clone = result.primary
        if clone is None:
            raise ValueError("A model clone plan did not create its primary model.")
        # Assignment-level openings keep every copied ledger entry
        # reconcilable. The journal-only record's note carries presentation
        # totals so a paged history need not pull the whole snapshot merely to
        # tell this one visible act; they are not deltas and cannot be counted
        # as a second movement of money.
        self.event(
            clone,
            LedgerEvent.Kind.CLONED,
            note=clone_event_note(
                source.name,
                credits=plan.copied_spend,
                rating=plan.copied_rating,
            ),
        )
        return clone

    def _materialise_clone_plan(self, plan, *, primary_name=None):
        """Write a read-side clone plan without replaying stored effects."""
        from n26.core.card import advancement_rated
        from n26.core.models import (
            AssignmentSet,
            ChosenProfileOption,
            PrintConfig,
            StatOverride,
        )

        assignment_map: dict[object, Assignment] = {}
        miniature_map: dict[object, Miniature] = {}
        memberships = {model.membership_id for model in plan.miniatures}
        rating_overrides = dict(
            LedgerEvent.objects.filter(
                assignment_id__in=memberships,
                kind__in=[LedgerEvent.Kind.RATING_SET, LedgerEvent.Kind.RATING_RESET],
            )
            .values("assignment_id")
            .annotate(total=Sum("rating_delta"))
            .values_list("assignment_id", "total")
        )
        planned = {assignment.pk for assignment in plan.assignments}
        # A clone copies no advancement records, which would count towards
        # eligibility and allow undo. Its ledger entries keep the receipt's
        # Advancements line instead.
        from_advancement = set(
            Assignment.objects.filter(advancement_rated(), pk__in=planned).values_list(
                "pk", flat=True
            )
        )
        preserving_external_anchors = plan.source_gang.pk == self.gang.pk

        # Memberships are gang-hosted, so they can be written before the
        # models that point back at them.  That is the same two-step shape as
        # hire(), with the destination identity new at every level.
        for source in plan.assignments:
            if source.pk in memberships:
                assignment_map[source.pk] = self._clone_assignment_shell(
                    source,
                    gang=self.gang,
                )

        for source in plan.miniatures:
            membership = assignment_map.get(source.membership_id)
            if membership is None:
                raise ValueError("A cloned model needs its membership assignment.")
            name = (
                primary_name
                if plan.primary is not None and source.pk == plan.primary.pk
                else source.name
            )
            clone = Miniature.objects.create(
                name=name,
                owner=self.gang.owner,
                xp=source.xp,
                xp_target=source.xp_target,
                notes=source.notes,
                lore=source.lore,
                image=source.image.name,
                membership=membership,
            )
            miniature_map[source.pk] = clone
            membership.miniature_root = clone
            membership.save(update_fields=["miniature_root", "modified"])
            self.touched(clone)

        pending = [
            assignment
            for assignment in plan.assignments
            if assignment.pk not in assignment_map
        ]
        while pending:
            waiting = []
            made = 0
            for source in pending:
                if source.pk in plan.guards:
                    carrier = assignment_map.get(source.materialised_for_id)
                    if carrier is None:
                        waiting.append(source)
                        continue
                    if carrier.miniature_root_id is not None:
                        host = {"miniature": carrier.miniature_root}
                    elif carrier.stash_root_id is not None:
                        host = {"stash": self.gang.stash}
                    else:
                        host = {"gang": self.gang}
                elif source.parent_id is not None:
                    parent = self._clone_link(
                        source.parent,
                        assignment_map,
                        preserve_external=preserving_external_anchors,
                    )
                    if parent is None:
                        if source.parent_id in planned:
                            waiting.append(source)
                            continue
                        raise ValueError(
                            "A cloned assignment points to a parent outside its graph."
                        )
                    host = {"parent": parent}
                elif source.miniature_id is not None:
                    miniature = miniature_map.get(source.miniature_id)
                    if miniature is None:
                        raise ValueError(
                            "A cloned assignment has no cloned model host."
                        )
                    host = {"miniature": miniature}
                elif source.stash_id is not None:
                    stash = getattr(self.gang, "stash", None)
                    if stash is None:
                        raise ValueError("A cloned stash assignment needs a stash.")
                    host = {"stash": stash}
                else:
                    host = {"gang": self.gang}
                assignment_map[source.pk] = self._clone_assignment_shell(
                    source,
                    archived=source.archived or source.pk in plan.guards,
                    **host,
                )
                made += 1
            if waiting and not made:
                raise ValueError(
                    "A cloned assignment points to a host outside its graph."
                )
            pending = waiting

        for source in plan.assignments:
            clone = assignment_map[source.pk]
            is_guard = source.pk in plan.guards
            clone.caused_by = self._clone_link(
                source.caused_by,
                assignment_map,
                preserve_external=preserving_external_anchors and not is_guard,
            )
            clone.chosen_for = self._clone_link(
                source.chosen_for,
                assignment_map,
                preserve_external=preserving_external_anchors and not is_guard,
            )
            materialised_for = assignment_map.get(source.materialised_for_id)
            if materialised_for is not None:
                clone.materialised_from_id = source.materialised_from_id
                clone.materialised_for = materialised_for
            if not is_guard and source.miniature_root_id in miniature_map:
                clone.miniature_root = miniature_map[source.miniature_root_id]
            clone.save()
            self._clone_ledger(
                source,
                clone,
                neutral=source.pk in plan.neutral,
                rating_override=rating_overrides.get(source.pk, 0),
                from_advancement=source.pk in from_advancement,
            )

            role = getattr(source, "profile_role", None)
            if role is not None:
                ProfileRole.objects.create(
                    assignment=clone,
                    role=role.role,
                    converted_from_id=role.converted_from_id,
                    preserved_stats=role.preserved_stats,
                )
            ChosenProfileOption.objects.bulk_create(
                [
                    ChosenProfileOption(
                        assignment=clone,
                        default_set=option.default_set,
                    )
                    for option in source.chosen_options.all()
                ]
            )
            counter = getattr(source, "counter_value", None)
            if counter is not None:
                self.open_counter(clone, counter.value)

        from n26.core.weapon_profile_actions import clone_permanent_changes

        clone_permanent_changes(assignment_map)
        for source in plan.miniatures:
            clone = miniature_map[source.pk]
            StatOverride.objects.bulk_create(
                [
                    StatOverride(
                        miniature=clone,
                        statline_type_stat=override.statline_type_stat,
                        value=override.value,
                    )
                    for override in source.stat_overrides.all()
                ]
            )
            for source_set in source.assignment_sets.all():
                cloned_set = AssignmentSet.objects.create(
                    miniature=clone,
                    name=source_set.name,
                )
                cloned_set.assignments.set(
                    assignment_map[assignment.pk]
                    for assignment in source_set.assignments.all()
                    if assignment.pk in assignment_map
                )

        for source_config in plan.print_configs:
            config = PrintConfig.objects.create(
                gang=self.gang,
                name=source_config.name,
                include_header=source_config.include_header,
                include_stash=source_config.include_stash,
                include_notes=source_config.include_notes,
                orientation=source_config.orientation,
            )
            # PrintConfig is already checked. Annotating its many-to-many
            # fields as ManyRelatedObjects is an invalid assignment of
            # ManyToManyField, so the relation methods stay ignored here.
            config.miniatures.set(
                miniature_map[miniature.pk]
                for miniature in source_config.miniatures.all()
                if miniature.pk in miniature_map
            )
            config.assignments.set(
                assignment_map[assignment.pk]
                for assignment in source_config.assignments.all()
                if assignment.pk in assignment_map
            )

        from n26.core.allowances import clone_unused_allowances

        for source in plan.miniatures:
            clone_unused_allowances(self, source, miniature_map[source.pk])

        return _CloneResult(
            primary=miniature_map.get(getattr(plan.primary, "pk", None)),
            assignments=assignment_map,
            miniatures=miniature_map,
        )

    def _clone_link(self, source, assignment_map, *, preserve_external):
        """Map a graph link, retaining a live gang-wide anchor in place."""
        if source is None:
            return None
        if mapped := assignment_map.get(source.pk):
            return mapped
        if (
            preserve_external
            and source.gang_root_id == self.gang.pk
            and source.miniature_root_id is None
            and source.stash_root_id is None
            and not source.archived
        ):
            return source
        return None

    def _clone_assignment_shell(self, source, *, archived=None, **host):
        """Write identity, assignable and host; graph links follow later."""
        from n26.core.models.assignment import ASSIGNABLE_FIELDS

        is_archived = source.archived if archived is None else archived
        assignable = {
            f"{field}_id": getattr(source, f"{field}_id")
            for field in ASSIGNABLE_FIELDS
            if getattr(source, f"{field}_id") is not None
        }
        return Assignment.objects.create(
            cloned_acquired_at=source.cloned_acquired_at or source.created,
            **assignable,
            **host,
            chosen_for_slot_id=source.chosen_for_slot_id,
            chosen_for_offer_id=source.chosen_for_offer_id,
            removes=source.removes,
            archived=is_archived,
            archived_at=_now() if is_archived else None,
        )

    def _clone_ledger(
        self, source, clone, *, neutral=False, rating_override=0, from_advancement=False
    ):
        """Give a cloned assignment a fresh opening and its rating override."""
        from n26.core.cloning import CLONED_RATING_NOTE_PREFIX

        entry = getattr(source, "ledger_entry", None)
        contribution = 0 if entry is None or neutral else entry.rating_contribution
        values = (
            {
                "list_price": 0 if neutral else entry.list_price,
                "discount": 0 if neutral else entry.discount,
                "paid": 0 if neutral else entry.paid,
                # A clone buys a standing snapshot for the same credits. Trade
                # Points belonged to the source's visit, not this acquisition.
                "trade_points": 0,
                "rating_contribution": contribution,
                "reason": entry.reason,
                "bought_from_id": entry.bought_from_id,
                "note": entry.note,
            }
            if entry is not None
            else {
                "list_price": 0,
                "discount": 0,
                "paid": 0,
                "trade_points": 0,
                "rating_contribution": 0,
                "reason": Reason.FREE,
                "bought_from_id": None,
                "note": "",
            }
        )
        if neutral:
            rating_override = 0
        baseline = contribution - rating_override
        if not -(2**31) <= baseline < 2**31:
            raise Refusal(
                "You cannot clone this model. Its base rating without an override "
                "is outside the supported range."
            )
        LedgerEntry.objects.create(
            assignment=clone, cloned_from_advancement=from_advancement, **values
        )
        self.event(
            clone,
            LedgerEvent.Kind.CLONED,
            credits_delta=values["paid"],
            trade_points_delta=values["trade_points"],
            rating_delta=baseline,
        )
        # The difference between two integer contributions can need several deltas.
        while rating_override:
            delta = max(-(2**31), min(2**31 - 1, rating_override))
            self.event(
                clone,
                LedgerEvent.Kind.RATING_SET,
                rating_delta=delta,
                note=f"{CLONED_RATING_NOTE_PREFIX}{baseline}|{baseline + delta}",
            )
            baseline += delta
            rating_override -= delta

    def hire(
        self,
        profile: Profile,
        model_name: str,
        paid: int | None = None,
        owner: User | None = None,
        option: (
            DefaultAssignmentSet
            | list[DefaultAssignmentSet]
            | tuple[DefaultAssignmentSet, ...]
            | None
        ) = None,
        role: HireRole | None = None,
        **kwargs,
    ) -> Miniature:
        """Hire a model: a gang-hosted assignment naming a profile.

        That assignment is the membership — hosted on the gang, pointing
        at the profile, carrying what was paid — and the model points back
        at it. Its ``miniature_root`` says whose membership it is, so the
        profile sets that model's base rating even though the gang is the
        host.

        ``option`` names what was chosen — one set, or a list of sets when
        the profile offers several groups. Omitted, each one-of group's
        default applies and the any-of groups add nothing. The built-ins
        and every chosen set materialise as free assignments hosted on the
        new model and caused by the membership, and the sets' prices fold
        into the membership's line — the items themselves are free, the
        package carries the money.
        """
        if role is not None:
            role = role.resolve(self.actor)
        taken = (
            profile.resolve_selection(option)
            if hasattr(profile, "resolve_selection")
            else []
        )
        if paid is None:
            paid = (
                # ``taken`` resolves to itself, so pricing never re-reads
                # the groups differently from what materialises below.
                profile.price_with(taken)
                if hasattr(profile, "price_with")
                else profile.price
            )
        membership = self.assign(profile, gang=self.gang, paid=paid, **kwargs)
        miniature = Miniature.objects.create(
            name=model_name, owner=owner or self.gang.owner, membership=membership
        )
        # The hire is hosted on the gang but is about this model, so it counts
        # towards the model's rating.
        membership.miniature_root = miniature
        membership.save(update_fields=["miniature_root", "modified"])
        ProfileRole.objects.create(assignment=membership, role=ProfileRole.Role.PRIMARY)
        self.touched(miniature)
        self._record_options(membership, taken)
        if role is not None:
            # Keep the role on this hire even if the same profile is also
            # available for ordinary recruitment.
            anchor = self.assign(role.slot, miniature=miniature, caused_by=membership)
            chosen = self.choose(
                anchor, role.pick, slot=role.slot, rating=0, _defer_stored_effects=True
            )
        self.reconcile_defaults(membership)
        if role is not None:
            self._run_stored_effects(chosen, role.pick)
        from n26.core.allowances import grant_recruitment_allowances

        grant_recruitment_allowances(self, miniature)
        return miniature

    def record_equip_receipt(
        self, request_key: UUID, payload: object, result: object
    ) -> EquipReceipt:
        """Commit a write or confirmation decision with its equipment command."""
        from n26.core.models import EquipReceipt

        if self.actor is None:
            raise ValueError("Equipment receipts require an actor.")
        return EquipReceipt.objects.create(
            gang=self.gang,
            actor=self.actor,
            request_key=request_key,
            payload=payload,
            result=result,
        )

    def record_model_choice_receipt(
        self, request_key: UUID, payload: object, result: object
    ) -> ModelChoiceReceipt:
        """Retain a confirmed model selection inside its write transaction."""
        from n26.core.models import ModelChoiceReceipt

        if self.actor is None:
            raise ValueError("Model choice receipts require an actor.")
        return ModelChoiceReceipt.objects.create(
            gang=self.gang,
            actor=self.actor,
            request_key=request_key,
            payload=payload,
            result=result,
        )

    def starting_kits(self, fighters):
        """Snapshot the original kit so a later replacement can be checked."""
        from collections import defaultdict

        from n26.core.card import hydrate_rows
        from n26.core.models import ChosenProfileOption
        from n26.core.models.assignment import ASSIGNABLE_FIELDS

        selected = defaultdict(list)
        for choice in (
            ChosenProfileOption.objects.filter(
                assignment_id__in=[fighter.membership_id for fighter in fighters]
            )
            .select_related("default_set")
            .order_by("created", "pk")
        ):
            selected[choice.assignment_id].append(
                {
                    "id": str(choice.default_set.pk),
                    "revision": choice.default_set.modified.isoformat(),
                }
            )
        kit = defaultdict(list)
        rows = list(
            Assignment.objects.filter(
                gang_root=self.gang,
                miniature_root__in=list(fighters),
                archived=False,
            ).order_by("created", "pk")
        )
        hydrate_rows(rows)
        for row in rows:
            kind = next(
                field
                for field in ASSIGNABLE_FIELDS
                if getattr(row, field + "_id") is not None
            )
            content = getattr(row, kind)
            kit[row.miniature_root_id].append(
                {
                    "assignment": str(row.pk),
                    "kind": kind,
                    "content": str(content.pk),
                    "revision": content.modified.isoformat(),
                    "parent": str(row.parent_id) if row.parent_id else None,
                    "cause": str(row.caused_by_id) if row.caused_by_id else None,
                }
            )
        return {
            fighter.pk: {
                "sets": selected[fighter.membership_id],
                "assignments": kit[fighter.pk],
            }
            for fighter in fighters
        }

    def record_group_intake(self, source, offer, request_key, payload, hires):
        """Retain the actual starting assignments even if their definitions change."""
        from n26.core.models import GroupIntake, GroupMember
        from n26.flags import GROUP_INTAKES, switched_on

        if not switched_on(GROUP_INTAKES):
            raise Refusal("Group recruitment is not available yet.")
        receipt = GroupIntake.objects.create(
            gang=self.gang,
            source=source,
            group=offer.group,
            actor=self.actor,
            request_key=request_key,
            payload=payload,
            hire_batch=self.batch,
            terms={
                "free": offer.free,
                "temporary": offer.temporary,
                "role": str(offer.role.pick.pk) if offer.role else None,
                "role_slot": str(offer.role.slot.pk) if offer.role else None,
            },
        )
        kits = self.starting_kits(list(hires.values()))
        GroupMember.objects.bulk_create(
            [
                GroupMember(
                    intake=receipt,
                    line_id=line,
                    ordinal=ordinal,
                    membership_id=fighter.membership_id,
                    starting_kit=kits[fighter.pk],
                )
                for (line, ordinal), fighter in hires.items()
            ]
        )
        return receipt

    def record_hire_receipt(
        self,
        request_key: UUID,
        payload: object,
        miniature: Miniature,
        profile_name: str,
    ) -> HireReceipt:
        """Retain the hire result inside the transaction that created it."""
        from n26.core.models import HireReceipt

        if self.actor is None:
            raise ValueError("Hire receipts require an actor.")
        membership = miniature.membership
        entry = getattr(membership, "ledger_entry", None) if membership else None
        return HireReceipt.objects.create(
            gang=self.gang,
            actor=self.actor,
            request_key=request_key,
            payload=payload,
            miniature_key=str(miniature.pk),
            model_name=miniature.name,
            profile_name=profile_name,
            paid=entry.paid if entry is not None else None,
            written=sorted(self.written),
        )

    def found(
        self,
        gang_type: GangType,
        taken: Iterable[DefaultAssignmentSet] = (),
        **kwargs,
    ) -> Assignment:
        """Create the gang's free founding assignment and its built-ins.

        The gang-hosted carrier supplies equipment lists and gang-wide modifiers.
        The gang's budget is stored separately from the founding's ledger entry.
        """
        from n26.core.models import Stash

        founding = self.assign(gang_type, gang=self.gang, paid=0, **kwargs)
        self.gang.founding = founding
        self.gang.save(update_fields=["founding", "modified"])
        Stash.objects.get_or_create(gang=self.gang)
        # Spend founding TP is not opened here. Most gangs never use it, so
        # the owner starts it from the Actions square when they want it.
        self._record_options(founding, taken)
        self.reconcile_defaults(founding, gang=self.gang)
        return founding

    def refound(self, gang_type: GangType) -> Assignment:
        """Change the gang type while preserving the founding's identity and history.

        Update the existing founding assignment so its ledger entry and events
        survive. A gang without a founding uses ordinary founding.

        Refuse if the founding has any caused assignments or recorded option
        selections. This operation does not remove or refund them.
        """
        from n26.core.models import Stash

        # Validate before mutating the instance, which callers may retain
        # after catching a refusal.
        founding = self.gang.founding
        if founding is not None and (
            founding.caused.exists() or founding.chosen_options.exists()
        ):
            raise Refusal(
                f"You cannot change {self.gang}'s type. Its founding type gave "
                "it things, and those would have to be given back first."
            )
        # Keep the gang type and founding assignment consistent.
        self.gang.gang_type = gang_type
        self.gang.save(update_fields=["gang_type", "modified"])
        if founding is None:
            return self.found(gang_type)
        founding.gang_type = gang_type
        founding.save()
        Stash.objects.get_or_create(gang=self.gang)
        self.reconcile_defaults(founding, gang=self.gang)
        return founding

    def rechoose(
        self,
        carrier: Assignment,
        option: (
            DefaultAssignmentSet
            | list[DefaultAssignmentSet]
            | tuple[DefaultAssignmentSet, ...]
            | None
        ) = None,
        note: str = "",
    ) -> Assignment:
        """Replace an assignment's selected option sets and adjust its price.

        Resolve defaults and validate the selection as at acquisition. An unchanged
        selection is a no-op. Refund departing sets and paid descendants; create
        arriving sets as free dependants, retaining the built-ins.

        Apply the price difference to payment, list price and rating on the
        carrier's entry, preserving its discount. Settlement rolls back an
        unaffordable upgrade.
        """
        thing = carrier.assignable
        taken = (
            thing.resolve_selection(option)
            if hasattr(thing, "resolve_selection")
            else []
        )
        recorded = list(carrier.chosen_options.select_related("default_set"))
        before = [row.default_set for row in recorded]
        after_pks = {chosen.pk for chosen in taken}
        before_pks = {chosen.pk for chosen in before}
        if after_pks == before_pks:
            return carrier
        self.require_equipment_change(carrier.miniature_root_id)

        for row in recorded:
            if row.default_set.pk in after_pks:
                continue
            for granted in option_grants(carrier, row.default_set):
                self.refund(
                    granted, note=note or f"No longer takes {row.default_set.name}"
                )
            row.delete()
        arriving = [chosen for chosen in taken if chosen.pk not in before_pks]
        # Founding grants belong to the gang; membership grants belong to
        # its model even though the membership itself is gang-hosted.
        gang = (
            carrier.gang
            if carrier.miniature_root_id is None and carrier.gang_id is not None
            else None
        )
        self._record_options(carrier, arriving)
        # Newly selected sets must recreate kit archived when a previous
        # selection of the same set was removed.
        self.reconcile_defaults(carrier, gang=gang, built_ins=False, fresh=arriving)

        delta = sum(chosen.price for chosen in taken) - sum(
            chosen.price for chosen in before
        )
        if delta:
            entry = getattr(carrier, "ledger_entry", None)
            if entry is not None:
                entry.refresh_from_db()
                if not -(2**31) < entry.rating_contribution + delta < 2**31:
                    raise Refusal(
                        "You cannot take this option. The resulting base rating is outside "
                        "the range -2147483647¢ to 2147483647¢."
                    )
                entry.paid += delta
                entry.list_price += delta
                entry.rating_contribution += delta
                entry.save(
                    update_fields=[
                        "paid",
                        "list_price",
                        "rating_contribution",
                        "modified",
                    ]
                )
            self.event(
                carrier,
                LedgerEvent.Kind.AMENDED,
                credits_delta=delta,
                rating_delta=delta,
                note=note,
            )
        self.touched(carrier.miniature_root)
        return carrier

    def _record_options(self, carrier, taken):
        """Record selected sets before reconciling their members.

        The reconciliation plan reads these records to determine required copies.
        """
        from n26.core.models import ChosenProfileOption

        for chosen in taken:
            ChosenProfileOption.objects.get_or_create(
                assignment=carrier, default_set=chosen
            )

    def reconcile_defaults(
        self,
        carrier: Assignment,
        kinds: tuple[type[Assignable], ...] | None = None,
        gang: Gang | None = None,
        built_ins: bool = True,
        strict: bool = True,
        fresh: Iterable[DefaultAssignmentSet] = (),
        event_kind: str | None = None,
        omit: Iterable[object] = (),
        _chain: tuple[object, ...] = (),
    ) -> ReconcileOutcome:
        """Materialise missing built-ins and selected options for a carrier.

        ``carrier`` is the acquisition assignment, such as a membership or founding.
        Its recorded selections determine the required sets. A copy with matching
        member and carrier provenance satisfies a requirement even when archived,
        preventing automatic replacement of equipment the owner removed. Satisfied
        members never call ``assign`` or repeat stored effects.

        Non-ammunition grants are caused by their carrier and hosted on its model
        or stash root. Pass ``gang`` for gang-hosted carriers without a model,
        such as a founding. Process ammunition after weapons:
        ``gun_member`` identifies an exact weapon copy, while unanchored ammunition
        uses the newest live matching weapon on the host. Missing weapons raise
        content errors during acquisition (``strict``) and become skips during repair.

        A slot member may include a starting pick. Write it through ordinary
        choosing, and preserve an already resolved slot's selection.

        ``kinds`` limits grant kinds, defaulting to the carrier's role. A Legacy
        profile therefore grants lists without duplicating equipment. ``fresh``
        names newly selected sets, for which only live copies satisfy requirements.
        This permits reselecting an option whose previous copies were archived.

        ``event_kind`` overrides the grant event kind, allowing propagation to
        identify catch-up grants. ``omit`` contains member IDs already satisfied
        by another route; record these as skips without creating copies.

        Reconcile every created copy's own built-ins recursively. Each nested
        grant names its immediate carrier, preserving provenance for later
        propagation. Cyclic content raises during strict acquisition and is
        recorded as a skip during repair.
        """
        from n26.core.builtins import (
            ReconcileOutcome,
            copies_of,
            kinds_for,
            plan_defaults,
        )
        from n26.core.models import Reason
        from n26.library.models import Weapon, WeaponProfile

        omitted = set(omit)
        plan = plan_defaults(
            carrier, kinds=kinds, built_ins=built_ins, fresh=fresh, omit=omitted
        )

        miniature = None if gang is not None else carrier.miniature_root
        # One host, passed as its own argument. A dict spread would type every
        # keyword as the union of gang, model and stash.

        created = []
        skipped = []
        ammo = [
            entry
            for entry in plan.entries
            if isinstance(entry.member.assignable, WeaponProfile)
            and entry.member.pk not in omitted
        ]
        for entry in plan.entries:
            member = entry.member
            assignable = member.assignable
            if member.pk in omitted:
                skipped.append((entry, f"{assignable} is already held another way."))
                continue
            if isinstance(assignable, WeaponProfile):
                continue
            if entry.satisfied:
                continue
            assignment = self.assign(
                assignable,
                caused_by=carrier,
                materialised_from=member,
                materialised_for=carrier,
                paid=0,
                reason=Reason.DEFAULT,
                kind=event_kind,
                gang=gang,
                miniature=miniature if gang is None else None,
                # Stashed carriers grant option equipment into the stash.
                stash=None
                if gang is not None or miniature is not None
                else carrier.stash_root,
            )
            created.append(assignment)
            if isinstance(assignable, Weapon):
                self._grant_free_profiles(assignable, assignment)
            elif member.default_pickable_id is not None:
                # Starting picks use the slot's configured destination.
                self._choose_for_slot(assignment, assignable, member.default_pickable)
            elif member.counter_id is not None:
                # A counter opens at its member's amount — Starting XP.
                self.open_counter(assignment, member.amount)

        for entry in ammo:
            if entry.satisfied:
                continue
            member = entry.member
            weapon_profile = member.assignable
            if member.gun_member_id is not None:
                # Anchored ammunition targets the exact live weapon copy recorded for
                # this set member and carrier.
                gun = (
                    copies_of(member.gun_member, carrier, include_archived=False)
                    .order_by("-pk")
                    .first()
                )
            else:
                # Unanchored ammunition may use any matching weapon on the host,
                # including one supplied by another set.
                gun = (
                    Assignment.objects.filter(
                        weapon=weapon_profile.weapon,
                        archived=False,
                        gang_root=carrier.gang_root,
                        miniature_root=carrier.miniature_root,
                    )
                    .order_by("-pk")
                    .first()
                )
            if gun is None:
                if strict:
                    # Ammunition without a matching weapon is invalid content.
                    raise LibraryError(
                        f"{carrier.assignable} grants {weapon_profile}, but "
                        f"nothing it brings is its weapon "
                        f"({weapon_profile.weapon})."
                    )
                why = (
                    f"{weapon_profile} rides a {weapon_profile.weapon} "
                    f"whose copy for this carrier is no longer standing."
                    if member.gun_member_id is not None
                    else f"{weapon_profile} is ammo for "
                    f"{weapon_profile.weapon}, and nothing this "
                    f"carrier's host holds is that weapon."
                )
                skipped.append((entry, why))
                continue
            # The weapon is the cause and host. Provenance still records
            # the set member and carrier that supplied the ammunition.
            created.append(
                self.assign(
                    weapon_profile,
                    parent=gun,
                    caused_by=gun,
                    materialised_from=member,
                    materialised_for=carrier,
                    paid=0,
                    reason=Reason.DEFAULT,
                    kind=event_kind,
                )
            )
        # Reconcile nested built-ins after every copy, including ammunition,
        # has been created.
        chain = (*_chain, carrier.assignable)
        entry_for = {entry.member.pk: entry for entry in plan.entries}
        for assignment in list(created):
            thing = assignment.assignable
            if thing.built_ins_id is None:
                continue
            if thing in chain:
                why = (
                    "Built-ins nest in a circle: "
                    + " → ".join(str(link) for link in (*chain, thing))
                    + "."
                )
                if strict:
                    raise LibraryError(why)
                skipped.append((entry_for[assignment.materialised_from_id], why))
                continue
            nested = self.reconcile_defaults(
                assignment,
                kinds=kinds
                if kinds is not None
                else kinds_for(
                    carrier,
                    entry_for[assignment.materialised_from_id].member.default_set_id,
                ),
                gang=gang,
                strict=strict,
                event_kind=event_kind,
                _chain=chain,
            )
            created.extend(nested.created)
            skipped.extend(nested.skipped)

        return ReconcileOutcome(
            carrier=carrier, plan=plan, created=created, skipped=skipped
        )

    def choose(
        self,
        anchor: Assignment | CampaignAsset,
        chosen: Assignable,
        slot: Slot | None = None,
        offer: OffersChoice | None = None,
        **kwargs,
    ) -> Assignment:
        """Create a free selection linked to the choice that provided it.

        ``anchor`` is the source assignment, or the stored root of a computed
        grant chain. ``slot`` and ``offer`` distinguish multiple choices from
        that source. The selection records ``chosen_for`` and is caused by the
        anchor, so removing the source removes its selection.

        A mismatched assignable kind raises ``NotOnOffer``. Narrowed picklists
        inform the picker without preventing an owner from selecting off-list.

        A campaign holding may anchor a gang-level slot during its current
        ownership period. Such picks reference the holding instead of an
        assignment cause. Acquire ``campaign_operation`` before ``operation``.
        """
        from n26.core import select
        from n26.library.models import Slot
        from n26.library.models.modifier import OffersChoice

        if isinstance(anchor, CampaignAsset):
            if slot is None or offer is not None:
                raise ValueError("A holding choice needs a Slot.")
            self._check_holding_choice(anchor, slot)
            return self._choose_for_slot(anchor, slot, chosen, **kwargs)

        # The object may predate removal of its carrier, including a lost
        # holding's root pick. Never create a new choice below archived state.
        try:
            anchor.refresh_from_db(
                fields=[
                    "archived",
                    "gang_root",
                    "gang",
                    "miniature",
                    "stash",
                    "parent",
                    "miniature_root",
                    "stash_root",
                ]
            )
        except Assignment.DoesNotExist:
            raise Refusal("That choice is no longer available.") from None
        if anchor.archived or anchor.gang_root_id != self.gang.pk:
            raise Refusal("That choice is no longer available.")

        from n26.core.action_records import require_slot_access

        require_slot_access(anchor, record=kwargs.get("action_record"))

        if offer is None:
            # Infer the slot from its assignment when no offer was supplied.
            if slot is None and isinstance(anchor.assignable, Slot):
                slot = anchor.assignable
            if slot is not None:
                return self._choose_for_slot(anchor, slot, chosen, **kwargs)
        if kwargs.get("roll") is not None:
            # Rolls belong to slot tables; supplying one for an offer is a caller error.
            raise ValueError("Only a choice backed by a slot is rolled for.")

        asked = (
            [offer]
            if offer is not None
            else [
                modifier.effect
                for modifier in anchor.assignable.modifiers.all()
                if isinstance(modifier.effect, OffersChoice)
            ]
        )
        matched = [
            effect
            for effect in asked
            if effect.selector().matches(select.matchable(chosen))
        ]
        if not matched:
            raise NotOnOffer(anchor, chosen)
        # Use the offer's destination, defaulting to its bearer. An explicit host
        # selects the recipient of a gang-carried offer scoped to individual models.
        # The cause still links the selection to its source for recursive removal.
        if not any(key in kwargs for key in ("miniature", "gang", "stash", "parent")):
            if any(
                offer.will_be_assigned_to == OffersChoice.WillBeAssignedTo.GANG
                for offer in matched
            ):
                kwargs |= {"gang": anchor.gang or anchor.gang_root}
            else:
                # Resolve the bearer, stash, then gang, matching _choose_for_slot.
                bearer = anchor.miniature or anchor.member_or_none()
                if bearer:
                    kwargs |= {"miniature": bearer}
                elif anchor.stash_id or anchor.stash_root_id:
                    kwargs |= {"stash": anchor.stash or anchor.stash_root}
                else:
                    kwargs |= {"gang": anchor.gang or anchor.gang_root}
        settled = offer or (matched[0] if len(matched) == 1 else None)
        if settled is not None:
            _clear_dismissal(anchor, settled, kwargs)
        return self.assign(
            chosen,
            caused_by=kwargs.pop("caused_by", anchor),
            # Preserve offer identity when an assignment provides multiple choices
            # of the same kind.
            chosen_for_offer=settled,
            paid=0,
            reason=Reason.GRANTED,
            **kwargs,
        )

    def _choose_for_slot(self, anchor, slot, chosen, roll=None, **kwargs):
        """Write a slot selection with its source, destination and optional roll.

        The assignment and slot together identify the choice. Require matching
        slot types, while allowing pickables outside the displayed picklist.

        Use the slot's configured host unless the caller supplies one. A choice
        in the stash keeps its pick with its item so they move together.

        ``roll`` must identify an unused roll for this gang, model and choice.
        Archived picks release their roll. Do not enforce the rolled table result:
        rules can substitute results, and the journal retains both roll and pick.

        Free picks may contribute their pickable's ``rating_contribution``.
        Gang-hosted picks add no rating. An explicit ``rating`` overrides the default.
        """
        from n26.library.models import Pickable, Slot

        if (
            slot.mode == Slot.Mode.TIER_LADDER
            and isinstance(anchor, Assignment)
            and kwargs.get("action_record") is None
        ):
            self.require_equipment_change(anchor.miniature_root_id)
        if roll is not None:
            if roll.kind != LedgerEvent.Kind.ROLLED or roll.slot_id != slot.pk:
                raise Refusal(
                    f"That roll was not made for {slot.choice_label}. "
                    "Roll again for this choice."
                )
            # One standing pick per roll. A pick taken back frees its
            # roll, and the check runs under the gang's lock, so two
            # clicks for one gang are read one after the other.
            if Assignment.objects.filter(roll=roll, archived=False).exists():
                raise Refusal(
                    f"That roll of {roll.roll} has already been applied. "
                    "Roll again for another result."
                )
            kwargs |= {"roll": roll}
        if not isinstance(chosen, Pickable) or chosen.slot_type_id != slot.slot_type_id:
            raise NotOnOffer(
                anchor,
                chosen,
                message=(
                    f"{chosen} cannot be a pick for {slot.choice_label} — "
                    f"that choice takes {slot.slot_type} pickables."
                ),
            )
        holding = isinstance(anchor, CampaignAsset)
        if holding:
            if any(key in kwargs for key in ("miniature", "parent", "stash")):
                raise ValueError("A holding's pick belongs to its gang.")
            kwargs["gang"] = self.gang
        elif not any(key in kwargs for key in ("miniature", "gang", "stash", "parent")):
            if slot.assigned_to == Slot.WillBeAssignedTo.GANG:
                kwargs |= {"gang": anchor.gang or anchor.gang_root}
            else:
                bearer = anchor.miniature or anchor.member_or_none()
                stash = anchor.stash or anchor.stash_root
                if bearer is not None:
                    kwargs |= {"miniature": bearer}
                elif stash is not None:
                    kwargs |= {"stash": stash}
                else:
                    kwargs |= {"gang": anchor.gang or anchor.gang_root}
        if roll is not None:
            # A roll belongs to the card it was made on: this gang's, and
            # the model the pick lands on (or no model, for the gang's
            # own choice). Checked here as well as by the page, so no
            # caller can hand one fighter's roll to another's pick.
            gang = self.gang if holding else anchor.gang or anchor.gang_root
            host = kwargs.get("miniature")
            if roll.gang_id != gang.pk or roll.miniature_id != (
                host.pk if host is not None else None
            ):
                raise Refusal(
                    "That roll was made for a different card. "
                    "Roll again for this choice."
                )
            if roll.campaign_asset_id != (anchor.pk if holding else None) or (
                holding and roll.holding_revision != anchor.ownership_revision
            ):
                raise Refusal(
                    "That roll was made for a different holding. Roll again for this choice."
                )
        if kwargs.get("rating") is None:
            from n26.core.choice_ratings import rating_for_pick

            # Rating is what the models are worth, and a gang-hosted
            # assignment carries none of its own: a pick the gang holds
            # adds nothing, whatever its pickable says.
            kwargs["rating"] = (
                0
                if kwargs.get("gang") is not None
                else rating_for_pick(slot, chosen, record=kwargs.get("action_record"))
            )
        host = kwargs.get("miniature")
        if slot.follows_status:
            if host is None:
                raise ValueError("A status choice belongs to a model.")
            host.refresh_from_db(fields=["status", "status_revision"])
            if roll is not None and roll.status_revision != host.status_revision:
                raise Refusal(
                    "That roll does not match this status change. Roll again for this choice."
                )
            kwargs.setdefault("chosen_for_status_revision", host.status_revision)
        _clear_dismissal(anchor, slot, kwargs)
        if holding:
            kwargs.setdefault("kind", LedgerEvent.Kind.GRANTED)
        picked = self.assign(
            chosen,
            caused_by=kwargs.pop("caused_by", None if holding else anchor),
            chosen_for=None if holding else anchor,
            chosen_for_slot=slot,
            chosen_for_holding=anchor if holding else None,
            chosen_for_holding_revision=anchor.ownership_revision if holding else None,
            paid=0,
            reason=Reason.GRANTED,
            **kwargs,
        )
        record = kwargs.get("action_record")
        if record is not None:
            context = record.recorded_ratings.get(
                str(slot.pk),
                {
                    "override": slot.pick_rating_override,
                    "picks": {},
                },
            )
            record.recorded_ratings = {
                **record.recorded_ratings,
                str(slot.pk): {
                    **context,
                    "picks": {
                        **context["picks"],
                        str(chosen.pk): picked.ledger_entry.rating_contribution,
                    },
                },
            }
            record.save(update_fields=["recorded_ratings", "modified"])
        return picked

    def _check_holding_choice(self, holding, slot):
        """Revalidate a holding while its campaign and gang are locked.

        Callers take campaign_operation before operation, matching every
        ownership writer. A submitted ownership revision never follows an
        asset into a new holding period.
        """
        current = (
            CampaignAsset.objects.select_related("holder", "campaign")
            .filter(pk=holding.pk)
            .first()
        )
        holder = None if current is None else current.holder
        if (
            current is None
            or holder is None
            or not holder.playing
            or holder.gang_id != self.gang.pk
            or current.campaign.archived
            or current.ownership_revision != holding.ownership_revision
        ):
            raise Refusal(
                "You cannot choose for this holding. Its ownership has changed."
            )
        if not any(
            choice.slot.pk == slot.pk for choice in self._holding_choices(current)
        ):
            raise Refusal("That choice is no longer available for this holding.")

    def remove_holding_picks(self, holding: CampaignAsset) -> None:
        """Archive one ownership period's picks through ordinary removal."""
        from n26.core.alliances import release_appointment

        release_appointment(self, holding)
        roots = Assignment.with_assignables(
            Assignment.objects.filter(
                gang_root=self.gang,
                chosen_for_holding=holding,
                chosen_for_holding_revision=holding.ownership_revision,
                archived=False,
            )
        ).order_by("created", "pk")
        for pick in roots:
            self.remove(pick)

    def replace_slot_pick(
        self,
        anchor,
        slot,
        chosen,
        *,
        previous_pick,
        miniature,
        action_record,
        roll=None,
        rating=None,
    ):
        """Archive one slot pick and retain exact before/after provenance."""
        anchor, miniature = _slot_context_under_the_lock(
            self.gang,
            anchor,
            slot,
            miniature,
            "That augmentation has changed. Review it again.",
        )
        if previous_pick is not None:
            previous_pick = _under_the_lock(previous_pick)
            if (
                previous_pick.archived
                or previous_pick.gang_root_id != self.gang.pk
                or previous_pick.chosen_for_id != anchor.pk
                or previous_pick.chosen_for_slot_id != slot.pk
                or previous_pick.miniature_root_id != miniature.pk
            ):
                raise Refusal("That augmentation has changed. Review it again.")
            self.remove(
                previous_pick,
                action_record=action_record,
                before_pick=previous_pick,
            )
        replacement = None
        if chosen is not None:
            replacement = self.choose(
                anchor,
                chosen,
                slot=slot,
                miniature=miniature,
                action_record=action_record,
                roll=roll,
                rating=rating,
            )
        if replacement is not None or previous_pick is not None:
            self.event(
                replacement or previous_pick,
                LedgerEvent.Kind.AMENDED,
                action_record=action_record,
                before_pick=previous_pick,
                after_pick=replacement,
            )
        return replacement

    def restore_slot_pick(
        self,
        anchor,
        slot,
        *,
        restore_pick,
        replacing,
        miniature,
        action_record,
    ):
        """Restore the exact archived pick replaced by an earlier action."""
        message = "That augmentation has changed and cannot be restored."
        anchor, miniature = _slot_context_under_the_lock(
            self.gang,
            anchor,
            slot,
            miniature,
            message,
        )
        restore_pick = _under_the_lock(restore_pick)
        replacing = _under_the_lock(replacing)
        if (
            not restore_pick.archived
            or replacing.archived
            or restore_pick.gang_root_id != self.gang.pk
            or replacing.gang_root_id != self.gang.pk
            or restore_pick.chosen_for_id != anchor.pk
            or restore_pick.chosen_for_slot_id != slot.pk
            or replacing.chosen_for_id != anchor.pk
            or replacing.chosen_for_slot_id != slot.pk
            or restore_pick.miniature_root_id != miniature.pk
            or replacing.miniature_root_id != miniature.pk
            or Assignment.objects.filter(
                chosen_for=anchor,
                chosen_for_slot=slot,
                archived=False,
            )
            .exclude(pk=replacing.pk)
            .exists()
        ):
            raise Refusal(message)
        self.remove(
            replacing,
            action_record=action_record,
            before_pick=replacing,
        )
        restore_pick.unarchive()
        self.touched(miniature)
        self.event(
            restore_pick,
            LedgerEvent.Kind.AMENDED,
            action_record=action_record,
            before_pick=replacing,
            after_pick=restore_pick,
        )
        return restore_pick

    def add_legacy_profile(self, miniature, profile, **kwargs):
        """Associate a Legacy profile with a model and grant its equipment lists.

        The association grants no weapons, subtypes or other default equipment.
        """
        assignment = self.assign(profile, miniature=miniature, **kwargs)
        ProfileRole.objects.create(assignment=assignment, role=ProfileRole.Role.LEGACY)
        # The Legacy role narrows what reconciling grants to the lists
        # alone (``n26.core.builtins.kinds_for``), so it is written first.
        self.reconcile_defaults(assignment)
        return assignment

    def give_weapon(
        self,
        miniature: Miniature,
        weapon: Weapon,
        paid: int = 0,
        free_profiles: bool = True,
        **kwargs,
    ) -> Assignment:
        """Assign a weapon to a model, copying its free profiles onto it
        and materialising what it has built in."""
        self.require_equipment_change(miniature.pk)
        assignment = self.assign(weapon, miniature=miniature, paid=paid, **kwargs)
        if free_profiles:
            self._grant_free_profiles(weapon, assignment)
        if weapon.built_ins_id is not None:
            self.reconcile_defaults(assignment)
        return assignment

    def _grant_free_profiles(self, weapon, assignment, sold_separately=frozenset()):
        """Grant a weapon's free profiles on every acquisition path.

        Exclude ``sold_separately`` profile IDs, which the purchase's listing
        prices independently. Including them would grant paid ammunition for free
        and duplicate it when subsequently bought.
        """
        for profile in weapon.profiles.filter(price=0):
            if profile.pk in sold_separately:
                continue
            self.assign(
                profile,
                parent=assignment,
                caused_by=assignment,
                paid=0,
                reason=Reason.DEFAULT,
            )

    def buy(
        self,
        holder: Miniature | Assignment | Stash,
        line=None,
        *,
        thing: Assignable | None = None,
        entry=None,
        paid: int | None = None,
        trade_points: int | None = None,
        activity: Activity | None = None,
        option: (
            DefaultAssignmentSet
            | list[DefaultAssignmentSet]
            | tuple[DefaultAssignmentSet, ...]
            | None
        ) = None,
        **kwargs,
    ) -> Assignment:
        """Buy an assignable using listing defaults or explicit purchase terms.

        ``line`` supplies the item, effective credits, Trade Points and source
        entry; callers may override those values. Without a line, ``thing`` and
        an explicit price support off-list purchases.

        ``option`` selects option sets. Materialise these and built-ins as
        purchase dependants. Compose the price from the item's base or listing
        override, built-ins and selected sets.

        ``activity`` identifies the allowance charged, or None for an untracked
        purchase. Record the buyer so model-specific spending remains attributed
        when equipment moves.

        ``holder`` may be a model, stash or parent assignment. A weapon keeps
        its free profiles in the stash; paid ammunition attaches to its weapon.
        """
        from n26.core.models import Activity, Assignment, Stash
        from n26.library.models import Weapon
        from n26.library.models.collection import price_of

        host_stash: Stash | None = None
        host_parent: Assignment | None = None
        host_miniature: Miniature | None = None
        if isinstance(holder, Stash):
            # Stash purchases do not spend a model's allowance.
            host_stash, buyer = holder, None
        elif isinstance(holder, Assignment):
            # Charge paid ammunition to the model carrying its weapon.
            host_parent, buyer = holder, holder.miniature_root
        else:
            host_miniature, buyer = holder, holder

        if buyer is not None:
            self.require_equipment_change(buyer.pk)
        if activity is not None and activity.kind in (
            Activity.Kind.FOUNDING,
            Activity.Kind.HIRE_TIME,
        ):
            from n26.core.founding import personal_activity_for

            active = (
                personal_activity_for(self.gang, buyer) if buyer is not None else None
            )
            if active is None or active.pk != activity.pk:
                raise Refusal(
                    "This spending action has changed. Reload the page before buying."
                )

        if line is not None:
            thing = line.thing
            entry = line.entry if entry is None else entry
            if trade_points is None and line.charges_trade_points:
                trade_points = line.trade_points
        elif entry is not None and thing is None:
            thing = entry.assignable
        if thing is None:
            raise ValueError("Buying needs a browsed line or a thing.")

        # hasattr does not recover the method's type.
        taken = (
            thing.resolve_selection(option)  # ty: ignore[not-callable]
            if hasattr(thing, "resolve_selection")
            else []
        )
        if paid is None:
            if hasattr(thing, "price_with"):
                # Entry overrides replace only the item's base price.
                override = entry.price_override if entry is not None else None
                paid = thing.price_with(taken, base=override)  # ty: ignore[not-callable]
            elif line is not None:
                paid = line.credits
            else:
                paid = price_of(thing, entry).credits
        if trade_points is None:
            trade_points = 0

        bought = self.assign(
            thing,
            paid=paid,
            trade_points=trade_points,
            bought_from=entry,
            activity=activity,
            # Attribute a buyer only when an activity allowance was used.
            spent_by=buyer if activity is not None else None,
            stash=host_stash,
            parent=host_parent,
            miniature=host_miniature,
            **kwargs,
        )
        if isinstance(thing, Weapon):
            self._grant_free_profiles(
                thing, bought, sold_separately=_sold_separately(line, entry, thing)
            )
        if hasattr(thing, "resolve_selection"):
            self._record_options(bought, taken)
        # Skip reconciliation queries when there are no built-ins or
        # selected option sets.
        if getattr(thing, "built_ins_id", None) is not None or taken:
            self.reconcile_defaults(bought)
        return bought

    def select(
        self, miniature: Miniature, thing: Assignable, note: str = ""
    ) -> Assignment:
        """Grant an earned skill or power and record its reference rating.

        No credits move. The assignment has no cause, so removing a profile or
        other source of access to its collection does not remove the selection.
        """
        from n26.library.models.collection import price_of

        return self.assign(
            thing,
            miniature=miniature,
            paid=0,
            rating=price_of(thing).credits,
            reason=Reason.REWARD,
            note=note,
        )

    def roll(
        self,
        slot,
        *,
        miniature=None,
        campaign_asset=None,
        rolled=None,
        rng=None,
        note="",
        dice=None,
        action_record=None,
    ):
        """Record a choice's table roll before a result is selected.

        The event identifies the gang, model and slot so a subsequent selection
        can validate its origin. ``rolled`` supplies a manual result and must be
        valid for the die. ``rng`` allows deterministic tests.

        A slot without a roll table raises a caller error.
        """
        from n26.library.models import Dice

        if campaign_asset is not None:
            if miniature is not None:
                raise ValueError("A holding roll belongs to the gang.")
            self._check_holding_choice(campaign_asset, slot)
        picklist = slot.picklist
        if not picklist.dice:
            raise ValueError(f"{slot.choice_label} is not rolled for.")
        configured_dice = Dice(picklist.dice)
        if dice is not None and Dice(dice) != configured_dice:
            raise Refusal(
                f"{slot.choice_label} uses a {configured_dice.label}, not a "
                f"{Dice(dice).label}."
            )
        dice = configured_dice
        if rolled is None:
            rolled = Dice.roll(dice, rng)
        elif rolled not in Dice.rolls(dice):
            raise FieldRefusal("rolled", f"You cannot roll {rolled} on a {dice.label}.")
        else:
            note = note or ROLL_ENTERED
        status_revision = None
        if slot.follows_status:
            if miniature is None:
                raise ValueError("A status choice belongs to a model.")
            miniature.refresh_from_db(fields=["status_revision"])
            status_revision = miniature.status_revision
        return self.event(
            campaign_asset if campaign_asset is not None else miniature,
            LedgerEvent.Kind.ROLLED,
            holding_revision=campaign_asset.ownership_revision
            if campaign_asset
            else None,
            status_revision=status_revision,
            roll=rolled,
            dice=dice.value,
            slot=slot,
            note=note,
            action_record=action_record,
        )

    def track_progression_counter(self, fighter, counter_id):
        from n26.core.allowances import track_progression_counter

        return track_progression_counter(self, fighter, counter_id)

    def carry_duplicate_counter(self, retained, duplicate):
        """Preserve a higher existing balance without awarding a second rank."""
        from n26.core.models import CounterValue

        if (
            retained.gang_root_id != self.gang.pk
            or duplicate.gang_root_id != self.gang.pk
            or retained.miniature_root_id != duplicate.miniature_root_id
            or retained.stash_root_id != duplicate.stash_root_id
            or not retained.counter_id
            or retained.counter_id != duplicate.counter_id
        ):
            raise ValueError("Counter copies must belong to the same holder.")
        balances = dict(
            CounterValue.objects.filter(
                assignment_id__in=[retained.pk, duplicate.pk]
            ).values_list("assignment_id", "value")
        )
        change = balances.get(duplicate.pk, 0) - balances.get(retained.pk, 0)
        if change > 0:
            self._record_tally(retained, change, "Duplicate counter repair")

    def tally(self, assignment, change, note="", **event_fields):
        """Change a counter, respecting its minimum, and journal the actual movement.

        ``change`` is signed. ``note`` supplies the reason for the adjustment.
        """
        from n26.core.allowances import grant_rank_allowances
        from n26.library.standard_content import XP_COUNTER

        if (
            change > 0
            and not event_fields.get("reversal_of")
            and assignment.miniature_root_id
            and assignment.counter.name.casefold() == XP_COUNTER.casefold()
            and str(assignment.miniature_root_id) in self._xp_restricted
        ):
            raise Refusal("This model cannot earn XP in this role.")

        before, after = self._record_tally(assignment, change, note, **event_fields)
        grant_rank_allowances(self, assignment, before, after)
        return after

    def _record_tally(self, assignment, change, note, **event_fields):
        from n26.core.models import CounterValue, LedgerEvent

        try:
            held = CounterValue.objects.get(assignment=assignment)
        except CounterValue.DoesNotExist:
            held = self.open_counter(assignment, 0)
        before = held.value
        held.value = max(assignment.counter.minimum, held.value + change)
        held.save(update_fields=["value", "modified"])
        # Record the actual movement after applying the counter's minimum.
        moved = f"{held.value - before:+d} → {held.value}"
        amounts = (
            {
                "counter_before": before,
                "counter_delta": held.value - before,
                "counter_after": held.value,
            }
            if self.counter_tracking_active
            else {}
        )
        self.event(
            assignment,
            LedgerEvent.Kind.TALLIED,
            note=_movement_note(moved, note),
            **amounts,
            **event_fields,
        )
        return before, held.value

    def record_action_roll(
        self,
        record,
        configured,
        request_key,
        *,
        rolled=None,
        rng=None,
        decline_promotion=False,
        previous_roll=None,
    ):
        from n26.core.advancements import record_action_roll

        return self._action_call(
            record_action_roll,
            record,
            configured=configured,
            request_key=request_key,
            rolled=rolled,
            rng=rng,
            decline_promotion=decline_promotion,
            previous_roll=previous_roll,
        )

    def record_skill_roll(
        self,
        record,
        configured,
        request_key,
        *,
        pickable_id,
        skill_set_id,
        rolled=None,
        rng=None,
    ):
        from n26.core.advancements import record_skill_roll

        return self._action_call(
            record_skill_roll,
            record,
            configured=configured,
            request_key=request_key,
            pickable_id=pickable_id,
            skill_set_id=skill_set_id,
            rolled=rolled,
            rng=rng,
        )

    def start_action(
        self,
        fighter: Miniature,
        action: Action,
        request_key: UUID,
        allowance: object | None = None,
        *,
        select_single: bool = False,
    ) -> ActionRecord:
        """Start or resume one idempotent fighter action use."""
        from n26.core.action_records import start_action

        return start_action(
            self,
            fighter,
            action,
            request_key,
            allowance=allowance,
            select_single=select_single,
        )

    def review_action(self, record, *, outcome, terms=None):
        """Capture the exact terms and balances offered for confirmation."""
        from n26.core.action_records import review_action

        return self._action_call(review_action, record, outcome=outcome, terms=terms)

    def save_action_choices(self, record, *, outcome, terms):
        """Persist incomplete typed choices so a draft resumes at the same step."""
        from n26.core.action_records import save_action_choices

        return self._action_call(
            save_action_choices, record, outcome=outcome, terms=terms
        )

    def complete_action(self, record, *, revision, review, outcome, table_dice=""):
        """Verify and atomically pay for and apply a reviewed action use."""
        from n26.core.action_records import complete_action

        return self._action_call(
            complete_action,
            record,
            revision=revision,
            review=review,
            outcome=outcome,
            table_dice=table_dice,
        )

    def cancel_action(self, record: ActionRecord) -> ActionRecord:
        """Cancel an unpaid action draft."""
        from n26.core.action_records import cancel_action

        return self._action_call(cancel_action, record)

    def apply_allowance_by_hand(self, fighter, action, request_key, allowance=None):
        """Settle an unused earned use the player applied outside Gyrinx."""
        from n26.core.action_records import start_action

        return start_action(
            self, fighter, action, request_key, allowance=allowance, by_hand=True
        )

    def apply_action_by_hand(self, record):
        """Settle a started earned-use flow the player applied outside Gyrinx."""
        from n26.core.action_records import apply_action_by_hand

        return self._action_call(apply_action_by_hand, record)

    def reopen_action(self, record):
        """Undo applied by hand, so the earned use is waiting again."""
        from n26.core.action_records import reopen_action

        return self._action_call(reopen_action, record)

    def undo_action(self, record, *, expected):
        """Undo an earned advancement and resume its original flow."""
        from n26.core.action_records import undo_action

        return self._action_call(undo_action, record, expected=expected)

    def review_action_correction(self, record, *, terms):
        """Capture exact completed-result state before a safe correction."""
        from n26.core.action_records import review_action_correction

        return self._action_call(review_action_correction, record, terms=terms)

    def correct_action(self, record, *, revision, review, terms):
        """Correct a completed typed result without replaying its payment."""
        from n26.core.action_records import correct_action

        return self._action_call(
            correct_action, record, revision=revision, review=review, terms=terms
        )

    def _action_call(self, handler, record, **kwargs):
        from n26.core.cycle_context import CycleContext
        from n26.core.models import ActionRecord

        stored = (
            ActionRecord.objects.select_related("cycle")
            .filter(pk=record.pk, gang=self.gang)
            .first()
        )
        if stored is None:
            raise Refusal("That action use does not belong to this gang.")
        context = CycleContext.from_cycle(stored.cycle) if stored.cycle_id else None
        if (
            stored.state == ActionRecord.State.STARTED
            and self.cycle_context is not None
            and self.cycle_context != context
        ):
            raise Refusal("This action draft belongs to a different cycle.")
        if context and not self.cycle_tracking_active:
            raise Refusal("Cycle tracking is not available to this account.")
        previous, self.cycle_context = self.cycle_context, context
        try:
            return handler(self, record, **kwargs)
        finally:
            self.cycle_context = previous

    def open_counter(self, assignment, value):
        """Store an opening balance, journalling it once tracking is active."""
        from n26.core.models import CounterValue, LedgerEvent

        if (
            self.counter_tracking_active
            and LedgerEvent.objects.filter(
                assignment=assignment, counter_before__isnull=False
            ).exists()
        ):
            raise Refusal(
                "You cannot edit this counter. "
                "Its value is missing, but its history already exists."
            )
        value = max(assignment.counter.minimum, value)
        held = CounterValue.objects.create(assignment=assignment, value=value)
        if self.counter_tracking_active:
            self.event(
                assignment,
                LedgerEvent.Kind.COUNTER_OPENED,
                counter_before=0,
                counter_delta=value,
                counter_after=value,
            )
        return held

    def reassign(
        self,
        assignment: Assignment,
        to: Miniature | Assignment | Stash,
        *,
        action_record: ActionRecord | None = None,
    ) -> Assignment:
        """Redistribute equipment without transferring earned augmentations.

        Lifecycle operations use ``move`` directly so death, ransom and
        promotion can still leave equipment in the stash.
        """
        from n26.core.models import Assignment, Miniature
        from n26.core.tier_choices import augmentation_bound_items

        destination_fighter_id = (
            to.pk
            if isinstance(to, Miniature)
            else (to.miniature_root_id if isinstance(to, Assignment) else None)
        )
        self.require_equipment_change(
            assignment.miniature_root_id, destination_fighter_id
        )
        if (
            assignment.miniature_root_id is None
            or assignment.miniature_root_id != destination_fighter_id
        ) and augmentation_bound_items([assignment, *subtree(assignment)]):
            raise Refusal(
                f"You cannot reassign {assignment.assignable}. "
                "It has earned augmentations that cannot be transferred."
            )

        return self.move(assignment, to, action_record=action_record)

    def move(
        self,
        assignment: Assignment,
        to: Miniature | Assignment | Stash,
        note: str = "",
        *,
        action_record: ActionRecord | None = None,
    ) -> Assignment:
        """Move an assignment and its subtree without repricing them.

        ``to`` may be a model, stash or parent assignment, such as a weapon
        receiving an accessory. Recompute denormalised roots and record a MOVED
        event. Weapon profiles cannot be detached from their weapon.
        """
        from n26.core.models import Assignment, LedgerEvent, Miniature, Stash
        from n26.core.owned import is_detachable

        parent = assignment.parent
        if parent is not None and not is_detachable(assignment.assignable):
            raise Refusal(
                f"{assignment.assignable} is part of "
                f"{parent.assignable} — move that instead."
            )
        self.touched(assignment.miniature_root)
        # Sibling grants use the carrier's root host, including a weapon's
        # bearer when the carrier is an accessory.
        was_on = (assignment.miniature_root_id, assignment.stash_root_id)
        assignment.gang = None
        assignment.miniature = assignment.stash = assignment.parent = None
        if isinstance(to, Stash):
            assignment.stash = to
        elif isinstance(to, Miniature):
            assignment.miniature = to
        elif isinstance(to, Assignment):
            # Parent cycles prevent denormalised roots from being derived.
            if to.pk == assignment.pk or any(
                row.pk == to.pk for row in subtree(assignment)
            ):
                raise ValueError("Cannot attach something to itself.")
            assignment.parent = to
        else:
            raise ValueError(f"Cannot move something onto {to!r}.")
        assignment.save()
        # Move sibling grants only when they shared the carrier's old
        # host. Gang-held picks stay on the gang; attached parts derive
        # their new roots from the carrier.
        if isinstance(to, Assignment):
            host = (to.miniature_root, to.stash_root)
        else:
            host = (assignment.miniature, assignment.stash)
        for row in subtree(assignment):
            if (
                row.parent_id is None
                and row.gang_id is None
                and (row.miniature_id, row.stash_id) == was_on
            ):
                row.miniature, row.stash = host
            row.save()  # roots re-derive from the parent chain
        self.touched(assignment.miniature_root)
        self.event(
            assignment, LedgerEvent.Kind.MOVED, note=note, action_record=action_record
        )
        return assignment

    def buy_weapon_profile(
        self,
        weapon_assignment: Assignment,
        weapon_profile: WeaponProfile,
        **kwargs,
    ) -> Assignment:
        """Buy an extra, paid profile for a weapon already assigned."""
        self.require_equipment_change(weapon_assignment.miniature_root_id)
        return self.assign(
            weapon_profile,
            parent=weapon_assignment,
            paid=weapon_profile.price,
            **kwargs,
        )

    # --- boundary --------------------------------------------------------

    def settle(self) -> None:
        """Recompute touched ratings and the gang's available credits.

        Refuse rating overflow or overspend so the transaction rolls back all
        assignments, payments and events.
        """

        def repin_rating(thing):
            rating = thing.recompute_rating()
            if not -(2**31) <= rating < 2**31:
                raise Refusal(
                    "You cannot make this change. The resulting rating is outside "
                    "the range -2147483648¢ to 2147483647¢."
                )
            thing.rating = rating
            thing.save(update_fields=["rating", "modified"])

        # Check the current rows under the gang lock, including transfers off
        # stale bearers. A correction must have restored its subject by now.
        if self._removed_picks:
            from n26.core.alliances import protect_choices

            protect_choices(self.gang, self._removed_picks)
        affected = (
            (self._event_models | self._miniatures.keys())
            - self._departures
            - self._retired_members
        )
        if (
            affected
            and Miniature.objects.filter(pk__in=affected, status=Status.LEFT).exists()
        ):
            raise Refusal(
                "This model has left the gang. Correct the original departure first."
            )
        for miniature in self._miniatures.values():
            repin_rating(miniature)
        if self.gang is not None:
            # The gang instance may outlive this operation; invalidate its cached
            # activities after an opening or closing.
            self.gang.forget_open_activities()
            stash = getattr(self.gang, "stash", None)
            if stash is not None:
                repin_rating(stash)
            repin_rating(self.gang)
            remaining = self.gang.recompute_credits()
            if remaining is not None and remaining < 0:
                raise NotEnoughCredits(self.gang, shortfall=-remaining)
            self.gang.repin_credits()
            if self._card_status_changes and self.gang.card_layout.get("order"):
                from n26.core.casualties import change_status

                layout = self.gang.card_layout
                for key, dead in self._card_status_changes:
                    change_status(layout, key, dead)
                self.arrange_cards(layout)


def _budget_word(credits):
    """A budget as the history says it: a figure, or no ceiling at all."""
    return "unlimited" if credits is None else f"{credits}¢"


def _reason_for(paid, caused_by):
    """Classify an acquisition by its cause and payment.

    A caused assignment is granted even when its paid amount is zero.
    """
    if caused_by is not None:
        return Reason.GRANTED
    return Reason.BOUGHT if paid else Reason.FREE


def _kind_for(paid, caused_by):
    if paid:
        return LedgerEvent.Kind.PURCHASED
    return LedgerEvent.Kind.GRANTED if caused_by is not None else LedgerEvent.Kind.ADDED


def _now():
    from django.utils import timezone

    return timezone.now()


def _under_the_lock(assignment):
    """Reload an assignment and ledger entry after acquiring the gang lock.

    The caller may have loaded the assignment before another operation
    archived or refunded it. Removal methods check the fresh archive state
    to prevent duplicate refunds or sales. Descendants are queried afresh.
    """
    from n26.core.models import Assignment

    return Assignment.objects.select_related("ledger_entry").get(pk=assignment.pk)


def _slot_context_under_the_lock(gang, anchor, slot, miniature, message):
    """Reload and prove a slot edit belongs to the operation's gang."""
    anchor = _under_the_lock(anchor)
    miniature = Miniature.objects.select_related("membership").get(pk=miniature.pk)
    membership = miniature.membership if miniature.membership_id else None
    if (
        anchor.archived
        or anchor.gang_root_id != gang.pk
        or anchor.slot_id != slot.pk
        or anchor.miniature_root_id != miniature.pk
        or membership is None
        or membership.archived
        or membership.gang_id != gang.pk
    ):
        raise Refusal(message)
    return anchor, miniature


def subtree(assignment: Assignment, *, preserve=()) -> list[Assignment]:
    """Everything hanging off an assignment: its children and what it caused."""
    found = {}
    frontier = [assignment]
    while frontier:
        current = frontier.pop()
        for related in [*current.children.all(), *current.caused.all()]:
            if related.pk not in found and related.pk not in preserve:
                found[related.pk] = related
                frontier.append(related)
    return list(found.values())


def _sold_separately(line, entry, weapon):
    """Return this weapon's profile IDs priced separately by the listing.

    A collection entry uses its collection's profile entries; a swept line
    uses its parts. Without a listing, return no exclusions from the free profiles.
    """
    from n26.library.models import CollectionEntry, WeaponProfile

    if entry is not None:
        return set(
            CollectionEntry.objects.filter(
                collection_id=entry.collection_id,
                weapon_profile__weapon=weapon,
            ).values_list("weapon_profile_id", flat=True)
        )
    if line is not None:
        return {
            part.thing.pk
            for part in getattr(line, "parts", ())
            if isinstance(part.thing, WeaponProfile)
            and part.thing.weapon_id == weapon.pk
        }
    return frozenset()


def _clear_dismissal(anchor, identity, kwargs):
    """Clear the resolved choice's dismissal on its displayed host.

    Use the explicit recipient, carrier's model or root, then the gang host.
    Holding choices use their holding and slot identity instead.
    """
    from n26.core.models import DismissedOffer
    from n26.core.models.dismissed_offer import GANG_SLOT_HOST

    if isinstance(anchor, CampaignAsset):
        from n26.core.models.dismissed_offer import holding_slot_key

        DismissedOffer.objects.filter(
            gang=kwargs["gang"], slot_key=holding_slot_key(anchor, identity.pk)
        ).delete()
        return

    bearer = (
        kwargs.get("miniature")
        or anchor.miniature
        or anchor.member_or_none()
        or anchor.miniature_root
    )
    DismissedOffer.clear(
        anchor.gang or anchor.gang_root,
        host=str(bearer.pk) if bearer is not None else GANG_SLOT_HOST,
        anchor=anchor,
        identity=identity,
        status_revision=kwargs.get("chosen_for_status_revision"),
    )


def _hold(*gangs):
    """Lock all participating gangs in primary-key order until transaction end.

    All player-data writers acquire these locks before modifying assignments
    or totals. Consistent ordering prevents opposite-direction transfers from
    deadlocking on the same gangs.
    """
    from n26.core.models import Gang

    pks = sorted({gang.pk for gang in gangs if gang is not None and gang.pk})
    list(Gang.objects.select_for_update().filter(pk__in=pks).order_by("pk"))


def clone_gang(
    source: Gang, *, name: str, owner: User, actor: User | None = None
) -> Gang:
    """Create an independent snapshot of one live gang.

    The source is locked while its plan is read.  A clone carries current
    possessions and current cash, not the source's past acts, campaign, or an
    open Visit Trading Post activity.
    """
    from n26.core.cloning import clone_event_note, plan_gang_clone
    from n26.core.models import Gang, Stash
    from n26.write_pause import write_guard

    with transaction.atomic(), write_guard():
        locked = (
            Gang.objects.select_for_update()
            .filter(pk=source.pk, archived=False)
            .first()
        )
        if locked is None:
            raise Refusal("That gang can no longer be cloned.")
        source = locked
        plan = plan_gang_clone(source)
        remaining = source.recompute_credits()
        opening_budget = (
            None if source.starting_credits is None else remaining + plan.copied_spend
        )
        clone = Gang.objects.create(
            name=name,
            gang_type=source.gang_type,
            owner=owner,
            starting_credits=opening_budget,
            credits=opening_budget or 0,
            colour=source.colour,
            notes=source.notes,
            lore=source.lore,
            image=source.image.name,
        )
        Stash.objects.create(gang=clone)
        with operation(clone, actor=actor) as op:
            result = op._materialise_clone_plan(plan)
            clone.founding = result.assignments.get(source.founding_id)
            clone.save(update_fields=["founding", "modified"])
            op.event(None, LedgerEvent.Kind.CLONED, note=clone_event_note(source.name))
        return clone


@contextmanager
def operation(
    gang: Gang | None,
    actor: User | None = None,
    batch: UUID | None = None,
    also: Iterable[Gang | None] = (),
    post_battle_revision: PostBattleRevision | None = None,
    cycle_context: CycleContext | None = None,
) -> Generator[Operation]:
    """Run player-data writes atomically and recompute cached totals on exit.

    ``also`` includes every other gang to be modified, such as a transfer
    recipient, so their locks are acquired together in primary-key order.
    None is skipped, so a ransom paid outside Gyrinx can name no recipient.
    A new ``cycle_context`` locks its campaign before those gangs. Existing
    action lifecycle steps read their pinned context without taking that lock.
    """
    op = Operation(
        gang,
        actor=actor,
        batch=batch,
        post_battle_revision=post_battle_revision,
        cycle_context=cycle_context,
    )
    from n26.write_pause import write_guard

    with transaction.atomic(), write_guard():
        selected = None
        if cycle_context is not None:
            from n26.core.cycle_context import (
                CycleContext,
                lock_campaign,
                require_membership,
            )

            selected = lock_campaign(cycle_context, actor)
            op.cycle_context = CycleContext.from_cycle(selected)
        if gang is not None and gang.pk is not None:
            _hold(gang, *also)
            # Refresh values loaded before locking so concurrent submissions
            # use the preceding operation's committed state.
            gang.refresh_from_db(fields=["starting_credits", "card_layout"])
            gang.forget_open_activities()
        if selected is not None:
            require_membership(selected, gang)
        yield op
        op.settle()

"""Keep paid choices on the alliance workflow and identify each delegate."""

from collections import Counter
from dataclasses import dataclass

from django.db.models import Exists, OuterRef, Q
from django.urls import reverse

from n26 import flags
from n26.core.models import Assignment, GroupIntake, GroupMember
from n26.core.models.alliance import AllianceAgreement
from n26.core.status import INACTIVE
from n26.library.models import AllianceOffer, AllianceTerms, Dice, PicklistMember


def managed_terms(picklist_id):
    """Legacy choices stay free until publication unless reserved for payment.

    Staged additions to the same list must never be free previews of paid allies.
    """
    staged_member = Q(pick__listed_on__staged=True, pick__listed_on__archived=False)
    if picklist_id is not None:
        staged_member &= Q(pick__listed_on__picklist_id=picklist_id)
    return AllianceTerms.objects.filter(
        Q(reserves_pick=True)
        | (Q(archived=False) & (Q(staged=False) | Q(pick__staged=True) | staged_member))
    )


def ordinary_picklist_members(picklist_ids, *, include_staged=False):
    terms = managed_terms(OuterRef("picklist_id")).filter(
        pick_id=OuterRef("pickable_id")
    )
    return PicklistMember.available_for_choices(
        picklist_ids, include_staged=include_staged
    ).filter(~Exists(terms))


def campaign_anchors(computed, membership):
    """The gang sheet already computed these grants, including their source."""
    if not computed or not membership:
        return {}
    carriers = (membership.type_carrier_id, membership.additions_carrier_id)
    return {
        question.slot.pk: question.anchor.assignment
        for question in computed.choices
        if question.slot and question.anchor and question.anchor.key in carriers
    }


def offered_allies(gang, membership, slots):
    """Check the same live offers and terms for a link as for a full review."""
    offers = list(
        AllianceOffer.objects.selectable(packs=[membership.campaign.pack_id])
        .filter(
            slot_id__in=slots,
            slot__archived=False,
            slot__staged=False,
            slot__picklist__archived=False,
            slot__picklist__staged=False,
            pack__archived=False,
        )
        .select_related("slot__picklist", "delegate_role", "role_slot")
    )
    if not offers or (
        Assignment.objects.filter(gang=gang, archived=False)
        .filter(
            Q(chosen_for_slot__alliance_offer__isnull=False)
            | Q(pickable__alliance_terms__isnull=False)
        )
        .exists()
    ):
        # A pick that predates agreements must never be charged again.
        return [], PicklistMember.objects.none()
    allowed = Q()
    for offer in offers:
        allowed |= Q(
            picklist_id=offer.slot.picklist_id,
            pickable__slot_type_id=offer.slot.slot_type_id,
            pickable__pack_id=offer.pack_id,
            pickable__alliance_terms__pack_id=offer.pack_id,
        )
    members = PicklistMember.available_for_choices(
        [offer.slot.picklist_id for offer in offers]
    ).filter(
        allowed,
        pickable__alliance_terms__archived=False,
        pickable__alliance_terms__staged=False,
    )
    return offers, members


@dataclass(frozen=True)
class ManagedChoices:
    offers: set
    sources: set
    formation: set
    injury_links: bool

    def handles(self, question):
        if not question.slot:
            return False
        anchor = getattr(question.anchor, "key", None)
        if (anchor, question.slot.pk) in self.formation:
            return True
        if question.slot.pk not in self.offers:
            return False
        # An existing pick from before this offer was managed still belongs
        # on the card. It was never paid for through an agreement.
        return not question.picks or any(
            pick.key in self.sources for pick in question.picks
        )

    def prepare_card(self, model, card, computed):
        from n26.core.render import is_lasting_effect, slot_key

        if not self.sources or not computed:
            return
        delegate = (
            model.status not in INACTIVE
            and model.membership
            and model.membership.caused_by_id in self.sources
        )
        hidden, injuries = set(), set()
        for question in computed.choices:
            if self.handles(question):
                hidden.add(slot_key(question, card.id))
            if (
                delegate
                and is_lasting_effect(question)
                and question.slot.picklist.dice == Dice.D6
            ):
                injuries.add(slot_key(question, card.id))
        if injuries and self.injury_links:
            card.injury_href = reverse(
                "n26-alliance-injury", args=[model.membership.gang_id, model.pk]
            )
        for lines in card.question_lists():
            lines[:] = [
                line
                for line in lines
                if not line.key
                or (
                    line.key not in hidden
                    and (line.key not in injuries or line.is_resolved)
                )
            ]
            for line in lines:
                if line.key and line.key in injuries:
                    # Keep recorded injuries visible without a second editable picker.
                    line.key = ""
                    line.is_full = True


def managed_choices(gang, computed, *, for_owner=False, offers=True):
    """Resolve campaign choices once for the whole roster or a single model editor."""
    # An agreement is a gang slot pick, already broadcast to each fighter.
    # Editors without one have no formation choices or injuries to redirect.
    if not offers and not (
        computed
        and any(
            node.broadcast and node.chosen_for_slot_id
            for node in computed.card.all_nodes()
        )
    ):
        return None
    slots = (
        {row.slot.pk for row in computed.choices if row.slot}
        if offers and computed
        else set()
    )
    managed = set(
        AllianceOffer.objects.filter(
            slot_id__in=slots,
            archived=False,
            staged=False,
            slot__archived=False,
            slot__staged=False,
            pack__archived=False,
        ).values_list("slot_id", flat=True)
    )
    formation = set(
        AllianceAgreement.objects.filter(
            source__gang=gang,
            source__archived=False,
            ended="",
        ).values_list("source_id", "terms__inputs__slot_id")
    )
    sources = {source for source, _ in formation}
    return ManagedChoices(
        managed,
        sources,
        formation,
        bool(sources and for_owner and flags.enabled(flags.ALLIANCES, gang.owner)),
    )


def _delegate_labels(fighters, payload):
    counts = Counter(row["name"] for row in fighters)
    options = {
        option["key"]: option["name"]
        for row in fighters
        for group in row["groups"]
        for option in group["options"]
    }
    choices = {
        (row["line"], row["ordinal"]): row["options"] for row in payload["members"]
    }

    def label(name, line, ordinal, replacement):
        selected = choices.get((str(line), ordinal), [])
        if counts[name] > 1 and ordinal:
            name += f" {ordinal}"
        labels = [name, *(options[key] for key in selected if key in options)]
        if replacement:
            labels.append("Replacement")
        return " · ".join(labels)

    return label


def injury_name(gang, member_id, name):
    """Keep the original equipment and ordinal visible on the injury decision."""
    row = (
        GroupMember.objects.filter(intake__gang=gang)
        .filter(
            Q(membership__member=member_id)
            | Q(membership__member__alliance_injuries__successor_id=member_id)
        )
        .values_list(
            "membership__member",
            "line_id",
            "ordinal",
            "intake__payload",
            "intake__source__agreement__snapshot",
        )
        .first()
    )
    if not row:
        return name
    original, line, ordinal, payload, snapshot = row
    label = _delegate_labels(snapshot["ally"]["fighters"], payload)
    return label(name, line, ordinal, original != member_id)


def injury_links(gang, agreement, people=()):
    """Return live controls and a link to each departed fighter's latest receipt."""
    losses = list(
        agreement.injuries.filter(reversed_by=None)
        .select_related("fighter")
        .order_by("-created", "-pk")
    )
    recorded = {
        injury.fighter_id: injury.fighter
        for injury in losses
        if injury.command_id is not None
    }
    if not recorded and not people:
        return [], []
    originals = {
        loss.successor_id: loss.fighter_id for loss in losses if loss.successor_id
    }
    intake = GroupIntake.objects.get(source_id=agreement.source_id)
    label = _delegate_labels(agreement.snapshot["ally"]["fighters"], intake.payload)
    descriptions = {
        pk: (line, ordinal)
        for pk, line, ordinal in GroupMember.objects.filter(intake=intake).values_list(
            "membership__member", "line_id", "ordinal"
        )
    }

    def link(person):
        original = originals.get(person.pk, person.pk)
        line, ordinal = descriptions.get(original, (None, None))
        return {
            "name": label(person.name, line, ordinal, original != person.pk),
            "href": reverse("n26-alliance-injury", args=[gang.pk, person.pk]),
            "recorded": person.pk in recorded,
        }

    ids = {person.pk for person in people}
    return (
        [link(person) for person in people],
        [link(person) for pk, person in recorded.items() if pk not in ids],
    )

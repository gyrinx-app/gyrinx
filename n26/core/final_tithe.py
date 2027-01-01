"""Preserve a signed Imperial Appointment only for the cycle that closed it."""

from django.db.models import F

from n26.core.card import build_gang_card, build_modifier_index, carriers
from n26.core.effects import compute, compute_gang
from n26.core.hire_policy import restricted_actors
from n26.core.models.alliance import AllianceAgreement, AllianceFinalCycle
from n26.core.status import INACTIVE, Status
from n26.library.asset_actions import TITHE
from n26.library.models import Action


def capture(agreement):
    """Keep the fighters who received the actual grant before expiry."""
    if not agreement.appointment_id:
        return []
    gang = agreement.source.gang
    card = build_gang_card(gang, with_statlines=False)
    index = build_modifier_index(carriers(card, *card.members.values()))
    compute_gang(card, index)
    blocked = set(restricted_actors(gang))
    recipients = []
    for pk, member in card.members.items():
        if pk in blocked or member.current_status in INACTIVE:
            continue
        computed = compute(member, index)
        if any(
            grant.root_key == agreement.source_id
            and isinstance(grant.thing, Action)
            and grant.thing.foundation_key == TITHE
            for grant in (*computed.acquired, *computed.echoed)
        ):
            recipients.append(str(pk))
    return sorted(recipients)


def latest_closing(gang, cycle_id):
    """Reopening a campaign lets another agreement expire in the same cycle."""
    return (
        AllianceFinalCycle.objects.filter(
            cycle_id=cycle_id,
            agreement__ended=AllianceAgreement.End.EXPIRED,
            agreement__membership__gang=gang,
            agreement__membership__campaign_id=F("cycle__campaign_id"),
        )
        .select_related(
            "agreement__membership", "agreement__appointment", "agreement__terms"
        )
        .order_by("-created", "-pk")
        .first()
    )


def for_cycle(gang, cycle_id):
    """Load one entitlement for the whole roster, bound to one ownership period."""
    closing = latest_closing(gang, cycle_id)
    if not closing or not closing.tithe_fighters:
        return {}
    agreement = closing.agreement
    site = agreement.appointment
    if (
        agreement.membership.left
        or not site
        or site.holder_id != agreement.membership_id
        or site.ownership_revision != agreement.ownership_revision
    ):
        return {}
    action = Action.objects.filter(
        pack_id=agreement.terms.pack_id,
        foundation_key=TITHE,
        requires_ended_cycle=True,
        timing=Action.Timing.POST_CYCLE,
        subject=Action.Subject.FIGHTER,
    ).first()
    return {key: action for key in closing.tithe_fighters} if action else {}


def permits(fighter, action, cycle_id):
    if (
        not cycle_id
        or action.foundation_key != TITHE
        or fighter.status != Status.ACTIVE
    ):
        return False
    if not fighter.membership or fighter.membership.archived:
        return False
    return for_cycle(fighter.gang, cycle_id).get(str(fighter.pk)) == action

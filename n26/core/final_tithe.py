"""Preserve a signed Imperial Appointment only for the cycle that closed it."""

from django.db.models import F

from n26.core.card import build_gang_card, build_modifier_index, carriers
from n26.core.effects import compute, compute_gang
from n26.core.hire_policy import restricted_actors
from n26.core.models.alliance import AllianceAgreement
from n26.core.status import Status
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
        if pk in blocked or member.current_status != Status.ACTIVE:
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


def for_cycle(gang, cycle_id):
    """Load one entitlement for the whole roster, bound to one ownership period."""
    from n26.core.models.alliance import AllianceFinalCycle

    closing = (
        AllianceFinalCycle.objects.filter(
            cycle_id=cycle_id,
            agreement__ended=AllianceAgreement.End.EXPIRED,
            agreement__membership__gang=gang,
            agreement__membership__left__isnull=True,
            agreement__membership__campaign_id=F("cycle__campaign_id"),
            agreement__appointment__holder_id=F("agreement__membership_id"),
            agreement__appointment__ownership_revision=F(
                "agreement__ownership_revision"
            ),
        )
        .values_list("agreement__terms__pack_id", "tithe_fighters")
        .first()
    )
    if not closing or not closing[1]:
        return {}
    pack_id, recipients = closing
    action = Action.objects.filter(
        pack_id=pack_id,
        pack__archived=False,
        foundation_key=TITHE,
        archived=False,
        staged=False,
        requires_ended_cycle=True,
        timing=Action.Timing.POST_CYCLE,
        subject=Action.Subject.FIGHTER,
    ).first()
    return {key: action for key in recipients} if action else {}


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

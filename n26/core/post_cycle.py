"""Player post-cycle work uses the cycle that actually ended."""

from collections import defaultdict
from dataclasses import asdict
from uuid import uuid4

from django.core import signing
from django.db.models import Q
from django.urls import reverse

from n26 import flags
from n26.core.access import actions_for
from n26.core.card import build_gang_card, build_modifier_index, carriers
from n26.core.cycle_data import credits_from_data
from n26.core.effects import compute, compute_gang
from n26.core.income import income_sources
from n26.core.models import (
    ActionRecord,
    CampaignCycleTransition,
    CampaignMembership,
    Miniature,
    PhaseCreditReceipt,
)
from n26.core.models.cycle import CycleIncomeReceipt
from n26.core.operations import Refusal
from n26.library.income import is_income_counter
from n26.library.models import Action


def endings(campaign):
    return (
        campaign.cycle_transitions.filter(kind__in=["advanced", "finished"])
        .select_related("current_cycle", "previous_cycle")
        .order_by("-occurred_at", "-pk")
    )


def ended_cycle(entry):
    return (
        entry.current_cycle
        if entry.kind == CampaignCycleTransition.Kind.FINISHED
        else entry.previous_cycle
    )


def ended_name(entry):
    return entry.receipt[
        "current_cycle" if entry.kind == "finished" else "previous_cycle"
    ]


def fighter_rows(gang, card, index, active):
    fighters = []
    for fighter in Miniature.objects.filter(
        membership__gang=gang, membership__archived=False
    ):
        member = card.members.get(fighter.pk)
        if not member:
            continue
        offers = actions_for(fighter, card=member, computed=compute(member, index))
        fighters.append(
            {
                "id": str(fighter.pk),
                "name": fighter.name,
                "actions": [
                    {"id": str(a.action.pk), "name": str(a.action), "key": str(uuid4())}
                    for a in offers
                    if a.action.timing == Action.Timing.POST_CYCLE
                    and (fighter.pk, a.action.pk) not in active
                ],
            }
        )
    return fighters


def _receipt_popover(receipt, *, gang, phase, amount, href):
    method = {
        "automatic": "Paid automatically.",
        "paid": "Linked to an existing credit adjustment.",
        "grant": "Granted by the arbitrator.",
        "collect": "Collected for the gang.",
    }[receipt.method]
    paragraphs = [f"{amount}¢ in entry credits for {phase}.", method]
    if receipt.method != "automatic" and receipt.actor:
        paragraphs.append(f"Recorded by {receipt.actor.get_username()}.")
    if receipt.rolls:
        rolls = ", ".join(
            f"{count} × {face}" if count > 1 else str(face)
            for face, count in enumerate(receipt.rolls, 1)
            if count
        )
        if rolls:
            paragraphs.append(f"Dice rolled {rolls}.")
    if receipt.note:
        paragraphs.append(receipt.note)
    return {
        "label": f"View receipt for {gang.name}",
        "triggerContent": "View receipt",
        "paragraphs": paragraphs,
        "cta": None
        if gang.credits_unlimited
        else {"label": "View phase credits", "href": href},
    }


def links(actor, *, campaign=None, gang=None, cycle=None, card=None):
    if not actor.is_authenticated or not flags.post_cycle_enabled(actor):
        return []
    members = CampaignMembership.objects.filter(
        left__isnull=True, gang__archived=False, campaign__archived=False
    ).select_related("campaign", "gang")
    if gang:
        members = members.filter(gang=gang)
    if campaign:
        members = members.filter(campaign=campaign)
    members = list(members.filter(Q(campaign__owner=actor) | Q(gang__owner=actor)))
    if not members:
        return []
    campaign = members[0].campaign
    ended = endings(campaign)
    if cycle is not None:
        ended = ended.filter(
            Q(kind="advanced", previous_cycle=cycle)
            | Q(kind="finished", current_cycle=cycle)
        )
    entry = ended.first()
    if not entry:
        return []
    cycle = ended_cycle(entry)
    receipts = set(
        CycleIncomeReceipt.objects.filter(cycle=cycle).values_list("gang_id", flat=True)
    )
    awards = {
        r.gang_id: r
        for r in PhaseCreditReceipt.objects.filter(entry=entry).select_related(
            "actor", "payment"
        )
    }
    started = defaultdict(list)
    for gang_id, name in (
        ActionRecord.objects.filter(cycle=cycle, state="started")
        .order_by("pk")
        .values_list("gang_id", "action__name")
    ):
        started[gang_id].append(name)
    terms = (
        credits_from_data(
            entry.receipt["current_phase"]["rewards"].get("entry_credits", {})
        )
        if entry.receipt.get("automatic_entry_credits")
        else None
    )
    available_count = None
    if card is not None:
        active = set(
            ActionRecord.objects.filter(
                gang=gang, cycle=cycle, state="started"
            ).values_list("fighter_id", "action_id")
        )
        index = build_modifier_index(carriers(card, *card.members.values()))
        available_count = sum(
            bool(row["actions"]) for row in fighter_rows(gang, card, index, active)
        )
    rows = []
    phase = entry.receipt["current_phase"]["name"]
    for member in members:
        if member.created > entry.occurred_at:
            continue
        gid = member.gang_id
        award = awards.get(gid)
        amount = -award.payment.credits_delta if award else None
        receipt_href = reverse("n26-phase-credits", args=[campaign.pk, gid])
        rows.append(
            dict(
                name=member.gang.name,
                available_count=available_count,
                cycle=entry.receipt[
                    "current_cycle" if entry.kind == "finished" else "previous_cycle"
                ],
                collected=gid in receipts,
                started=next(iter(started[gid]), None),
                started_count=len(started[gid]),
                unlimited=member.gang.credits_unlimited,
                award=amount,
                receipt=_receipt_popover(
                    award,
                    gang=member.gang,
                    phase=phase,
                    amount=amount,
                    href=receipt_href,
                )
                if award
                else None,
                pending=bool(
                    terms
                    and (terms.fixed or terms.dice)
                    and gid not in awards
                    and not member.gang.credits_unlimited
                ),
                receipt_href=receipt_href,
                href=reverse("n26-post-cycle", args=[campaign.pk, gid, cycle.pk]),
            )
        )
    return rows


def income(gang, *, card=None, index=None):
    card = card or build_gang_card(gang)
    computed = compute_gang(
        card, index or build_modifier_index(carriers(card, *card.members.values()))
    )
    amount = 0
    sources = []
    for counter in computed.counters:
        if is_income_counter(counter.thing):
            amount += counter.value
            sources.extend(
                asdict(source)
                for source in income_sources(
                    computed, counter.contributions, counter=counter.thing
                )
            )
    return {"amount": amount, "sources": sources}


def quote_token(cycle, gang, quote):
    return signing.Signer(salt="n26-cycle-income").sign_object(
        [str(cycle.pk), str(gang.pk), quote]
    )


def collect(op, cycle, token):
    previous = CycleIncomeReceipt.objects.filter(cycle=cycle, gang=op.gang).first()
    if previous:
        return previous
    quote = income(op.gang)
    if quote_token(cycle, op.gang, quote) != token:
        raise Refusal("Income changed. Reload to review the current amount.")
    if (
        op.gang.credits_unlimited
        or not 0 <= quote["amount"] <= 2147483647 - op.gang.credits
    ):
        raise Refusal("This gang cannot collect that amount.")
    payment = op.receive_credits(quote["amount"], f"{cycle.name} income")
    return CycleIncomeReceipt.objects.create(
        cycle=cycle, gang=op.gang, actor=op.actor, payment=payment, **quote
    )

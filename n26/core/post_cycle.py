"""Player post-cycle work uses the cycle that actually ended."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from uuid import uuid4

from django.core import signing
from django.db.models import Count, F, Min, Q
from django.urls import reverse

from n26 import flags
from n26.core.access import actions_for
from n26.core.card import build_gang_card, build_modifier_index, carriers
from n26.core.counter_tracking import is_active as counter_tracking_active
from n26.core.cycle_data import credits_from_data
from n26.core.effects import compute, compute_gang
from n26.core.income import income_sources
from n26.core.models import (
    ActionAllowance,
    ActionRecord,
    CampaignCycleTransition,
    CampaignMembership,
    Miniature,
    PhaseCreditReceipt,
)
from n26.core.models.cycle import CycleIncomeReceipt
from n26.core.operations import Refusal
from n26.core.status import OUT_OF_ACTION, Status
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


def ending_for(campaign, cycle_id):
    return (
        endings(campaign)
        .filter(
            Q(kind="advanced", previous_cycle_id=cycle_id)
            | Q(kind="finished", current_cycle_id=cycle_id)
        )
        .first()
    )


def can_open(actor, campaign, gang, entry):
    return (
        not (gang.archived or campaign.archived)
        and actor.pk in (gang.owner_id, campaign.owner_id)
        and campaign.memberships.filter(
            gang=gang, left__isnull=True, created__lte=entry.occurred_at
        ).exists()
    )


def can_use_ended_cycle(actor, gang, cycle):
    if cycle is None or not flags.post_cycle_enabled(actor):
        return False
    ended = ending_for(cycle.campaign, cycle.pk)
    return ended is not None and can_open(actor, cycle.campaign, gang, ended)


def drafts_for(gang):
    return ActionRecord.objects.filter(
        gang=gang,
        state=ActionRecord.State.STARTED,
        action__timing=Action.Timing.POST_CYCLE,
        fighter__membership__archived=False,
        fighter__membership__gang=gang,
    )


def completed_actions(gang, cycle_id):
    return ActionRecord.objects.filter(
        gang=gang,
        cycle_id=cycle_id,
        action__timing=Action.Timing.POST_CYCLE,
        state=ActionRecord.State.COMPLETED,
        allowance__isnull=True,
    )


def action_warning(record):
    return action_review(record).warning


@dataclass(frozen=True)
class PostCycleActionReview:
    warning: str = ""
    count: int | None = None
    limit: int | None = None
    limit_details: tuple[str, ...] = ()


def action_credit_bonuses(record):
    from n26.core.card import build_card

    card = build_card(record.fighter)
    computed = compute(card, build_modifier_index(carriers(card)))
    return [
        {"kind": "credits", "name": entry.source, "amount": entry.thing.amount}
        for entry in computed.action_adjustments
        if entry.thing.action_id == record.action_id and entry.thing.amount
    ]


def action_review(record):
    if (
        not record.cycle_id
        or record.allowance_id
        or record.action.timing != Action.Timing.POST_CYCLE
    ):
        return PostCycleActionReview()
    completed = completed_actions(record.gang, record.cycle_id).exclude(pk=record.pk)
    target = record.review.get("target") if record.review else None
    selected_id = None
    if isinstance(target, dict):
        selected_id = target.get("restricted_fighter")
        if target.get(
            "warn_patient_action"
        ):  # Receipts recorded before the action-wide rule.
            selected_id = target.get("patient")
    relevant = (
        Q(fighter_id=record.fighter_id)
        | Q(review__target__restricted_fighter=str(record.fighter_id))
        | Q(
            review__target__patient=str(record.fighter_id),
            review__target__warn_patient_action=True,
        )
    )
    if selected_id:
        relevant |= Q(fighter_id=selected_id)
    history = list(
        completed.filter(relevant).values(
            "fighter_id",
            "fighter__name",
            "action_id",
            "action__name",
            "outcome_id",
            "review__additional_use",
            "review__target__patient",
            "review__target__warn_patient_action",
            "review__target__restricted_fighter",
        )
    )
    uses = [row for row in history if row["fighter_id"] == record.fighter_id]
    prior = {row["action_id"] for row in uses}
    ordinary = {row["action_id"] for row in uses if not row["review__additional_use"]}
    allowed_repeat = record.action.allow_repeat_in_cycle and ordinary == {
        record.action_id
    }
    additional_use = (
        record.outcome_id
        and record.action.outcomes.filter(
            outcome_id=record.outcome_id, additional_use=True
        ).exists()
    )
    warnings = []
    subject = target.get("patient") if isinstance(target, dict) else None
    if subject:
        for prior_action, prior_name, conflicts in completed.filter(
            review__target__patient=subject
        ).values_list("action_id", "action__name", "review__target__conflicts"):
            if str(prior_action) in target.get("conflicts", []) or str(  # ty: ignore[missing-union-attribute]  # subject is set only when target is a dict
                record.action_id
            ) in (conflicts or []):
                warnings.append(
                    f"{target['patient_name']} already received {prior_name} in {record.cycle.name}. A fighter normally cannot receive both treatments in the same cycle."  # ty: ignore[not-subscriptable]  # subject is set only when target is a dict
                )
                break
    for row in history:
        if selected_id and str(row["fighter_id"]) == selected_id:
            warnings.append(
                f"{row['fighter__name']} already took {row['action__name']} in {record.cycle.name}. The fighter selected for {record.action} normally gives up their own action that cycle."
            )
            break
    for row in history:
        if row["review__target__restricted_fighter"] == str(record.fighter_id) or (
            row["review__target__patient"] == str(record.fighter_id)
            and row["review__target__warn_patient_action"]
        ):
            warnings.append(
                f"{record.fighter.name} was selected for {row['action__name']} in {record.cycle.name} and normally gives up their own action that cycle."
            )
            break
    repeated_use = False
    if additional_use:
        repeated_use = any(
            row["action_id"] == record.action_id
            and row["outcome_id"] == record.outcome_id
            and row["review__additional_use"]
            for row in uses
        )
        if repeated_use:
            warnings.append(
                f"{record.fighter.name} has already used {record.outcome} in {record.cycle.name}. Continuing records another use."
            )
    elif ordinary and not allowed_repeat:
        repeated_use = record.action_id in ordinary
        warnings.append(
            f"{record.fighter.name} has already taken a post-cycle action in {record.cycle.name}. "
            "Continuing records another action for this cycle."
        )
    if not record.action.requires_ended_cycle:
        return PostCycleActionReview(" ".join(warnings))
    status = record.fighter.status
    repairing_critical = (
        status == Status.CRITICAL
        and record.outcome_id
        and record.outcome.remove_selected_effects_id
        and not record.outcome.remove_selected_effects.other_model_type_id
        and record.outcome.remove_selected_effects.clear_critical
    )
    if status in OUT_OF_ACTION and not repairing_critical:
        warnings.append(f"{record.fighter.name} is {Status(status).label.lower()}.")
    if (
        repeated_use
        and record.outcome_id
        and record.outcome.apply_changes_id
        and record.outcome.apply_changes.changes.filter(
            give_gang_credits__isnull=False
        ).exists()
    ):
        warnings.append("Continuing also pays the action’s credits again.")
    limit = record.action.cycle_fighter_limit
    count = None
    limit_details = ()
    if limit is not None:
        card = build_gang_card(record.gang, with_statlines=False)
        computed = compute_gang(card, build_modifier_index(carriers(card)))
        applied_once = set()
        details = []
        for entry in computed.action_adjustments:
            bonus = entry.thing
            if bonus.action_id != record.action_id or not bonus.amount:
                continue
            if bonus.once_per_gang:
                if bonus.pk in applied_once:
                    continue
                applied_once.add(bonus.pk)
            limit += bonus.amount
            details.append(f"{entry.source} adds {bonus.amount} to the limit.")
        limit_details = tuple(details)
        uses = completed.filter(action=record.action)
        if limit == 1:
            summary = uses.aggregate(
                count=Count("fighter_id", distinct=True), fighter=Min("fighter__name")
            )
            count = summary["count"]
        else:
            count = uses.order_by().values("fighter").distinct().count()
        if count >= limit and record.action_id not in prior:
            if limit == 1 and count == 1:
                warnings.append(
                    f"{summary['fighter']} already took {record.action} in {record.cycle.name}."
                )
            unit = "fighter" if limit == 1 else "fighters"
            warnings.append(
                f"This gang has reached its limit of {limit} {unit} for {record.action} this cycle."
            )
    if additional_use:
        limit_details = (
            *limit_details,
            "This uses the model’s additional action for this outcome.",
        )
    return PostCycleActionReview(" ".join(warnings), count, limit, limit_details)


def fighter_label(fighter):
    membership = fighter.membership
    return {
        "name": fighter.name,
        "profile": membership.profile.name
        if membership and membership.profile_id
        else "",
    }


def fighter_rows(gang, card, index, cycle, drafts, *, tracking=None):
    blocked = {(draft.fighter_id, draft.action_id) for draft in drafts}
    completed = dict(
        completed_actions(gang, cycle.pk)
        .order_by()
        .values("fighter_id")
        .annotate(total=Count("pk"))
        .values_list("fighter_id", "total")
    )
    fighters = list(
        Miniature.objects.filter(
            membership__gang=gang, membership__archived=False
        ).select_related("membership__profile")
    )
    if tracking is None:
        tracking = counter_tracking_active()
    earned = defaultdict(dict)
    if tracking:
        for fighter_id, action_id, name in (
            ActionAllowance.objects.filter(
                fighter__in=fighters,
                source_id=F("fighter__membership_id"),
                action__timing=Action.Timing.POST_CYCLE,
            )
            .unused()
            .eligible()
            .values_list("fighter_id", "action_id", "action__name")
        ):
            earned[fighter_id][action_id] = name
    rows = []
    for fighter in fighters:
        member = card.members.get(fighter.pk)
        if member is None:
            continue
        options = {}
        if tracking:
            options = {
                offer.action.pk: str(offer.action)
                for offer in actions_for(
                    fighter, card=member, computed=compute(member, index)
                )
                if offer.action.timing == Action.Timing.POST_CYCLE
                and not (
                    offer.action.recruitment_allowance_rule_id
                    or offer.action.rank_allowance_rule_id
                    or offer.action.battle_allowance_rule_id
                )
            }
        options.update(earned[fighter.pk])
        rows.append(
            {
                "id": str(fighter.pk),
                **fighter_label(fighter),
                "completedCount": completed.get(fighter.pk, 0),
                "actions": [
                    {
                        "id": str(action),
                        "name": name,
                        "key": str(uuid4()),
                        "earned": action in earned[fighter.pk],
                    }
                    for action, name in options.items()
                    if (fighter.pk, action) not in blocked
                ],
            }
        )
    return rows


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
    received = f"{amount}¢ received"
    return {
        "label": f"{received}. View receipt for {gang.name}",
        "triggerContent": received,
        "paragraphs": paragraphs,
        "cta": None
        if gang.credits_unlimited
        else {"label": "View phase credits", "href": href},
    }


def links(actor, *, campaign=None, gang=None, card=None):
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
    entry = endings(campaign).first()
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
    visit_action = None
    if card is not None:
        index = build_modifier_index(carriers(card, *card.members.values()))
        drafts = list(drafts_for(gang))
        tracking = counter_tracking_active()
        fighters = fighter_rows(gang, card, index, cycle, drafts, tracking=tracking)
        if actor.pk == gang.owner_id and tracking:  # ty: ignore[missing-union-attribute]  # the gang sheet passes gang together with card
            offered = {action["id"] for row in fighters for action in row["actions"]}
            offered.update(str(d.action_id) for d in drafts if d.cycle_id == cycle.pk)
            visit_action = (
                Action.objects.filter(
                    pk__in=offered,
                    outcomes__outcome__apply_changes__changes__contribute_trade_points__isnull=False,
                )
                .order_by("name", "pk")
                .values_list("pk", flat=True)
                .first()
            )
        available_count = sum(
            any(
                action["earned"] or not row["completedCount"]
                for action in row["actions"]
            )
            for row in fighters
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
                visit_action=visit_action,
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
            breakdown = income_sources(
                computed, counter.contributions, counter=counter.thing
            )
            sources.extend(asdict(source) for source in breakdown)
            adjustment = counter.value - sum(source.value for source in breakdown)
            if adjustment:
                sources.append(
                    {"name": f"{counter.name} adjustment", "value": adjustment}
                )
    return {"amount": amount, "sources": sources}


def quote_token(cycle, gang, quote):
    return signing.Signer(salt="n26-cycle-income").sign_object(
        [str(cycle.pk), str(gang.pk), quote]
    )


def collect(op, cycle, token):
    previous = (
        CycleIncomeReceipt.objects.select_related("actor")
        .filter(cycle=cycle, gang=op.gang)
        .first()
    )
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

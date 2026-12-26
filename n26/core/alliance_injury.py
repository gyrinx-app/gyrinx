"""Resolve the first qualifying loss once across manual and battle injuries."""

from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Q

from n26 import flags
from n26.core import alliances
from n26.core.card import build_card, build_modifier_index
from n26.core.effects import compute
from n26.core.models import Campaign, GroupMember, LedgerEvent, Miniature
from n26.core.models.alliance import (
    AllianceAgreement,
    AllianceCommand,
    AllianceInjury,
    AlliancePermission,
)
from n26.core.models.post_battle import PostBattleRevision
from n26.core.operations import HireRole, Refusal, operation, subtree
from n26.core.status import INACTIVE, Status
from n26.creation_counts import record_fighter
from n26.library.models import DefaultAssignmentSet, Dice
from n26.library.models.modifier import OpSetsStatus


def _eligible(agreement, excluding=()):
    return (
        agreement.snapshot["ally"]["strong"]
        and not agreement.injuries.filter(
            reversed_by=None, decision__in=["accept", "decline"]
        )
        .exclude(pk__in=excluding)
        .exists()
    )


def _kit(kit):
    # Compare the grant tree, ignoring the fresh assignment ids.
    nodes = {row["assignment"]: i for i, row in enumerate(kit["assignments"])}
    return kit["sets"], [
        (
            row["kind"],
            row["content"],
            row["revision"],
            nodes.get(row["parent"]),
            nodes.get(row["cause"]),
        )
        for row in kit["assignments"]
    ]


def _replace(op, agreement, fighter):
    original = (
        GroupMember.objects.filter(
            intake__source=agreement.source, membership=fighter.membership
        )
        .select_related("membership__profile")
        .first()
    )
    if not original:
        raise Refusal("Check the original member of this delegation first.")
    kit = original.starting_kit
    sets = DefaultAssignmentSet.objects.in_bulk([row["id"] for row in kit["sets"]])
    by_id = {str(pk): item for pk, item in sets.items()}
    if len(by_id) != len(kit["sets"]):
        raise Refusal("The original equipment is no longer available.")
    profile = original.membership.profile
    alliances.require_original_role(agreement.offer, agreement.snapshot)
    role = HireRole(agreement.offer.role_slot, agreement.offer.delegate_role)
    selected = [by_id[row["id"]] for row in kit["sets"]]
    try:
        agreement.offer.check_complete()
        role.resolve(op.actor)
        profile.resolve_selection(selected)
    except ValueError, ValidationError:
        raise Refusal(
            "The delegate’s role or starting equipment has changed. Ask the arbitrator to review it."
        ) from None
    successor = op.hire(
        profile,
        profile.name,
        paid=0,
        caused_by=agreement.source,
        role=role,
        option=selected,
    )
    if _kit(op.starting_kits([successor])[successor.pk]) != _kit(kit):
        raise Refusal(
            "The starting equipment has changed. Ask the arbitrator to check it before replacing this fighter."
        )
    record_fighter(op.actor, successor, profile)
    return successor


def _save(
    op, agreement, fighter, injury, before, decision, *, command=None, occurrence=None
):
    fighter.refresh_from_db()
    successor = _replace(op, agreement, fighter) if decision == "accept" else None
    return AllianceInjury.objects.create(
        agreement=agreement,
        fighter=fighter,
        injury=injury,
        batch=op.batch,
        previous_status=before,
        status_revision=fighter.status_revision,
        command=command,
        occurrence=occurrence,
        successor=successor,
        decision=decision,
    )


def _finish(op, agreement):
    if not alliances.delegates(agreement).exists():
        alliances.end(op, agreement, AllianceAgreement.End.LOSS)


def _can_reopen(agreement, batch):
    if agreement.ended != AllianceAgreement.End.LOSS or agreement.end_batch != batch:
        return False
    gang = agreement.source.gang
    membership = alliances._membership(gang)
    if (
        not membership
        or membership.pk != agreement.membership_id
        or membership.campaign.status == Campaign.Status.POST_CAMPAIGN
    ):
        return False
    if agreement.ownership_revision is not None:
        holding = agreement.appointment
        if (
            not holding
            or holding.holder_id != membership.pk
            or holding.ownership_revision != agreement.ownership_revision
        ):
            return False
    return not (
        AllianceAgreement.objects.filter(source__gang=gang)
        .filter(
            Q(ended="")
            | Q(membership__campaign=membership.campaign, created__gt=agreement.created)
        )
        .exists()
        or AlliancePermission.objects.filter(
            previous=agreement, used_by__isnull=False
        ).exists()
        or AllianceCommand.objects.filter(
            agreement=agreement, payload__intent="settlement"
        ).exists()
    )


def _can_reverse(row):
    agreement = row.agreement
    if row.fighter.status_revision != row.status_revision or row.injury.archived:
        raise Refusal("Correct the later change to this fighter first.")
    if agreement.ended and not _can_reopen(agreement, row.batch):
        raise Refusal("A later change to the alliance prevents this correction.")
    if (
        row.decision
        and agreement.injuries.filter(reversed_by=None, created__gt=row.created)
        .exclude(batch=row.batch)
        .filter(fighter__status=Status.LEFT)
        .exists()
    ):
        raise Refusal("Correct the later delegation loss first.")
    if row.successor_id:
        successor = row.successor
        used = (
            LedgerEvent.objects.filter(gang=agreement.source.gang)
            .filter(Q(miniature=successor) | Q(assignment__miniature_root=successor))
            .exclude(batch=row.batch)
        )
        fought = PostBattleRevision.objects.filter(
            report__gang=agreement.source.gang,
            sequence=F("report__latest_sequence"),
            inputs__models__contains=[{"id": str(successor.pk), "participated": True}],
        )
        if successor.membership.archived or used.exists() or fought.exists():
            raise Refusal("Correct the later changes to the replacement first.")


def _reverse(op, row, agreement):
    if agreement.ended:
        # Only rows archived by the loss are part of the reversal. Older
        # dismissals, kit changes and other losses stay where they are.
        removed = LedgerEvent.objects.filter(
            gang=op.gang, batch=agreement.end_batch, kind=LedgerEvent.Kind.REMOVED
        ).values_list("assignment_id", flat=True)
        ids = set(removed)
        if agreement.source_id not in ids:
            raise Refusal("The original terms cannot be restored.")
        memberships = set(
            Miniature.objects.filter(
                membership__caused_by=agreement.source
            ).values_list("membership_id", flat=True)
        )
        for item in [
            agreement.source,
            *subtree(agreement.source, preserve=memberships),
        ]:
            if item.pk in ids:
                op.restore(item, note="Correct last delegation loss")
        agreement.source.refresh_from_db()
        agreement.ended = ""
        agreement.end_batch = None
        agreement.save(update_fields=["ended", "end_batch", "modified"])
        AlliancePermission.objects.filter(previous=agreement, used_by=None).delete()
    if row.successor_id:
        op.remove(row.successor.membership, note="Correct replacement")
    row.reversed_by = op.batch
    row.save(update_fields=["reversed_by", "modified"])


def injury_choices(choices):
    """An imported profile may already grant the same table as its hire role.

    Offer one result per slot identity, preferring a stored role anchor.
    A different D6 table is ambiguous and must still fail review.
    """
    seen = set()
    for choice in choices:
        if (
            choice.slot
            and choice.slot.slot_type.is_lasting_effect
            and choice.anchor
            and choice.slot.picklist.dice == Dice.D6
        ):
            if choice.slot.pk in seen:
                continue
            seen.add(choice.slot.pk)
            yield choice


def _table(fighter):
    card = build_card(fighter, with_statlines=False)
    index = build_modifier_index([node.assignable for node in card.all_nodes()])
    choices = list(injury_choices(compute(card, index).choices))
    if len(choices) != 1:
        raise Refusal("Ask the arbitrator to check this delegate’s injury table.")
    choice = choices[0]
    members = list(choice.slot.picklist.available_members().select_related("pickable"))
    modifiers = build_modifier_index([row.pickable for row in members])
    table = {}
    for face in range(1, 7):
        hits = [
            row.pickable
            for row in members
            if row.roll_low is not None and row.roll_low <= face <= row.roll_high
        ]
        if len(hits) != 1:
            raise Refusal("Check the six results on the delegation injury table.")
        pick = hits[0]
        statuses = [
            m.effect.status
            for m, _ in modifiers.for_thing(pick)
            if isinstance(m.effect, OpSetsStatus)
        ]
        if statuses != (
            [] if face <= 2 else [Status.RECOVERY if face <= 5 else Status.LEFT]
        ):
            raise Refusal("Check the status changes on the delegation injury table.")
        table[face] = pick
    return choice, table


def _review(gang, actor, member_id, correction):
    if not actor.is_authenticated or gang.owner_id != actor.pk or gang.archived:
        raise Refusal("Only the gang owner can record this injury.")
    membership = alliances._membership(gang)
    fighter = (
        Miniature.objects.select_related(
            "membership__caused_by__agreement__source__ledger_entry",
            "membership__caused_by__agreement__offer",
        )
        .filter(
            pk=member_id,
            membership__gang=gang,
            membership__archived=False,
            membership__caused_by__agreement__membership=membership,
            membership__caused_by__agreement__isnull=False,
        )
        .first()
    )
    if (
        not fighter
        or not membership
        or not fighter.membership
        or not fighter.membership.caused_by
    ):
        raise Refusal("Choose a member of this delegation.")
    agreement = fighter.membership.caused_by.agreement
    latest = (
        agreement.injuries.filter(
            fighter=fighter, reversed_by=None, command__isnull=False
        )
        .select_related("command", "injury", "fighter", "successor__membership")
        .order_by("-created", "-pk")
        .first()
    )
    undo = None
    if correction:
        if not latest or latest.command.request_key != correction:
            raise alliances.StaleAlliance(
                "Review the latest injury before correcting it."
            )
        undo = latest
        _can_reverse(undo)
    available = _eligible(agreement, [undo.pk] if undo else [])
    active = alliances.delegates(agreement).exclude(pk=fighter.pk)
    if undo and undo.successor_id:
        active = active.exclude(pk=undo.successor_id)
    enabled = (
        flags.enabled(flags.ALLIANCES, actor)
        and membership.campaign.status != Campaign.Status.POST_CAMPAIGN
    )
    record = enabled and (
        bool(undo) or (not agreement.ended and fighter.status not in INACTIVE)
    )
    choice = None
    table = {}
    if record:
        choice, table = _table(fighter)
    receipt = latest.command.result if latest else None
    ally = agreement.snapshot["ally"]
    return (
        {
            "name": fighter.name,
            "ally": ally["name"],
            "strong": ally["strong"],
            "available": available,
            "last": not active.exists(),
            "canRecord": record,
            "face": receipt["face"] if undo and receipt else None,
            "receipt": receipt,
            "revision": alliances._signature(
                alliances._active_revision(agreement),
                fighter.pk,
                fighter.status_revision,
                correction,
                receipt,
                available,
                choice.slot.pk if choice else None,
                [(face, p.pk, p.modified) for face, p in table.items()],
            ),
        },
        agreement,
        fighter,
        choice,
        table,
        undo,
    )


def preview(gang, actor, member_id, *, correction=None):
    return _review(gang, actor, member_id, correction)[0]


@transaction.atomic
def apply(
    gang, actor, member_id, *, request_key, revision, face, decision, correction=None
):
    if type(face) is not int or not 1 <= face <= 6:
        raise Refusal("Enter a D6 result from 1 to 6.")
    payload = {
        "intent": "injury",
        "member": str(member_id),
        "revision": revision,
        "face": face,
        "decision": decision,
        "correction": str(correction or ""),
    }
    membership = alliances._membership(gang)
    if membership:
        Campaign.objects.select_for_update(no_key=True).get(pk=membership.campaign_id)
    with operation(gang, actor=actor) as op:
        gang.refresh_from_db()
        if gang.owner_id != actor.pk or not actor.is_authenticated or gang.archived:
            raise Refusal("Only the gang owner can record this injury.")
        if past := alliances._replay(gang, actor, request_key, payload):
            return past
        facts, agreement, fighter, choice, table, undo = _review(
            gang, actor, member_id, correction
        )
        if (
            not facts["canRecord"]
            or revision != facts["revision"]
            or membership != agreement.membership
        ):
            raise alliances.StaleAlliance("Review this delegation again.")
        if face == 6 and facts["available"]:
            if decision not in ("accept", "decline"):
                raise Refusal("Choose whether to replace the departing fighter.")
        elif decision:
            raise Refusal("This injury does not allow a replacement.")
        if undo:
            _reverse(op, undo, agreement)
            op.remove(undo.injury, note="Correct delegation injury")
            op.set_status(
                fighter,
                undo.previous_status,
                note="Correct delegation injury",
                restore_departure=True,
            )
        before = fighter.status
        roll = op.roll(choice.slot, miniature=fighter, rolled=face)
        op.delegation_injury = fighter.pk
        picked = op.choose(
            choice.anchor.assignment,
            table[face],
            slot=choice.slot,
            miniature=fighter,
            roll=roll,
        )
        command = AllianceCommand.objects.create(
            agreement=agreement,
            gang=gang,
            actor=actor,
            request_key=request_key,
            payload=payload,
            batch=op.batch,
        )
        _save(op, agreement, fighter, picked, before, decision, command=command)
        if fighter.status == Status.LEFT:
            _finish(op, agreement)
        command.result = {
            "key": str(request_key),
            "face": face,
            "decision": decision,
            "ended": bool(agreement.ended),
            "result": table[face].name,
        }
        command.save(update_fields=["result", "modified"])
        return command


def plan_injuries(report, payload, plan, previous, facts, miniatures):
    """Review all simultaneous losses together before offering one election."""
    from django.utils.timezone import localdate

    departing = {}
    members = {
        str(key): fighter
        for key, fighter in miniatures.items()
        if fighter.membership.caused_by_id
    }
    for model in plan.models:
        if not model.is_delegate:
            continue
        if plan._status_writes.get(model.id) == Status.DEAD or any(
            Status.DEAD in effect.statuses and effect.id not in plan._retained
            for effect in model.effects
        ):
            message = "Record a delegate’s loss on the Delegation Lasting Injury table."
            model.add_field_error("status", message)
            plan.errors.append(f"{model.name}: {message}")
        for effect in model.effects:
            if Status.LEFT in effect.statuses and effect.id not in plan._retained:
                departing.setdefault(model.id, effect.id)
    removals = [root.pk for _, root, _ in plan._removals]
    old = (
        list(
            AllianceInjury.objects.filter(
                injury_id__in=removals,
                agreement__source__gang=report.gang,
                reversed_by=None,
                occurrence__isnull=False,
            )
            .select_related(
                "agreement__source", "fighter", "injury", "successor__membership"
            )
            .order_by("created", "pk")
        )
        if removals
        else []
    )
    if not departing and not old:
        if previous and previous.receipt.get("delegation"):
            plan.inputs["delegation"] = previous.inputs.get("delegation", {})
            plan.delegation = _display(previous.receipt["delegation"]["summary"])
        return
    ids = {members[key].membership.caused_by_id for key in departing}
    ids.update(row.agreement.source_id for row in old)
    agreements = list(
        AllianceAgreement.objects.filter(
            source_id__in=ids,
            source__gang=report.gang,
        ).select_related("source__ledger_entry", "offer", "membership")
    )
    if not agreements:
        return
    if len(agreements) > 1:
        plan.errors.append("Check which delegation took part in this battle.")
        return
    agreement = agreements[0]
    departing = {
        key: occ
        for key, occ in departing.items()
        if members[key].membership.caused_by_id == agreement.source_id
    }
    day = report.battle.date if report.battle_id else report.date
    selected = plan.action_receipt.get("agreement", {})
    if departing and report.gang_action_terms is not None:
        eligible_members = {row["id"] for row in selected.get("members", [])}
        if (
            selected.get("id") != str(agreement.pk)
            or not set(departing) <= eligible_members
        ):
            plan.errors.append(
                "Choose a delegate from the Alliance that took part in this battle."
            )
            return
    if (
        (agreement.ended and not old)
        or localdate(agreement.created) > day
        or any(members[key].created > report.created for key in departing)
    ):
        plan.errors.append(
            "This delegation was not available for this battle. Check the date and fighters."
        )
        return
    # The first loss owns the single replacement decision. Returning only
    # that fighter would leave another loss with no recorded election.
    if (
        any(row.decision for row in old)
        and AllianceInjury.objects.filter(
            agreement=agreement,
            batch__in=[row.batch for row in old if row.decision],
            reversed_by=None,
        )
        .exclude(pk__in=[row.pk for row in old])
        .exists()
    ):
        plan.errors.append("Correct all delegation losses from this battle together.")
        return
    for row in old:
        try:
            _can_reverse(row)
        except Refusal as error:
            plan.errors.append(error.public_message)
            return
    labels = (
        _replacement_candidates(agreement, members, departing, plan)
        if (departing and _eligible(agreement, [row.pk for row in old]))
        else {}
    )
    facts.append(
        [
            "delegation",
            alliances._active_revision(agreement),
            departing,
            [str(row.pk) for row in old],
            labels,
        ]
    )
    fields = payload.get("delegation")
    if not isinstance(fields, dict):
        fields = {}
    display = _display("")
    first = decision = ""
    survivors = {
        str(pk) for pk in alliances.delegates(agreement).values_list("pk", flat=True)
    }
    for row in old:
        survivors.add(str(row.fighter_id))
        survivors.discard(str(row.successor_id))
    survivors.difference_update(departing)
    if labels:
        first = next(iter(labels)) if len(labels) == 1 else fields.get("first", "")
        decision = (
            fields.get("decision", "")
            if fields.get("first") in ("", None, first)
            else ""
        )
        error = ""
        if not isinstance(first, str) or first not in labels:
            error = "Choose which member left first."
            first = decision = ""
        elif decision not in ("accept", "decline"):
            error = "Choose whether to replace the first departing member."
            decision = ""
        if error:
            plan.errors.append(error)
        display.update(
            first=first,
            decision=decision,
            error=error,
            options=[{"value": key, "label": label} for key, label in labels.items()],
            replace="A new fighter joins for free with the original starting equipment.",
            decline="The other delegates stay. You lose the replacement."
            if survivors
            else "The alliance ends without a break fee.",
        )
    ends = not survivors and decision != "accept"
    if first and decision == "accept":
        summary = f"{labels[first]} leaves. A replacement joins for free."
    elif ends:
        summary = "The last delegate leaves. The alliance ends without a break fee."
    elif departing:
        summary = "The alliance continues without a replacement."
    else:
        summary = "The original delegate returns. The alliance continues."
    display["summary"] = "" if display["error"] else summary
    plan.delegation = display
    plan.inputs["delegation"] = {"first": first, "decision": decision}
    facts.append(plan.inputs["delegation"])
    plan._injuries = {
        "agreement": agreement,
        "old": old,
        "new": [
            (members[key], departing[key], decision if key == first else "")
            for key in sorted(departing, key=lambda member: (member != first, member))
        ],
    }


def _replacement_candidates(agreement, members, departing, plan):
    """Only a 6 on the delegate's injury table uses the Strong election."""
    from n26.library.models import PicklistMember

    choices = {
        occurrence: (slot.picklist_id, thing.pk)
        for occurrence, key, _, slot, _, thing, _, _ in plan._writes
        if slot
        and key == f"post-battle:{occurrence}"
        and occurrence in departing.values()
    }
    critical = set(
        PicklistMember.available_for_choices({table for table, _ in choices.values()})
        .filter(picklist__dice=Dice.D6, roll_low=6, roll_high=6)
        .values_list("picklist_id", "pickable_id")
    )
    candidates = {
        members[key].membership_id: key
        for key, occurrence in departing.items()
        if choices.get(occurrence) in critical
    }
    # Profiles can repeat. Show the ordinal and selected kit so the player
    # can identify the member whose original choices will be restored.
    options = {}
    for membership, ordinal, kit in (
        GroupMember.objects.filter(
            intake__source=agreement.source, membership_id__in=candidates
        )
        .order_by("created", "pk")
        .values_list(
            "membership_id", "ordinal", "membership__chosen_options__default_set__name"
        )
    ):
        key = candidates[membership]
        options.setdefault(key, f"{members[key].name} {ordinal}")
        if kit:
            options[key] += f" · {kit}"
    return options


def _display(summary):
    return {
        "summary": summary,
        "first": "",
        "decision": "",
        "options": [],
        "error": "",
        "replace": "",
        "decline": "",
    }


def prepare_injuries(op, plan):
    # Validate the entire batch before the first reversal reopens the agreement.
    losses = plan._injuries.get("old", [])
    for row in losses:
        _can_reverse(row)
    for row in losses:
        _reverse(op, row, plan._injuries["agreement"])


def apply_injuries(op, plan, roots):
    if not plan._injuries:
        return
    agreement = plan._injuries["agreement"]
    for fighter, occurrence, decision in plan._injuries["new"]:
        _save(
            op,
            agreement,
            fighter,
            roots[occurrence],
            plan._effect_statuses[occurrence],
            decision,
            occurrence=UUID(occurrence),
        )
    _finish(op, agreement)

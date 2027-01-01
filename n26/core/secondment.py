"""House Greim service, applied in one ended-cycle operation."""

import secrets

from n26.core import equipment_disposal
from n26.core.card import build_gang_card, build_modifier_index, carriers
from n26.core.counter_tracking import is_active
from n26.core.effects import compute
from n26.core.hire_policy import xp_restricted_ids
from n26.core.models import Assignment, Miniature
from n26.core.operations import Refusal
from n26.core.status import Status
from n26.library.models import Counter, Dice, Slot, Subtype
from n26.library.standard_content import XP_COUNTER


def applies(definition):
    return definition.get("foundation") == "alliance-service"


def ruling(row, rows, *, arbitrator):
    """Each loss stands unless the arbitrator explicitly links it to service."""
    related = [
        other
        for other in rows
        if other.source_id == row.source_id
        and other.action_id == row.action_id
        and other.pk != row.pk
    ]
    prior = next((other for other in related if other.result.get("injury")), None)
    return {
        "multiple": bool(related),
        "coveredBy": str(prior.pk) if arbitrator and prior else "",
    }


def candidates(gang, cycle, card=None):
    """Bind the closing roster's current status, injury slots and gear to review."""
    from n26.core.post_cycle import ending_for

    end = ending_for(cycle.campaign, cycle.pk)
    if end is None:
        raise Refusal("Open this decision from the ended cycle.")
    card = card or build_gang_card(gang, with_statlines=False)
    index = build_modifier_index(carriers(card, *card.members.values()))
    excluded = xp_restricted_ids(gang)
    active = is_active()
    assignments = {
        str(row.pk): row
        for row in Assignment.objects.filter(gang_root=gang, archived=False).only(
            "id", "caused_by_id", "parent_id", "miniature_root_id", "gang_id"
        )
    }
    pool = []
    for fighter in (
        Miniature.objects.filter(
            membership__gang=gang,
            membership__archived=False,
            membership__created__lte=end.occurred_at,
            status=Status.ACTIVE,
        )
        .select_related("membership__ledger_entry")
        .order_by("name", "pk")
    ):
        member = card.members.get(fighter.pk)
        if not member or not fighter.membership or str(fighter.pk) in excluded:
            continue
        computed = compute(member, index)
        subtypes = {
            node.assignable.name
            for node in member.all_nodes()
            if isinstance(node.assignable, Subtype)
            and not node.broadcast
            and not node.suppressed
        }
        subtypes.update(item.thing.name for item in computed.subtypes)
        if not subtypes.intersection({"Ganger", "Prospect"}):
            continue
        choices = [
            choice
            for choice in computed.choices
            if choice.slot
            and choice.anchor
            and choice.anchor.assignment
            and choice.slot.slot_type.is_lasting_effect
            and choice.slot.slot_type.name == "Lasting Injury"
            and choice.slot.picklist.dice == Dice.D66
        ]
        counters = [
            str(node.assignment.pk)
            for node in member.all_nodes()
            if isinstance(node.assignable, Counter)
            and node.assignable.name.casefold() == XP_COUNTER.casefold()
            and not node.broadcast
            and node.assignment
            and not node.suppressed
        ]
        member.miniature = fighter
        gear, affected, names, _ = equipment_disposal.plan(member, assignments)
        choice = choices[0] if len({c.slot.pk for c in choices}) == 1 else None
        pool.append(
            {
                "id": str(fighter.pk),
                "name": fighter.name,
                "status": fighter.status_revision,
                "price": fighter.membership.ledger_entry.list_price,
                "slot": str(choice.slot.pk) if choice else "",
                "anchor": str(choice.anchor.assignment.pk) if choice else "",
                "counter": counters[0] if active and len(counters) == 1 else "",
                "gear": sorted(str(item.pk) for item in gear),
                "affected": affected,
                "items": names,
            }
        )
    return pool


def display(pool):
    manual = ""
    if not pool:
        manual = "No active Ganger or Prospect can be seconded."
    elif any(not item["slot"] or not item["counter"] for item in pool):
        manual = (
            "A fighter is missing their Lasting Injury table or XP counter. "
            "Resolve this on the tabletop and record any changes on the fighter’s card."
        )
    return {
        "kind": "secondment",
        "manual": manual,
        "targets": [
            {
                "id": row["id"],
                "name": row["name"],
                "price": row["price"],
                "items": row["items"],
            }
            for row in pool
        ],
    }


def _draw(pool, mode, faces, target):
    if mode == "roll" and faces == [] and not target:
        selected = secrets.choice(pool)
        roll = Dice.roll(Dice.D66)
        return selected, roll, Dice.roll(Dice.D6) if roll < 61 else 0
    if (
        mode != "record"
        or not isinstance(faces, list)
        or len(faces) not in (2, 3)
        or any(type(face) is not int or face not in range(1, 7) for face in faces)
    ):
        raise Refusal("Record the D66 injury and the survivor’s D6 XP roll.")
    selected = next((row for row in pool if row["id"] == target), None)
    if not selected:
        raise Refusal("Choose the eligible fighter drawn for service.")
    roll = faces[0] * 10 + faces[1]
    if len(faces) != (3 if roll < 61 else 2):
        raise Refusal("Record a D6 XP roll only if the fighter survives.")
    return selected, roll, faces[2] if roll < 61 else 0


def resolve(op, pool, mode, faces, target, name, context):
    if mode == "covered":
        if not context["coveredBy"] or faces != [] or target:
            raise Refusal(
                "Only the arbitrator can count a prior secondment for this loss."
            )
        return None, {
            "summary": "The arbitrator counted a prior secondment for this loss.",
            "credits": 0,
            "fighter": "",
            "covered_by": context["coveredBy"],
        }
    if display(pool)["manual"]:
        if mode != "done" or faces != [] or target:
            raise Refusal("Check the fighters eligible for service first.")
        return None, {
            "summary": "Resolved on the tabletop" if pool else "No eligible fighters",
            "credits": 0,
            "fighter": "",
        }
    selected, rolled, xp = _draw(pool, mode, faces, target)
    fighter = Miniature.objects.get(pk=selected["id"])
    slot = Slot.objects.select_related("picklist").get(pk=selected["slot"])
    effective = 66 if rolled >= 61 else rolled
    results = list(
        slot.picklist.available_members()
        .select_related("pickable")
        .filter(roll_low__lte=effective, roll_high__gte=effective)
    )
    if len(results) != 1:
        raise Refusal("Ask the arbitrator to check the Lasting Injury table.")
    injury = results[0].pickable
    # Journal the actual dice. The selected result records the substitution.
    roll = op.roll(slot, miniature=fighter, rolled=rolled, note=name)
    picked = op.choose(
        Assignment.objects.get(pk=selected["anchor"]),
        injury,
        slot=slot,
        miniature=fighter,
        roll=roll,
    )
    fighter.refresh_from_db()
    if (fighter.status == Status.DEAD) != (effective == 66):
        raise Refusal(
            "Ask the arbitrator to check the status changes on the Lasting Injury table."
        )
    credits = 0
    parts = [
        str(rolled) if rolled == effective else f"{rolled} → {effective}",
        injury.name,
    ]
    if xp:
        op.tally(Assignment.objects.get(pk=selected["counter"]), xp, note=name)
        parts.append(f"+{xp} XP")
    else:
        equipment = Assignment.objects.filter(
            pk__in=selected["gear"], miniature_root=fighter, archived=False
        )
        for item in equipment.order_by("pk"):
            op.remove(item, note=name)
        if selected["items"]:
            parts.append("Lost " + ", ".join(selected["items"]))
        credits = selected["price"]
        op.receive_credits(credits, name)
    return fighter, {
        "summary": " · ".join(parts),
        "fighter": fighter.name,
        "target": selected["id"],
        "status": fighter.status,
        "rolled": rolled,
        "effective": effective,
        "injury": str(picked.pk),
        "credits": credits,
        "xp": xp,
        "lost": selected["affected"] if not xp else [],
        "pool": [item["id"] for item in pool],
    }

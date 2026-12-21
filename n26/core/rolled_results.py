"""Preview and journal a roll table within an action confirmation."""

import re

from django.core.exceptions import ValidationError
from django.db.models import Prefetch

from n26.core import asset_rewards
from n26.core.models import ActionRecord, Assignment, LedgerEvent, Miniature
from n26.core.operations import LibraryError, Refusal
from n26.library.models import ApplyChange, Dice, Pickable, Profile, StatlineTypeStat
from n26.library.roll_tables import validate_reward


def definition(table):
    changes = ApplyChange.objects.select_related(
        "give_gang_credits", "counter_change__counter"
    )
    results = []
    for result in (
        table.results.order_by("created", "pk")
        .select_related("effects", "replacement_profile__profile_type", "boon_type")
        .prefetch_related(Prefetch("effects__changes", queryset=changes))
    ):
        effects = []
        for member in result.effects.changes.all():
            counter = member.counter_change
            try:
                validate_reward(
                    counter or member.give_gang_credits,
                    member.reward_dice,
                    member.for_participant,
                    table.participant_action_id,
                    result.replacement_profile_id,
                )
            except ValidationError as error:
                raise LibraryError(
                    f"{result} has an invalid change. {error.messages[0]}"
                ) from error
            effects.append(
                {
                    "dice": member.reward_dice,
                    "participant": member.for_participant,
                    "amount": counter.amount
                    if counter
                    else member.give_gang_credits.amount,
                    "mode": counter.mode if counter else "credits",
                    "counter": str(counter.counter_id) if counter else "",
                    "minimum": counter.counter.minimum if counter else 0,
                    "name": counter.counter.name if counter else "Stash",
                }
            )
        results.append(
            {
                "name": result.name,
                **({"verdict": result.verdict} if result.verdict else {}),
                "bands": result.bands,
                "changes": effects,
                "gangEffect": result.gang_effect,
                **(
                    {
                        "boon": {
                            "type": str(result.boon_type_id),
                            "label": result.boon_type.label_singular,
                            "source": result.boon_source,
                            "guidance": result.boon_guidance,
                        }
                    }
                    if result.boon_type_id
                    else {}
                ),
                **(
                    {
                        "replacement": {
                            "id": str(result.replacement_profile_id),
                            "name": result.replacement_profile.name,
                            "version": str(result.replacement_profile.modified),
                            "shape": str(
                                result.replacement_profile.profile_type.statline_type_id
                            ),
                            "rolls": result.replacement_rolls or [],
                        }
                    }
                    if result.replacement_profile_id
                    else {}
                ),
            }
        )
    inputs = {}
    if table.gang_picklist_id:
        picklist = table.gang_picklist
        inputs["choice"] = {
            "id": str(picklist.pk),
            "label": picklist.name,
            "options": [
                {
                    "value": str(m.pickable_id),
                    "label": m.label_override or m.pickable.name,
                    **(
                        {"name": m.pickable.name}
                        if table.match_slot_type_id and m.label_override
                        else {}
                    ),
                }
                for m in picklist.available_members()
                .filter(
                    pack__archived=False,
                    picklist__archived=False,
                    picklist__staged=False,
                    picklist__pack__archived=False,
                )
                .order_by("position", "pk")
            ],
        }
    if table.match_slot_type_id:
        inputs["match"] = {
            "slot": str(table.match_slot_type_id),
            **({"fixed": True} if table.fixed_match else {}),
            "label": table.match_slot_type.name,
            "when": str(table.match_when_id) if table.match_when_id else "",
        }
    if table.participant_action_id:
        inputs["previous"] = {
            "id": str(table.participant_action_id),
            "label": table.participant_action.name,
        }
    return {
        **inputs,
        "roll_table": True,
        "dice": table.dice,
        "modifiers": table.adjustments,
        "results": results,
    }


def _match_choice(gang, match, choice):
    picks = Assignment.objects.filter(gang=gang, archived=False)
    if match["when"] and not picks.filter(pickable_id=match["when"]).exists():
        return
    held = list(
        picks.filter(pickable__slot_type_id=match["slot"])
        .order_by("pk")
        .values_list("pickable_id", "pickable__name")
    )
    if len(held) == 1:
        # Two slot types can represent different facts about the same options.
        # Only match their underlying names, never a picklist's display labels.
        key, name = held[0]
        options = choice["options"]
        matches = [o for o in options if o["value"] == str(key)] or [
            o
            for o in options
            if o.get("name", o["label"]).casefold() == name.casefold()
        ]
        if len(matches) == 1:
            choice["matched"] = {"value": matches[0]["value"], "label": name}
            if match.get("fixed"):
                choice["fixed"] = True
            return
    choices = ", ".join(name for _, name in held)
    choice["reminder"] = (
        f"Check your gang’s {match['label']} ({choices}) before choosing."
        if held
        else f"Your gang has no {match['label']}. Check before choosing."
    )


def preview(record, table):
    from n26.core.post_cycle import action_credit_bonuses

    target = definition(table)
    boons = [row["boon"] for row in target["results"] if row.get("boon")]
    if boons:
        if any(rule != boons[0] for rule in boons[1:]):
            raise LibraryError("A roll table needs one shared holding choice.")
        target["boon"] = asset_rewards.preview(record, boons[0])
    bonuses = None
    for row in target["results"]:
        for change in row["changes"]:
            if change["mode"] == "credits":
                if bonuses is None:
                    bonuses = action_credit_bonuses(record)
                change["bonuses"] = bonuses
                break
    if choice := target.get("choice"):
        if not choice["options"]:
            raise Refusal("This gang choice has no available options.")
        held = list(
            Assignment.objects.select_related("ledger_entry").filter(
                gang=record.gang,
                archived=False,
                pickable_id__in=table.gang_picklist.members.values("pickable_id"),
            )
        )
        if len(held) > 1 or any(
            str(a.pickable_id) not in {o["value"] for o in choice["options"]}
            or a.caused_by_id
            or a.chosen_for_holding_id
            or a.materialised_from_id
            or a.chosen_for_id
            or a.ledger_entry.paid
            for a in held
        ):
            raise Refusal(f"Check the gang’s current {choice['label']} before rolling.")
        choice["current"] = str(held[0].pickable_id) if held else ""
        choice["assignment"] = str(held[0].pk) if held else ""
    if match := target.get("match"):
        _match_choice(record.gang, match, target["choice"])
    participants = {}
    if previous := target.get("previous"):
        if not record.cycle_id:
            raise Refusal("Start this action from an ended cycle.")
        for row in (
            ActionRecord.objects.filter(
                gang=record.gang,
                cycle_id=record.cycle_id,
                action_id=previous["id"],
                state=ActionRecord.State.COMPLETED,
                fighter__membership__archived=False,
                fighter__membership__gang=record.gang,
            )
            .exclude(fighter_id=record.fighter_id)
            .order_by("fighter__name", "fighter_id", "pk")
            .values("fighter_id", "fighter__name", "pk")
        ):
            key = str(row["fighter_id"])
            person = participants.setdefault(
                key, {"value": key, "label": row["fighter__name"], "records": []}
            )
            person["records"].append(str(row["pk"]))
        previous["options"] = list(participants.values())
    if participants and any(row.get("replacement") for row in target["results"]):
        for row in (
            Assignment.objects.filter(
                gang_root=record.gang,
                miniature_root_id__in=participants,
                archived=False,
            )
            .order_by("pk")
            .values("pk", "modified", "miniature_root_id")
        ):
            participants[str(row["miniature_root_id"])].setdefault(
                "equipment", []
            ).append([str(row["pk"]), str(row["modified"])])
    required = {
        (who, c["counter"])
        for r in target["results"]
        for c in r["changes"]
        if c["counter"]
        for who in (participants if c["participant"] else [str(record.fighter_id)])
    }
    balances = {}
    invalid = set()
    for assignment in Assignment.objects.filter(
        gang_root=record.gang,
        miniature_root_id__in={k[0] for k in required},
        archived=False,
        counter_id__in={k[1] for k in required},
    ).select_related("counter_value"):
        who, key = str(assignment.miniature_root_id), str(assignment.counter_id)
        if (who, key) not in required:
            continue
        held_counters = balances.setdefault(who, {})
        if key in held_counters or not hasattr(assignment, "counter_value"):
            invalid.add(who)
            continue
        held_counters[key] = [str(assignment.pk), assignment.counter_value.value]
    invalid.update(w for w, k in required if k not in balances.get(w, {}))
    if invalid:
        if str(record.fighter_id) in invalid or not participants.keys() - invalid:
            raise Refusal("Check the fighters’ counters before rolling.")
        previous["options"] = [p for k, p in participants.items() if k not in invalid]
        for who in invalid:
            balances.pop(who, None)
    return {**target, "balances": balances}


def _roll(op, record, dice, label, source):
    total, faces = source.roll(dice)
    op.event(
        record.fighter,
        LedgerEvent.Kind.ROLLED,
        roll=total,
        dice=dice,
        action_record=record,
        note=label,
    )
    return {
        "faces": faces or [total],
        "total": total,
        "dice": Dice(dice).label,
        "description": label,
    }


def dice_prompts(target):
    """Project only the dice needed by each authored result, in application order."""
    keys = {
        row["cell"]
        for result in target["results"]
        for row in result.get("replacement", {}).get("rolls", [])
    }
    cells = (
        {
            str(c.pk): c
            for c in StatlineTypeStat.objects.filter(pk__in=keys).select_related("stat")
        }
        if keys
        else {}
    )
    options = []
    for result in target["results"]:
        prompts = [
            {
                "dice": Dice(change["dice"]).label,
                "label": change["name"],
                "modifier": change["amount"],
                "participant": change["participant"],
            }
            for change in result["changes"]
            if change["dice"]
        ]
        for row in result.get("replacement", {}).get("rolls", []):
            cell = cells.get(row["cell"])
            if not cell:
                raise Refusal(
                    "Check the replacement profile’s characteristics before rolling."
                )
            prompts.append(
                {
                    "dice": "D6",
                    "label": cell.full_name,
                    "participant": True,
                    "values": [cell.stat.format_value(v) for v in row["values"]],
                }
            )
        options.append(
            {"bands": result["bands"], "label": result["name"], "prompts": prompts}
        )
    return {"options": options}


def resolve(results, raw, total):
    for result in results:
        if {"natural": raw} in result["bands"]:
            return result, True
    for result in results:
        for band in result["bands"]:
            if (
                "natural" not in band
                and (band["low"] is None or band["low"] <= total)
                and (band["high"] is None or total <= band["high"])
            ):
                return result, False
    raise Refusal("This roll has no matching result.")


def _departure(record, participant):
    from n26.core.departure import departure_for

    fighter = Miniature.objects.select_related("membership__gang").get(
        pk=participant["value"],
        membership__gang=record.gang,
        membership__archived=False,
    )
    if not fighter.membership or fighter.membership.caused_by_id:
        return None
    departure = departure_for(fighter)
    if departure.anchor.pk != fighter.membership_id or len(departure.models) != 1:
        return None
    return fighter, departure


def _replace(op, record, departure, replacement, details):
    from n26.core.departure import departure_for

    fighter, leaving = departure
    for root in leaving.stashable:
        op.move(
            root,
            op.gang.stash,
            note=f"{fighter.name} left it behind",
            action_record=record,
        )
    if leaving.stashable:
        details.append(f"Moved paid equipment from {fighter.name} to the stash.")
        leaving = departure_for(fighter)
    for root in leaving.roots:
        op.remove(root, note=record.action.name, action_record=record)
    profile = Profile.objects.get(pk=replacement["id"])
    return op.hire(
        profile,
        profile.name,
        paid=0,
        rating=profile.reference_price(),
        action_record=record,
    )


def _roll_characteristics(op, record, replacement, rolls, source):
    profile_name = replacement["name"]
    cells = {
        str(c.pk): c
        for c in StatlineTypeStat.objects.filter(
            statline_type_id=replacement["shape"]
        ).select_related("stat")
    }
    changes = []
    for row in replacement["rolls"]:
        cell = cells.get(row["cell"])
        if not cell:
            raise Refusal(
                "Check the replacement profile’s characteristics before rolling."
            )
        roll = _roll(op, record, Dice.D6, cell.full_name, source)
        value = cell.stat.format_value(row["values"][roll["total"] - 1])
        roll["description"] = f"{profile_name} gains {cell.full_name} {value}"
        rolls.append(roll)
        changes.append((cell, value, roll["description"]))
    return changes


def apply(op, record, target, selected, source):
    from n26.core.action_records import _counter_change_delta
    from n26.library.models import CounterChange

    def resolve_choice(field, value):
        options = target.get(field, {}).get("options", [])
        if len(options) == 1 and not value:
            return options[0]
        if not options and not value:
            return None
        for option in options:
            if option["value"] == value:
                return option
        raise Refusal("Review your choices before rolling.")

    boon = resolve_choice("boon", selected.get("boon"))
    if target.get("boon") and not boon:
        raise Refusal("No holdings are available for this action.")
    if boon and boon.get("unrecorded") and selected.get("override") != boon["value"]:
        raise Refusal("Confirm the opponent before continuing.")
    chosen = resolve_choice("choice", selected.get("choice"))
    participant = resolve_choice("previous", selected.get("participant"))
    current = target.get("choice", {}).get("current")
    comparison = (
        ("same" if chosen["value"] == current else "different")
        if current and chosen
        else None
    )
    # A correction describes the comparison for this roll only. The result
    # still applies to the assignment actually held by the gang.
    status = selected.get("status")
    fixed = target.get("choice", {}).get("fixed")
    if fixed:
        if (
            not chosen
            or chosen["value"] != target["choice"]["matched"]["value"]
            or status not in (None, "", "yes", "no")
        ):
            raise Refusal("Review the matching gang selection before rolling.")
        active = status == "yes" if status else chosen["value"] == current
        comparison = "same" if active else None
    elif status:
        raise Refusal("Review the roll conditions again.")
    manual = selected.get("modifiers", "")
    keys = manual.split(",") if manual else []
    available = {
        str(i): row
        for i, row in enumerate(target["modifiers"])
        if not row.get("source")
    }
    if len(set(keys)) != len(keys) or not set(keys) <= available.keys():
        raise Refusal("Review the roll modifiers again.")
    modifiers = [
        m
        for i, m in enumerate(target["modifiers"])
        if str(i) in keys or (comparison and m.get("source") == comparison)
    ]
    bonus = sum(m["amount"] for m in modifiers)
    rolls = []
    if target["dice"]:
        roll = _roll(op, record, target["dice"], record.action.name, source)
        total = roll["total"] + bonus
        result, natural = resolve(target["results"], roll["total"], total)
        roll["modifier"] = bonus
        roll["description"] = (
            f"Natural {roll['total']} takes priority." if natural else ""
        )
        rolls.append(roll)
    else:
        (result,) = target["results"]
    details = []
    context = [{"label": m["label"], "value": f"{m['amount']:+}"} for m in modifiers]
    if chosen:
        choice = target["choice"]
        effect = result["gangEffect"]
        label = choice["label"]
        kind = target.get("match", {}).get("label", label)
        context.insert(0, {"label": f"{kind} for this roll", "value": chosen["label"]})
        if (matched := choice.get("matched")) and matched["value"] != chosen["value"]:
            context.insert(0, {"label": f"Gang’s {kind}", "value": matched["label"]})
        if fixed:
            context.insert(
                1,
                {
                    "label": f"{label} for this roll",
                    "value": "Yes" if comparison else "No",
                },
            )
        names = {o["value"]: o["label"] for o in choice["options"]}
        after = current
        if effect:
            after = chosen["value"] if effect == "set" else ""
            if after != current:
                if current:
                    op.remove(
                        Assignment.objects.get(
                            pk=choice["assignment"], gang=op.gang, archived=False
                        ),
                        action_record=record,
                    )
                if after:
                    op.assign(
                        Pickable.objects.get(pk=after),
                        gang=op.gang,
                        action_record=record,
                    )
        if current and after and current != after:
            details.append(f"{label}: {names[current]} → {names[after]}")
        elif current and not after:
            details.append(f"Lost {label} ({names[current]})")
        elif after:
            verb = "Kept" if current else "Gained"
            details.append(f"{verb} {label} ({names[after]})")
        else:
            details.append(f"No change to {label}")
    if participant:
        context.insert(
            0, {"label": target["previous"]["label"], "value": participant["label"]}
        )
    for change in result["changes"]:
        if change["participant"] and not participant:
            continue
        amount = change["amount"]
        if change["dice"]:
            extra = _roll(op, record, change["dice"], change["name"], source)
            amount += extra["total"]
            extra["modifier"] = change["amount"]
            rolls.append(extra)
        if change["mode"] == "credits":
            before = op.gang.recompute_credits()
            total_credits = amount + sum(b["amount"] for b in change.get("bonuses", []))
            if before is not None and before + total_credits > 2147483647:
                raise Refusal("The stash cannot hold that many credits.")
            op.receive_credits(amount, result["name"], action_record=record)
            details.append(f"Stash +{amount}¢")
            for bonus in change.get("bonuses", []):
                op.receive_credits(bonus["amount"], bonus["name"], action_record=record)
                details.append(f"{bonus['name']} {bonus['amount']:+}¢")
        else:
            who = (
                participant["value"]
                if change["participant"]
                else str(record.fighter_id)
            )
            pk = target["balances"][who][change["counter"]][0]
            balance = Assignment.objects.select_related("counter", "counter_value").get(
                pk=pk, gang_root=op.gang, archived=False
            )
            before = balance.counter_value.value
            configured = CounterChange(
                counter=balance.counter, mode=change["mode"], amount=amount
            )
            delta = _counter_change_delta(configured, before)
            if before + delta > 2147483647:
                raise Refusal("This counter cannot hold that much.")
            if delta:
                op.tally(balance, delta, action_record=record)
            prefix = participant["label"] + "’s " if change["participant"] else ""
            details.append(f"{prefix}{change['name']} {before} → {before + delta}")
    receipt = {"title": result["name"], "details": details, "rolls": rolls}
    if result.get("verdict"):
        receipt["verdict"] = result["verdict"]
    if boon:
        asset_rewards.resolve(
            op, record, target["boon"], boon, receipt, awarded=bool(result.get("boon"))
        )
    if participant and (replacement := result.get("replacement")):
        departure = _departure(record, participant)
        incoming = None
        if departure:
            incoming = _replace(op, record, departure, replacement, details)
            receipt["replacementId"] = str(incoming.pk)
            receipt["description"] = f"{incoming.name} replaced {participant['label']}."
        else:
            receipt["description"] = (
                f"Replace {participant['label']} with {replacement['name']} manually."
            )
            details.append(
                "Linked models prevented automatic replacement. The fighter and their equipment remain on the roster."
            )
        if replacement["rolls"]:
            changes = _roll_characteristics(op, record, replacement, rolls, source)
            if incoming:
                op.set_stats(incoming, changes)
    if context:
        receipt["rollContext"] = context
    return receipt


def _label(band):
    if "natural" in band:
        return f"Natural {band['natural']}"
    low, high = band["low"], band["high"]
    if low is None:
        return f"{high} or less"
    if high is None:
        return f"{low}+"
    return str(low) if low == high else f"{low}–{high}"


def _change(change):
    amount = str(change["amount"])
    if change["dice"]:
        amount = change["dice"].upper() + ("+" + amount if change["amount"] else "")
    if change["mode"] == "credits":
        return ", ".join(
            [
                f"Gain {amount}¢",
                *(f"{b['name']} {b['amount']:+}¢" for b in change.get("bonuses", [])),
            ]
        )
    if change.get("participant"):
        if change["mode"] == "set":
            return f"set {change['name']} to {amount}"
        verb = "gain" if change["mode"] == "add" else "lose"
        return f"{verb} {amount} {change['name']}"
    sign = {"set": "→", "add": "+", "subtract": "−"}[change["mode"]]
    return f"{change['name']} {sign}{amount}"


def summary(target, result):
    base = {"label": "", "description": "", "meta": ""}
    if result:
        if not result["rolls"]:
            return {**base, **result}
        # Older receipts stored the first roll's arithmetic only in the caption.
        first, *rest = result["rolls"]
        if "modifier" not in first:
            match = re.fullmatch(
                r"(\d+) ([+-]\d+) = (-?\d+)\. *(.*)", first["description"]
            )
            if (
                match
                and int(match[1]) == first["total"]
                and int(match[1]) + int(match[2]) == int(match[3])
            ):
                first = {**first, "modifier": int(match[2]), "description": match[4]}
        return {**base, **result, "rolled": True, "rolls": [first, *rest]}
    return {
        **base,
        "title": "Roll " + target["dice"].upper() if target["dice"] else "Extra boon",
        "boon": target.get("boon"),
        "dice": target["dice"].upper(),
        "modifiers": target["modifiers"],
        "choice": {
            **target["choice"],
            "slotLabel": target.get("match", {}).get("label", ""),
        }
        if target.get("choice")
        else None,
        "previous": target.get("previous"),
        "groups": [
            {
                "result": str(i),
                "label": " / ".join(map(_label, row["bands"])),
                "summary": row["name"],
                "items": _items(target, row),
                "gangEffect": row.get("gangEffect"),
                "replacement": row["replacement"]["name"]
                if row.get("replacement") and target["previous"]["options"]
                else "",
                "participantItems": [
                    i
                    for i, c in enumerate(row["changes"])
                    if c.get("participant") and target["previous"]["options"]
                ],
            }
            for i, row in enumerate(target["results"])
            if target["dice"]
        ],
    }


def _items(target, row):
    items = []
    for change in row["changes"]:
        if change.get("participant"):
            if target["previous"]["options"]:
                items.append(_change(change))
        else:
            items.append(_change(change))
    if boon := row.get("boon"):
        items.append(asset_rewards.description(boon))
    if target.get("choice") or (
        row.get("replacement") and target["previous"]["options"]
    ):
        return items
    return items or ["No change."]

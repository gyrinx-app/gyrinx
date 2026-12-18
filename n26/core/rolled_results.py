"""Preview and journal a roll table within an action confirmation."""

from django.db.models import Prefetch

from n26.core.models import Assignment, LedgerEvent
from n26.core.operations import Refusal
from n26.library.models import ApplyChange, Dice


def definition(table):
    changes = ApplyChange.objects.select_related(
        "give_gang_credits", "counter_change__counter"
    )
    results = []
    for result in (
        table.results.order_by("created", "pk")
        .select_related("effects")
        .prefetch_related(Prefetch("effects__changes", queryset=changes))
    ):
        effects = []
        for member in result.effects.changes.all():
            counter = member.counter_change
            effects.append(
                {
                    "dice": member.reward_dice,
                    "amount": counter.amount
                    if counter
                    else member.give_gang_credits.amount,
                    "mode": counter.mode if counter else "credits",
                    "counter": str(counter.counter_id) if counter else "",
                    "name": counter.counter.name if counter else "Stash",
                }
            )
        results.append({"name": result.name, "bands": result.bands, "changes": effects})
    return {
        "roll_table": True,
        "dice": table.dice,
        "modifiers": table.adjustments,
        "results": results,
    }


def preview(record, table):
    from n26.core.post_cycle import action_credit_bonuses

    target = definition(table)
    bonuses = None
    for row in target["results"]:
        for change in row["changes"]:
            if change["mode"] == "credits":
                if bonuses is None:
                    bonuses = action_credit_bonuses(record)
                change["bonuses"] = bonuses
                break
    counters = {
        c["counter"] for r in target["results"] for c in r["changes"] if c["counter"]
    }
    balances = {}
    for assignment in Assignment.objects.filter(
        gang_root=record.gang,
        miniature_root=record.fighter,
        archived=False,
        counter_id__in=counters,
    ).select_related("counter_value"):
        key = str(assignment.counter_id)
        if key in balances or not hasattr(assignment, "counter_value"):
            raise Refusal("Check this fighter’s counters before rolling.")
        balances[key] = [str(assignment.pk), assignment.counter_value.value]
    if counters != balances.keys():
        raise Refusal("This fighter needs a counter used by the roll table.")
    return {**target, "balances": balances}


def _roll(op, record, dice, label):
    faces = (
        [Dice.roll(Dice.D6), Dice.roll(Dice.D6)]
        if dice == Dice.TWO_D6
        else [Dice.roll(dice)]
    )
    total = sum(faces)
    op.event(
        record.fighter,
        LedgerEvent.Kind.ROLLED,
        roll=total,
        dice=dice,
        action_record=record,
        note=label,
    )
    return {
        "faces": faces,
        "total": total,
        "dice": Dice(dice).label,
        "description": label,
    }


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


def apply(op, record, target, selected):
    from n26.core.action_records import _counter_change_delta
    from n26.library.models import CounterChange

    keys = selected.split(",") if selected else []
    available = {str(i): row for i, row in enumerate(target["modifiers"])}
    if len(set(keys)) != len(keys) or not set(keys) <= available.keys():
        raise Refusal("Review the roll modifiers again.")
    modifiers = [available[k] for k in keys]
    bonus = sum(m["amount"] for m in modifiers)
    roll = _roll(op, record, target["dice"], record.action.name)
    total = roll["total"] + bonus
    result, natural = resolve(target["results"], roll["total"], total)
    roll["description"] = f"{roll['total']} {bonus:+} = {total}."
    if natural:
        roll["description"] += f" Natural {roll['total']} takes priority."
    rolls = [roll]
    details = [f"{m['label']} {m['amount']:+}" for m in modifiers]
    for change in result["changes"]:
        amount = change["amount"]
        if change["dice"]:
            extra = _roll(op, record, change["dice"], change["name"])
            amount += extra["total"]
            extra["description"] = (
                f"{change['name']} · {extra['total']} + {change['amount']} = {amount}"
            )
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
            pk = target["balances"][change["counter"]][0]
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
            details.append(f"{change['name']} · {before} → {before + delta}")
    return {"title": result["name"], "details": details, "rolls": rolls}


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
        return " · ".join(
            [
                f"Gain {amount}¢",
                *(f"{b['name']} {b['amount']:+}¢" for b in change.get("bonuses", [])),
            ]
        )
    sign = {"set": "→", "add": "+", "subtract": "−"}[change["mode"]]
    return f"{change['name']} {sign}{amount}"


def summary(target, result):
    base = {"label": "", "description": "", "meta": ""}
    if result:
        return {**base, **result}
    return {
        **base,
        "title": "Roll " + target["dice"].upper(),
        "modifiers": target["modifiers"],
        "groups": [
            {
                "result": str(i),
                "label": " / ".join(map(_label, row["bands"])),
                "summary": row["name"],
                "items": [_change(c) for c in row["changes"]] or ["No change."],
            }
            for i, row in enumerate(target["results"])
        ],
    }

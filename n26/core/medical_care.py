"""Quote critical care before rolling, then journal the patient's result once."""

from n26.core.action_payments import Balance, Quote, QuotedLine, Resource
from n26.core.models import ActionRecord, Assignment, LedgerEvent, Miniature
from n26.core.operations import Refusal
from n26.core.status import Status
from n26.library.models import Dice


def definition(care):
    return {
        "base": care.base_price,
        "unit": care.supply_price,
        "stabilised": care.stabilised_from,
        "tens": care.injury_tens,
        "slot": str(care.injury_slot_id),
        "discount_counter": str(care.discount_counter_id or ""),
        "supplier_profile": str(care.supplier_profile_id or ""),
        "supply_discount": care.supply_discount,
        "conflicts": sorted(
            str(key) for key in care.conflicting_actions.values_list("pk", flat=True)
        ),
    }


def suppliers(record, care):
    if not care.supplier_profile_id or not care.supply_discount:
        return []
    used = set()
    for receipt in ActionRecord.objects.filter(
        gang_id=record.gang_id,
        cycle_id=record.cycle_id,
        state=ActionRecord.State.COMPLETED,
        review__target__care__isnull=False,
    ).values_list("review__target", flat=True):
        if isinstance(receipt, dict):
            used.update(row["key"] for row in receipt.get("suppliers", []))
    return [
        {"key": str(row.pk), "label": row.name}
        for row in Miniature.objects.filter(
            membership__gang_id=record.gang_id,
            membership__archived=False,
            membership__profile_id=care.supplier_profile_id,
        )
        .exclude(status__in=[Status.DEAD, Status.RECOVERY])
        .order_by("name", "pk")
        .only("id", "name")
        if str(row.pk) not in used
    ]


def options(record, care):
    from n26.core.effect_removal import discount

    value, source = discount(record, care)
    return {
        "basePrice": care.base_price,
        "supplyPrice": care.supply_price,
        "discount": value,
        "discountSource": source,
        "supplyDiscount": care.supply_discount,
        "suppliers": suppliers(record, care),
        "balance": record.gang.recompute_credits(),
    }


def price(record, care, terms):
    plan = terms.get("plan")
    if plan not in {"decline", "treat"}:
        raise Refusal("Choose whether to pay for treatment.")
    if plan == "decline":
        return {
            "price": 0,
            "units": 0,
            "suppliers": [],
            "base": 0,
            "supplies": 0,
            "discount": 0,
            "discount_source": "",
            "supply_discount": 0,
        }
    opts = options(record, care)
    units = terms.get("units", 0)
    keys = terms.get("suppliers", [])
    if (
        type(units) is not int
        or units < 0
        or units > (2147483647 - care.base_price) // care.supply_price
    ):
        raise Refusal("Enter a valid number of supplies.")
    if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
        raise Refusal("Choose an available supplier.")
    chosen = [row for row in opts["suppliers"] if row["key"] in keys]
    if len(chosen) != len(keys) or (
        chosen and (len(chosen) - 1) * care.supply_discount >= units * care.supply_price
    ):
        raise Refusal("Choose available suppliers for these extra supplies.")
    extras = units * care.supply_price
    saving = min(extras, len(chosen) * care.supply_discount)
    reduction = min(care.base_price + extras - saving, opts["discount"])
    return {
        "price": care.base_price + extras - saving - reduction,
        "units": units,
        "suppliers": chosen,
        "base": care.base_price,
        "supplies": extras,
        "discount": reduction,
        "discount_source": opts["discountSource"],
        "supply_discount": saving,
    }


def quote(record, care, terms, base):
    amount = price(record, care, terms)["price"]
    if not amount:
        return base
    return Quote.coalesce(
        [
            *base.lines,
            QuotedLine(
                balance=Balance(Resource.CREDITS, str(record.gang_id)),
                amount=amount,
                available=record.gang.recompute_credits(),
                name="Treatment",
            ),
        ]
    )


def equipment(record, patient):
    from n26.core.card import build_card
    from n26.core.post_battle import _equipment_disposal

    card = build_card(patient)
    assignments = {
        str(row.pk): row
        for row in Assignment.objects.filter(
            gang_root_id=record.gang_id, archived=False
        ).only("id", "caused_by_id", "parent_id", "miniature_root_id", "gang_id")
    }
    roots, affected, names, exclusions = _equipment_disposal(card, assignments)
    return {
        "roots": sorted(str(row.pk) for row in roots),
        "affected": sorted(affected),
        "names": sorted(names),
        "exclusions": sorted(exclusions),
    }


def injury_table(care):
    slot = care.injury_slot
    members = list(slot.picklist.available_members().select_related("pickable"))
    result = {}
    for unit in range(1, 7):
        key = 10 * care.injury_tens + unit
        rows = slot.picklist.landing(key, members)
        if len(rows) != 1 or rows[0].pickable.slot_type_id != slot.slot_type_id:
            raise Refusal(f"The injury table needs one result for {key}.")
        result[str(key)] = {
            "key": str(rows[0].pickable_id),
            "name": rows[0].pickable.name,
        }
    return result


def preview(record, config, patient, terms):
    from n26.core.model_treatment import lasting_effects

    care = config.medical_care
    charges = price(record, care, terms)
    kit = terms.get("kit", "keep")
    if kit not in {"keep", "stash", "lost"}:
        raise Refusal("Choose what happens to equipment if the fighter dies.")
    return {
        **charges,
        "conflicts": sorted(
            str(key) for key in care.conflicting_actions.values_list("pk", flat=True)
        ),
        "care": True,
        "treatment": True,
        "subject": str(patient.pk),
        "patient": str(patient.pk),
        "subject_name": patient.name,
        "patient_name": patient.name,
        "actor": record.fighter.name,
        "status_revision": patient.status_revision,
        "plan": terms["plan"],
        "kit": kit,
        "equipment": equipment(record, patient) if kit != "keep" else {},
        "threshold": config.threshold,
        "stabilised": care.stabilised_from,
        "tens": care.injury_tens,
        "table": injury_table(care) if terms["plan"] == "treat" else {},
        "markers": [
            str(key)
            for key in lasting_effects(record, config, patient)
            .filter(critical_effect=True)
            .values_list("pk", flat=True)
        ],
    }


def apply(op, record, config, target):
    from n26.core.model_treatment import candidates
    from n26.library.models import Pickable

    care = config.medical_care
    patient = candidates(record, config).get(pk=target["subject"])
    roll = None
    adjusted = None
    injury = None
    injury_roll = None
    if target["plan"] == "treat":
        roll = Dice.roll(Dice.D6)
        adjusted = roll + target["units"]
        op.event(
            patient,
            LedgerEvent.Kind.ROLLED,
            roll=roll,
            dice=Dice.D6,
            roll_modifier=target["units"],
            action_record=record,
            note=str(record.action),
        )
    if adjusted is None or adjusted < care.stabilised_from:
        status = Status.DEAD
        for root in Assignment.objects.filter(
            gang_root_id=record.gang_id, pk__in=target["equipment"].get("roots", [])
        ):
            if target["kit"] == "stash":
                op.move(
                    root,
                    record.gang.stash,
                    note=str(record.action),
                    action_record=record,
                )
            else:
                op.remove(root, note=str(record.action), action_record=record)
    else:
        status = Status.RECOVERY
        for row in Assignment.objects.filter(
            gang_root_id=record.gang_id, pk__in=target["markers"]
        ):
            op.remove(row, before_pick=row, action_record=record)
        if adjusted < config.threshold:
            injury_roll = 10 * care.injury_tens + Dice.roll(Dice.D6)
            slot = care.injury_slot
            roll_event = op.roll(
                slot,
                miniature=patient,
                rolled=injury_roll,
                action_record=record,
                note=f"{record.action} · fixed tens die {care.injury_tens}",
            )
            row = target["table"][str(injury_roll)]
            anchor = (
                Assignment.objects.filter(
                    miniature_root=patient, slot=slot, archived=False, removes=False
                )
                .order_by("pk")
                .first()
            )
            if anchor is None:
                anchor = op.assign(slot, miniature=patient, action_record=record)
            op.choose(
                anchor,
                Pickable.objects.get(pk=row["key"]),
                roll=roll_event,
                action_record=record,
            )
            injury = row["name"]
    op.set_status(patient, status, note=str(record.action), action_record=record)
    return {
        "roll": roll,
        "modified": adjusted,
        "status": status,
        "injury_roll": injury_roll,
        "injury": injury,
    }


def treatment_charges(target):
    from n26.core.confirm import Fact

    charges = [Fact("Treatment", f"{target['base']}¢")]
    if target["units"]:
        charges.append(
            Fact(
                "Extra supplies",
                f"{target['supplies']}¢",
                sub=f"+{target['units']} to the D6",
            )
        )
    if target["supply_discount"]:
        charges.append(
            Fact(
                "Suppliers",
                f"−{target['supply_discount']}¢",
                sub=", ".join(row["label"] for row in target["suppliers"]),
            )
        )
    if target["discount"]:
        charges.append(Fact(target["discount_source"], f"−{target['discount']}¢"))
    return charges


def summary(target, result):
    name = target["subject_name"]
    declined = target["plan"] == "decline"
    kit = {
        "keep": "Equipment stays on the card",
        "stash": "Move eligible equipment to the stash",
        "lost": "Remove eligible equipment",
    }[target["kit"]]
    if result is None:
        low = target["stabilised"]
        high = target["threshold"]
        fatal = "1" if low == 2 else f"1–{low - 1}"
        injury = str(low) if high == low + 1 else f"{low}–{high - 1}"
        groups = []
        if not declined:
            if low > 1:
                groups.append({"label": fatal, "result": "death", "summary": "Death"})
            groups.extend(
                [
                    {
                        "label": injury,
                        "result": "injury",
                        "summary": "Lasting injury and Recovery",
                    },
                    {"label": f"{high}+", "result": "recovery", "summary": "Recovery"},
                ]
            )
        return {
            "label": "",
            "title": f"Decline treatment for {name}"
            if declined
            else f"{target['actor']} will escort {name}",
            "description": f"{name} will die without a roll. {kit}."
            if declined
            else f"If {name} dies, {kit[0].lower()}{kit[1:]}.",
            "groups": groups,
            "meta": "",
        }
    dead = result["status"] == Status.DEAD
    return {
        "label": "",
        "title": f"{name} died" if dead else f"{name} went into Recovery",
        "description": "Treatment was declined. No payment or roll."
        if declined
        else "",
        "details": [kit] if dead else [],
        "meta": "",
    }

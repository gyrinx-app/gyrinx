"""Freeze and apply the selected branch of an authored fighter check."""

from django.db.models import F, Q

from n26.core import equipment_disposal
from n26.core.action_participants import cycle_history
from n26.core.models import Assignment, LedgerEvent, Miniature
from n26.core.status import Status


def ids(rows):
    return sorted(str(key) for key in rows.values_list("pk", flat=True))


def eligible(roster, record, config):
    roster = roster.exclude(membership__profile__in=config.excluded_profiles.all())
    if not config.cycle_injuries.exists():
        return roster.exclude(status=Status.DEAD)
    # Post-battle receipts identify the battle's cycle even when the pick's
    # ledger event predates direct attribution of actions to a cycle.
    recent = (
        Assignment.objects.filter(
            pk__in=LedgerEvent.objects.filter(
                Q(cycle_id=record.cycle_id) | Q(battle__cycle_id=record.cycle_id),
                kind__in=[LedgerEvent.Kind.ADDED, LedgerEvent.Kind.GRANTED],
            ).values("assignment_id"),
            gang_root_id=record.gang_id,
            archived=False,
            pickable__in=config.cycle_injuries.all(),
            pickable__modifiers__op_sets_status__status=F("miniature_root__status"),
        ).values("miniature_root_id")
        if record.cycle_id
        else []
    )
    from n26.core.post_cycle import completed_actions

    # An old injury cannot make a dead patient available for another roll
    # after a fighter check settled their fate.
    settled = completed_actions(record.gang, record.cycle_id).filter(
        review__model_result__status=Status.DEAD,
    )
    resolved = [
        row.selected.fighter_id for row in cycle_history(settled) if row.selected
    ]
    return roster.filter(
        ~Q(status__in=[Status.DEAD, Status.CRITICAL]) | Q(pk__in=recent)
    ).exclude(status=Status.DEAD, pk__in=resolved)


def _profile_data(profile):
    line = getattr(profile, "statline", None)
    return (
        {str(cell.statline_type_stat_id): cell.value for cell in line.stats.all()}
        if line
        else {}
    )


def _conversion_change(plan, profile, fold, stat, delta):
    from n26.core.render import _shape_of

    # A retained modifier or a removed injury can change the final value.
    # Show the signed award alone when we cannot predict the whole stat.
    if fold is not None and not fold.changes_for(stat.field_name):
        for column in _shape_of(profile, getattr(profile, "statline", None)):
            if column.stat_id == stat.pk and str(column.pk) in plan["new_values"]:
                raw = fold.card.stat_overrides.get(
                    column.pk, plan["old_values"].get(str(column.pk))
                )
                if raw and str(raw).isdigit():
                    before = int(raw)
                    return f"{stat.full_name} {before} → {stat.shift(before, delta)}"
    return f"{stat.full_name} {delta:+d}"


def branch(record, patient, result, *, fold=None):
    details = []
    rows = []
    summary = []
    plan = {"result": str(result.pk), "details": details}

    def fact(label, value, separator=" · "):
        rows.append({"label": label, "value": value})
        details.append(f"{label}{separator}{value}")

    if result.profile_id:
        old = patient.membership.profile
        profile = result.profile
        plan["profile"] = str(profile.pk)
        # Preserve base values. Existing advancements, injuries and other
        # modifiers still fold over those values on the converted fighter.
        plan["old_values"] = _profile_data(old)
        plan["new_values"] = _profile_data(profile)
        summary.append(f"{patient.name} converts to {profile.name}.")
        details.append(f"{old.name} → {profile.name}")
        if profile.built_ins_id:
            grants = (
                profile.built_ins.members.filter(archived=False)
                .filter(Q(rule__isnull=False) | Q(subtype__isnull=False))
                .select_related("rule", "subtype")
            )
            for field, label in (("subtype", "Subtypes"), ("rule", "Rules")):
                names = [
                    str(getattr(row, field))
                    for row in grants
                    if getattr(row, f"{field}_id")
                ]
                if names:
                    fact(label, ", ".join(names))
        if not result.stash_equipment:
            summary.append("They keep their equipment.")
            details.append("Equipment · stays with the fighter")
    if result.effects_id:
        from n26.core.advancements import modifier_configuration

        plan["effects"] = str(result.effects_id)
        configurations = []
        plan["modifiers"] = configurations
        modifiers = result.effects.modifiers.select_related(
            "changes_stat__stat"
        ).order_by("pk")
        for modifier in modifiers:
            scope = modifier.scope
            configurations.append(
                [
                    str(modifier.pk),
                    modifier_configuration(scope),
                    modifier_configuration(modifier.effect),
                ]
            )
            # Conditional grants stay attached and follow the live fighter card.
            if not modifier.targets_miniature_id or scope.narrows:
                fact("Granted effect", f"{modifier.effect} ({scope})")
            elif change := modifier.changes_stat:
                if change.mode == "set":
                    fact(change.stat.full_name, f"Set to {change.amount}")
                else:
                    delta = (
                        change.amount if change.mode == "improve" else -change.amount
                    )
                    if change.stat.is_inverted:
                        delta = -delta
                    if result.profile_id:
                        summary.append(
                            _conversion_change(
                                plan,
                                old,
                                fold if len(modifiers) == 1 else None,
                                change.stat,
                                delta,
                            )
                            + "."
                        )
                        details.append(f"{change.stat.full_name} {delta:+d}")
                    else:
                        fact(change.stat.full_name, f"{delta:+d}", separator=" ")
            else:
                fact("Effect", str(modifier.effect))
    if result.clear_effect_type_id:
        from n26.core.effect_removal import held_picks

        held = (
            held_picks(record)
            .filter(
                miniature_root=patient, pickable__slot_type=result.clear_effect_type
            )
            .order_by("pk")
        )
        injuries = list(held.values_list("pk", "pickable__name"))
        plan["remove"] = [str(key) for key, _ in injuries]
        names = [name for _, name in injuries]
        fact(
            result.clear_effect_type.plural_name or result.clear_effect_type.name,
            f"Remove {', '.join(names)}" if names else "None recorded",
        )
    if result.status:
        plan["status"] = result.status
        if result.status == Status.DEAD:
            verdict = "remains dead" if patient.status == Status.DEAD else "dies"
            summary.append(f"{patient.name} {verdict}.")
            details.append(f"Status · {Status.DEAD.label}")
        else:
            fact("Status", Status(result.status).label)
    if result.stash_equipment:
        kit = equipment_disposal.preview(record, patient)
        plan["kit"] = kit
        fact("Equipment to stash", ", ".join(kit["names"]) or "None")
        for exclusion in kit["exclusions"]:
            fact("Equipment exception", exclusion)
    plan["preview"] = {
        "summary": " ".join(summary),
        "rows": rows,
        "disclosure": "Conversion details" if result.profile_id and rows else "",
    }
    return plan


def _retire_profile_grant(op, record, patient, row):
    from collections import defaultdict

    from n26.core.operations import subtree
    from n26.core.owned import is_possession

    dependants = subtree(row)
    children = defaultdict(list)
    pending = []
    for item in dependants:
        children[item.caused_by_id].append(item.pk)
        children[item.parent_id].append(item.pk)
        if not item.archived and (item.counter_id or is_possession(item.assignable)):
            pending.append(item.pk)

    # Retaining equipment also retains its whole package, including grants
    # reached through an intermediate rule that is not itself equipment.
    retained = set()
    while pending:
        key = pending.pop()
        if key not in retained:
            retained.add(key)
            pending.extend(children[key])
    removed = {row.pk, *(item.pk for item in dependants)} - retained
    for item in dependants:
        if item.pk not in retained:
            continue
        if item.caused_by_id in removed:
            item.caused_by = patient.membership
            item.save(update_fields=["caused_by", "modified"])
        if item.parent_id in removed:
            op.move(item, patient, note=str(record.action), action_record=record)
    op.remove(row, note=str(record.action), action_record=record)


def _convert(op, record, patient, profile, plan):
    from n26.library.models import StatlineTypeStat

    membership = patient.membership
    old = membership.profile
    # Replace the old profile's equipment access and ranks, while keeping
    # purchases, XP, advancements and gear already on the card.
    retiring = list(
        Assignment.objects.filter(miniature_root=patient, archived=False).filter(
            Q(subtype__isnull=False)
            | (Q(collection__isnull=False) | Q(rule__isnull=False))
            & Q(materialised_for=membership)
        )
    )
    for row in retiring:
        _retire_profile_grant(op, record, patient, row)
    values = plan["old_values"]
    current = {
        str(pk): value
        for pk, value in patient.stat_overrides.values_list(
            "statline_type_stat_id", "value"
        )
    }
    changed = {
        key: values.get(key, "-")
        for key in set(values) | set(plan["new_values"])
        if key not in current and values.get(key) != plan["new_values"].get(key)
    }
    op.set_stats(
        patient,
        [
            (
                cell,
                changed[str(cell.pk)],
                f"{record.action} · keep {cell.stat.full_name}",
            )
            for cell in StatlineTypeStat.objects.filter(pk__in=changed).select_related(
                "stat"
            )
        ],
    )
    from n26.core.models import ProfileRole

    ProfileRole.objects.update_or_create(
        assignment=membership,
        defaults={"role": ProfileRole.Role.PRIMARY, "converted_from": old},
    )
    # Memberships loaded by older callers can cache an absent profile role.
    membership.refresh_from_db()
    membership.profile = profile
    membership.save(update_fields=["profile", "modified"])
    membership.chosen_options.all().delete()
    op.reconcile_defaults(
        membership, fresh=[profile.built_ins] if profile.built_ins_id else []
    )
    op.event(
        patient,
        LedgerEvent.Kind.AMENDED,
        note=f"{old} → {profile}"[:255],
        action_record=record,
    )
    op.touched(patient)


def apply(op, record, result, target, plan):
    patient = Miniature.objects.select_related("membership__profile").get(
        pk=target["subject"], membership__gang=record.gang
    )
    for row in Assignment.objects.filter(
        pk__in=plan.get("remove", []), gang_root=record.gang
    ):
        op.remove(row, before_pick=row, action_record=record)
    if result.profile_id:
        _convert(op, record, patient, result.profile, plan)
    if result.effects_id:
        op.assign(result.effects, miniature=patient, paid=0, action_record=record)
    if "kit" in plan:
        equipment_disposal.apply(op, record, patient, plan["kit"], "stash")
    if result.status:
        op.set_status(
            patient, result.status, note=str(record.action), action_record=record
        )

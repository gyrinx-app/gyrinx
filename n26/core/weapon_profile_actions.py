"""Select equipped weapon profiles and apply reviewed library modifiers."""

from collections import Counter
from dataclasses import replace

from django.db.models import Exists, F, OuterRef, Q
from django.utils import timezone

from n26.core import select, weapon_improvements
from n26.core.card import (
    build_gang_card,
    build_modifier_index,
    carriers,
    project_counters,
)
from n26.core.effects import compute, compute_gang
from n26.core.hire_policy import fixed_equipment
from n26.core.models import ActionRecord, CampaignCycleTransition, Miniature
from n26.core.models.action_record import WeaponProfileChange
from n26.core.operations import Refusal
from n26.core.post_cycle import ending_for
from n26.core.render import _weapon_changes, build_statline
from n26.core.status import INACTIVE
from n26.library.models import ImproveWeapon, ModifyWeaponProfile, Weapon


def active_changes():
    ended = CampaignCycleTransition.objects.filter(
        Q(kind="advanced", previous_cycle=OuterRef("expires_with_id"))
        | Q(kind="finished", current_cycle=OuterRef("expires_with_id"))
    )
    return (
        WeaponProfileChange.objects.filter(
            ~Exists(ended),
            Q(record__isnull=True)
            | Q(
                record__state=ActionRecord.State.COMPLETED,
                record__gang_id=F("assignment__gang_root_id"),
            ),
        )
        .select_related("stat", "trait")
        .order_by("created", "pk")
    )


def clone_permanent_changes(assignment_map):
    profiles = {
        pk: clone
        for pk, clone in assignment_map.items()
        if clone.weapon_profile_id and not clone.archived
    }
    if not profiles:
        return
    permanent = active_changes().filter(
        assignment_id__in=profiles, expires_with__isnull=True
    )
    WeaponProfileChange.objects.bulk_create(
        [
            WeaponProfileChange(
                assignment=profiles[row.assignment_id],
                cloned_acquired_at=row.cloned_acquired_at or row.created,
                stat_id=row.stat_id,
                trait_id=row.trait_id,
                mode=row.mode,
                amount=row.amount,
                source=row.source,
            )
            for row in permanent
        ]
    )


def modifiers(config):
    return config.modifiers.select_related(
        "changes_stat__stat", "adds_assignable__trait"
    ).order_by("pk")


def changes(config):
    rows = []
    for mod in modifiers(config):
        if mod.targets_attached_weapon_id and (change := mod.changes_stat):
            rows.append(
                dict(
                    modifier=str(mod.pk),
                    stat=str(change.stat_id),
                    mode=change.mode,
                    amount=change.amount,
                    label=str(change),
                )
            )
        elif (
            mod.targets_attached_weapon_id
            and mod.adds_assignable_id
            and mod.adds_assignable.trait_id
        ):
            trait = mod.adds_assignable.trait
            rows.append(
                dict(modifier=str(mod.pk), trait=str(trait.pk), label=f"Add {trait}")
            )
        else:
            raise Refusal("This outcome needs a compatible weapon modifier.")
    if not rows:
        raise Refusal("This outcome needs at least one weapon modifier.")
    return rows


def definition(config):
    if isinstance(config, ImproveWeapon):
        return weapon_improvements.definition(config)
    return dict(
        section=str(config.section_id),
        bearer_type=str(config.bearer_type_id),
        excluded_trait=str(config.excluded_trait_id or ""),
        duration=config.duration,
        changes=changes(config),
    )


def projected_stats(profile, projected, configured):
    def cells(state):
        return {
            cell.full_name: cell.value
            for cell in build_statline(
                state.node.assignable, changes_for=_weapon_changes(state)
            ).cells
        }

    before, after = cells(profile), cells(projected)
    names = dict.fromkeys(
        mod.changes_stat.stat.full_name for mod in configured if mod.changes_stat_id
    )
    names.update((name, None) for name in after if after[name] != before.get(name))
    return [
        {
            "label": name,
            "value": f"{before[name]} → {after[name]}"
            if name in before and before[name] != after[name]
            else f"{after[name]} (unchanged)"
            if name in after
            else "No recorded value",
        }
        for name in names
    ]


def equipped_profiles(fold, section_id):
    weapons = []
    for node in fold.card.all_nodes():
        if not node.assignment or node.broadcast or node.suppressed:
            continue
        if isinstance(node.assignable, Weapon):
            weapon = node.assignable
            profiles = [
                fold.weapon(child)
                for child in node.children
                if child.is_weapon_profile and not child.suppressed
            ]
        elif node.is_weapon_profile and node.assignment.miniature_id:
            weapon = node.assignable.weapon
            profiles = [fold.weapon(node)]
        else:
            continue
        if weapon.category_id and weapon.category.section_id == section_id:
            weapons.append((weapon.name, str(node.key), profiles))
    return sorted(weapons, key=lambda entry: (entry[0], entry[1]))


def choices(record):
    from n26.core.action_records import post_payment_counters, quote_for

    balances = (
        post_payment_counters(
            quote_for(record.fighter, record.action, gang=record.gang)
        )
        if record.state == ActionRecord.State.STARTED
        else None
    )
    return [
        row
        for row, _ in roster(
            record, record.outcome.operation, counter_balances=balances
        )
    ]


def roster(record, config, *, counter_balances=None):
    if isinstance(config, ImproveWeapon):
        yield from weapon_improvements.roster(
            record, config, counter_balances=counter_balances
        )
        return
    card = project_counters(
        build_gang_card(record.gang, with_statlines=True), counter_balances
    )
    index = build_modifier_index(carriers(card, *card.members.values()))
    compute_gang(card, index)
    members = (
        Miniature.objects.filter(
            membership__gang=record.gang,
            membership__archived=False,
            membership__profile__profile_type_id=config.bearer_type_id,
        )
        .exclude(status__in=INACTIVE)
        .exclude(pk__in=fixed_equipment(record.gang))
        .order_by("name", "pk")
    )
    configured = list(modifiers(config))
    acquired = timezone.now()
    proposed = [
        WeaponProfileChange(
            stat=mod.changes_stat.stat,
            mode=mod.changes_stat.mode,
            amount=mod.changes_stat.amount,
            source=record.action.name,
            created=acquired,
        )
        if mod.changes_stat_id
        else WeaponProfileChange(
            trait=mod.adds_assignable.trait, source=record.action.name, created=acquired
        )
        for mod in configured
    ]
    gains = [
        str(mod.adds_assignable.trait)
        for mod in configured
        if mod.adds_assignable_id and mod.adds_assignable.trait_id
    ]
    excluded = config.excluded_trait
    for member in members:
        member_card = card.members.get(member.pk)
        if member_card is None:
            continue
        fold = compute(member_card, index)
        weapons = equipped_profiles(fold, config.section_id)
        totals = Counter(name for name, _, _ in weapons)
        seen = Counter()
        for weapon_name, weapon_key, profiles in weapons:
            seen[weapon_name] += 1
            name = (
                weapon_name
                if totals[weapon_name] == 1
                else f"{weapon_name} ({seen[weapon_name]})"
            )
            blocked = (
                any(
                    select.key(excluded) in profile.matchable().assignables
                    for profile in profiles
                )
                if excluded
                else False
            )
            for profile in weapon_improvements.playable_profiles(profiles):
                if profile.node.assignment is None:
                    continue
                projected = (
                    compute(
                        replace(member_card, granted=[]),
                        index,
                        proposed_profile=profile.node.key,
                        proposed_changes=proposed,
                    ).weapon(profile.node)
                    if not blocked
                    else None
                )
                yield (
                    {
                        "value": str(profile.node.key),
                        "fighter": member.name,
                        "fighterKey": str(member.pk),
                        "weaponKey": weapon_key,
                        "stat_changes": projected_stats(profile, projected, configured)
                        if projected
                        else [],
                        "trait_changes": gains,
                        "weapon": name,
                        "profile": profile.node.assignable.name or "Standard profile",
                        "traits": ", ".join(profile.trait_names),
                        "reason": f"Already has {excluded}" if blocked else "",
                    },
                    profile,
                )


def preview(record, config, terms, *, counter_balances=None):
    if isinstance(config, ImproveWeapon):
        return weapon_improvements.preview(
            record, config, terms, counter_balances=counter_balances
        )
    chosen = next(
        (
            (row, profile)
            for row, profile in roster(
                record, config, counter_balances=counter_balances
            )
            if row["value"] == terms.get("profile") and not row["reason"]
        ),
        None,
    )
    if chosen is None:
        raise Refusal("Choose an available weapon profile from this gang.")
    row, _ = chosen
    expires = None
    duration = "Permanent"
    expired = False
    if config.duration == ModifyWeaponProfile.Duration.NEXT_CYCLE:
        if not record.cycle_id:
            raise Refusal("Choose a completed campaign cycle for this action.")
        ending = ending_for(record.cycle.campaign, record.cycle_id)
        if not ending:
            raise Refusal("This cycle is still in progress.")
        if ending.kind == "advanced":
            expires = ending.current_cycle
            expired = bool(ending_for(record.cycle.campaign, expires.pk))
            duration = f"Through {expires}"
        else:
            expired = True
            duration = "Campaign finished"
        if expired:
            duration += " · Already ended"
    lines = changes(config)
    return {
        **row,
        "changes": lines,
        "duration": duration,
        "expires_with": str(expires.pk) if expires else None,
        "expired": expired,
    }


def receipt_lines(record, *, completed=False):
    from n26.core.action_flow import ReceiptLine

    target = record.review["target"]
    lines = [
        ReceiptLine(line["label"], line["value"], "") for line in target["stat_changes"]
    ]
    lines.extend(ReceiptLine("Add trait", name, "") for name in target["trait_changes"])
    lines.append(ReceiptLine("Duration", target["duration"], ""))
    if target.get("wholeWeapon"):
        before = target["rating"]
        lines.append(
            ReceiptLine(
                "Weapon credit value",
                f"{before}¢ → {before + target['rating_gain']}¢",
                "",
            )
        )
        return lines
    if completed:
        expired = target["expired"] or (
            target["expires_with"]
            and (
                not record.cycle_id
                or ending_for(record.cycle.campaign, target["expires_with"])
            )
        )
        lines.append(ReceiptLine("Status", "Expired" if expired else "Active", ""))
    elif target["expired"]:
        lines.append(ReceiptLine("Fighter card", "Historical entry only", ""))
    return lines


def bearer_link(record):
    from django.urls import reverse

    bearer = (
        Miniature.objects.filter(
            assignments__pk=record.review["target"].get("weaponKey")
            if record.review["target"].get("wholeWeapon")
            else record.review["target"]["value"],
            assignments__archived=False,
            membership__gang=record.gang,
            membership__archived=False,
        )
        .only("pk", "name")
        .first()
    )
    if bearer is None:
        return {}
    return {
        "weapon_bearer_href": reverse("n26-gang", args=[record.gang_id])
        + f"#model-{bearer.pk}",
        "weapon_bearer_label": f"View {bearer.name}’s card",
    }


def apply(record, target):
    if target["expired"]:
        return
    WeaponProfileChange.objects.bulk_create(
        [
            WeaponProfileChange(
                record=record,
                assignment_id=target["value"],
                expires_with_id=target["expires_with"],
                stat_id=line.get("stat"),
                mode=line.get("mode", ""),
                amount=line.get("amount", 0),
                trait_id=line.get("trait"),
                source=record.action.name,
            )
            for line in target["changes"]
        ]
    )


def receipt(record):
    target = record.review.get("target")
    return (
        isinstance(target, dict)
        and "expires_with" in target
        and (
            not record.payment_id
            or (
                target.get("wholeWeapon")
                and all(
                    line.get("resource") == "credits"
                    for line in record.review.get("price", [])
                )
            )
        )
    )


def undo_snapshot(record):
    if record.state != ActionRecord.State.COMPLETED or not receipt(record):
        raise Refusal("This weapon change cannot be undone on its own.")
    target = record.review["target"]
    if target.get("wholeWeapon"):
        from n26.core.models import Assignment

        if (
            not Assignment.objects.filter(
                pk=target["weaponKey"], gang_root=record.gang, archived=False
            ).exists()
            or WeaponProfileChange.objects.filter(
                assignment_id__in=[p["assignment"] for p in target["profiles"]],
                record__state=ActionRecord.State.COMPLETED,
                created__gt=record.completed_event.created,
            ).exists()
        ):
            raise Refusal("Undo later changes to this weapon first.")
        paid = sum(line["amount"] for line in record.review.get("price", []))
        balance = record.gang.recompute_credits()
        if paid and balance is not None and balance + paid > 2_147_483_647:
            raise Refusal("The stash cannot hold this refund.")
    return {
        "record": str(record.pk),
        "completed": str(record.completed_event_id),
        "revision": record.revision,
    }


def undo(op, record, expected):
    from n26.core.models import LedgerEvent

    if record.state == ActionRecord.State.UNDONE and expected == {
        "record": str(record.pk),
        "completed": str(record.completed_event_id),
        "revision": record.revision - 1,
    }:
        return record
    if expected != undo_snapshot(record):
        raise Refusal("Review this weapon change again before undoing it.")
    target = record.review["target"]
    if target.get("wholeWeapon"):
        weapon_improvements.adjust_rating(
            op, record, target["weaponKey"], -target["rating_gain"]
        )
        paid = sum(line["amount"] for line in record.review.get("price", []))
        if paid:
            op.receive_credits(paid, f"Undo {record.action}", action_record=record)
    record.state = ActionRecord.State.UNDONE
    record.revision += 1
    record.save(update_fields=["state", "revision", "modified"])
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_UNDONE,
        action_record=record,
        note=str(record.action),
    )
    return record

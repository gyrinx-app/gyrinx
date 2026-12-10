"""Select equipped weapon profiles and apply reviewed library modifiers."""

from collections import Counter
from copy import copy

from django.db.models import Exists, F, OuterRef, Q
from django.utils import timezone

from n26.core import select
from n26.core.card import build_gang_card
from n26.core.effects import StatChange
from n26.core.models import ActionRecord, CampaignCycleTransition, Miniature
from n26.core.models.action_record import WeaponProfileChange
from n26.core.operations import Refusal
from n26.core.post_cycle import ending_for
from n26.core.render import _weapon_changes, build_statline
from n26.core.status import Status
from n26.core.trading import computed_members
from n26.library.models import ModifyWeaponProfile, Weapon


def active_changes():
    ended = CampaignCycleTransition.objects.filter(
        Q(kind="advanced", previous_cycle=OuterRef("expires_with_id"))
        | Q(kind="finished", current_cycle=OuterRef("expires_with_id"))
    )
    return (
        WeaponProfileChange.objects.filter(
            ~Exists(ended),
            record__state=ActionRecord.State.COMPLETED,
            record__gang_id=F("assignment__miniature_root__membership__gang_id"),
        )
        .select_related("stat", "trait")
        .order_by("created", "pk")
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
    return dict(
        section=str(config.section_id),
        bearer_type=str(config.bearer_type_id),
        excluded_trait=str(config.excluded_trait_id or ""),
        duration=config.duration,
        changes=changes(config),
    )


def projected_stats(profile, configured, source, acquired):
    projected = copy(profile)
    projected.stat_changes = list(profile.stat_changes)
    for mod in configured:
        if change := mod.changes_stat:
            projected.stat_changes.append(
                StatChange(
                    change.stat, change.mode, change.amount, source, acquired=acquired
                )
            )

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


def roster(record, config):
    card = build_gang_card(record.gang, with_statlines=True)
    folds = computed_members(record.gang, card=card)
    members = (
        Miniature.objects.filter(
            membership__gang=record.gang,
            membership__archived=False,
            membership__profile__profile_type_id=config.bearer_type_id,
        )
        .exclude(status=Status.DEAD)
        .order_by("name", "pk")
    )
    configured = list(modifiers(config))
    acquired = timezone.now()
    gains = [
        str(mod.adds_assignable.trait)
        for mod in configured
        if mod.adds_assignable_id and mod.adds_assignable.trait_id
    ]
    excluded = config.excluded_trait
    for member in members:
        fold = folds.get(member.pk)
        if fold is None:
            continue
        weapons = sorted(
            (
                node
                for node in fold.card.all_nodes()
                if isinstance(node.assignable, Weapon)
                and node.assignment
                and not node.broadcast
                and not node.suppressed
                and node.assignable.category_id
                and node.assignable.category.section_id == config.section_id
            ),
            key=lambda n: (n.name, str(n.key)),
        )
        totals = Counter(node.name for node in weapons)
        seen = Counter()
        for weapon in weapons:
            seen[weapon.name] += 1
            name = (
                weapon.name
                if totals[weapon.name] == 1
                else f"{weapon.name} ({seen[weapon.name]})"
            )
            profiles = [
                fold.weapon(node)
                for node in weapon.children
                if node.is_weapon_profile and not node.suppressed
            ]
            blocked = (
                any(
                    select.key(excluded) in profile.matchable().assignables
                    for profile in profiles
                )
                if excluded
                else False
            )
            for profile in profiles:
                # Some multi-profile weapons carry an empty identity line beside
                # their actual ammunition profiles. It has no stat row on the card.
                if (
                    len(profiles) > 1
                    and not profile.node.assignable.name
                    and getattr(profile.node.assignable, "statline", None) is None
                ):
                    continue
                if profile.node.assignment is None:
                    continue
                yield (
                    {
                        "value": str(profile.node.key),
                        "fighter": member.name,
                        "fighterKey": str(member.pk),
                        "weaponKey": str(weapon.key),
                        "stat_changes": projected_stats(
                            profile, configured, record.action.name, acquired
                        ),
                        "trait_changes": gains,
                        "weapon": name,
                        "profile": profile.node.assignable.name or "Standard profile",
                        "traits": ", ".join(profile.trait_names),
                        "reason": f"Already has {excluded}" if blocked else "",
                    },
                    profile,
                )


def preview(record, config, terms):
    chosen = next(
        (
            (row, profile)
            for row, profile in roster(record, config)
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
    if completed:
        expired = target["expired"] or (
            target["expires_with"]
            and ending_for(record.cycle.campaign, target["expires_with"])
        )
        lines.append(ReceiptLine("Status", "Expired" if expired else "Active", ""))
    elif target["expired"]:
        lines.append(ReceiptLine("Fighter card", "Historical entry only", ""))
    return lines


def bearer_link(record):
    from django.urls import reverse

    bearer = (
        Miniature.objects.filter(
            assignments__pk=record.review["target"]["value"],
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
        isinstance(target, dict) and "expires_with" in target and not record.payment_id
    )


def undo_snapshot(record):
    if record.state != ActionRecord.State.COMPLETED or not receipt(record):
        raise Refusal("This weapon change cannot be undone on its own.")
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

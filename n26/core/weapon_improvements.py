from collections import Counter
from dataclasses import replace

from django.db.models import Prefetch
from django.utils import timezone

from n26.core import select
from n26.core.card import (
    Card,
    Node,
    build_gang_card,
    build_modifier_index,
    carriers,
    project_counters,
)
from n26.core.effects import ComputedWeapon, ModifierIndex, compute, compute_gang
from n26.core.hire_policy import fixed_equipment
from n26.core.models import Assignment, LedgerEvent
from n26.core.models.action_record import WeaponProfileChange
from n26.core.operations import Refusal
from n26.core.render import (
    _weapon_changes,
    build_statline,
    numeric_characteristic,
    relative_weapon_value,
)
from n26.library.models import Modifier, Weapon, WeaponImprovementRank, WeaponProfile


def improvements(rule):
    return rule.improvements.select_related(
        "minimum_stat", "first_rank_requires"
    ).prefetch_related(
        "required_traits",
        "excluded_traits",
        Prefetch(
            "modifiers",
            queryset=Modifier.objects.select_related(
                "changes_stat__stat", "adds_assignable__trait"
            ).order_by("pk"),
        ),
        Prefetch(
            "ranks", queryset=WeaponImprovementRank.objects.select_related("trait")
        ),
    )


def scopes(rule):
    return rule.selectors.prefetch_related(
        "in_categories__categories", "has_traits__traits", "is_one_of__weapons"
    ).order_by("pk")


def definition(rule):
    return {
        "rule": str(rule.pk),
        "rating_gain": rule.rating_gain,
        "include_stash": rule.include_stash,
        "selectors": [str(scope) for scope in scopes(rule)],
        "choices": [
            {
                "id": str(option.pk),
                "name": option.name,
                "requires": sorted(str(t.pk) for t in option.required_traits.all()),
                "excludes": sorted(str(t.pk) for t in option.excluded_traits.all()),
                "ranks": [str(r.trait_id) for r in option.ranks.all()],
                "first_requires": str(option.first_rank_requires_id or ""),
                "minimum": [str(option.minimum_stat_id or ""), option.minimum_value],
                "modifiers": [str(m.pk) for m in option.modifiers.all()],
            }
            for option in improvements(rule)
        ],
    }


def cells(profile):
    return {
        cell.full_name: cell.value
        for cell in build_statline(
            profile.node.assignable, changes_for=_weapon_changes(profile)
        ).cells
    }


def limit_value(stat, raw):
    relative = relative_weapon_value(stat, raw)
    return relative[1] if relative else numeric_characteristic(stat, raw)


def playable_profiles(profiles):
    return [
        p
        for p in profiles
        if len(profiles) == 1
        or p.node.assignable.name
        or getattr(p.node.assignable, "statline", None) is not None
    ]


def profile_improvement(profile, option, source, acquired, host, index):
    facts = set(profile.matchable().assignables)
    printed = profile.node.assignable.traits.all()
    effective = [
        t
        for t in [*printed, *(c.thing for c in profile.added_traits)]
        if select.key(t) in facts
    ]

    def has_trait(trait):
        if trait.annotation:
            return select.key(trait) in facts
        return any(
            t.pack_id == trait.pack_id
            and t.name.casefold() == trait.name.casefold()
            and t.qualifier == trait.qualifier
            for t in effective
        )

    for trait in option.required_traits.all():
        if not has_trait(trait):
            return f"Requires {trait}.", [], []
    for trait in option.excluded_traits.all():
        if has_trait(trait):
            return f"Already has {trait}.", [], []

    before = cells(profile)
    proposals, details = [], []

    def add(**fields):
        proposals.append(WeaponProfileChange(source=source, created=acquired, **fields))

    for mod in option.modifiers.all():
        if not mod.targets_attached_weapon_id:
            raise Refusal("Choose a modifier for the attached weapon.")
        if mod.changes_stat_id:
            effect = mod.changes_stat
            stat = effect.stat
            if option.minimum_stat_id == stat.pk:
                current = before.get(stat.full_name)
                value = limit_value(stat, current) if current is not None else None
                if value is None:
                    return f"No numeric {stat.full_name} value.", [], []
                delta = (
                    effect.amount - value
                    if effect.mode == "set"
                    else (
                        effect.amount
                        if (effect.mode == "worsen") == stat.is_inverted
                        else -effect.amount
                    )
                )
                if value <= option.minimum_value and delta < 0:
                    continue
            add(stat=stat, mode=effect.mode, amount=effect.amount)
        elif mod.adds_assignable_id and (trait := mod.adds_assignable.trait):
            if select.key(trait) not in facts:
                facts.add(select.key(trait))
                effective.append(trait)
                add(trait=trait)
                details.append(("Add trait", str(trait)))
        else:
            raise Refusal(
                "Choose a weapon modifier that changes a characteristic or adds a trait."
            )

    ranks = [r.trait for r in option.ranks.all()]
    if ranks:
        current = max(
            (i for i, t in enumerate(ranks) if select.key(t) in facts), default=-1
        )
        if (
            current < 0
            and option.first_rank_requires_id
            and not has_trait(option.first_rank_requires)
        ):
            return f"Adding {ranks[0]} requires {option.first_rank_requires}.", [], []
        if current + 1 < len(ranks):
            following = ranks[current + 1]
            if current >= 0:
                for trait in ranks[: current + 1]:
                    if select.key(trait) in facts:
                        add(trait=trait, mode="remove")
            add(trait=following)
            if current < 0:
                details.append(("Add trait", str(following)))
            else:
                previous = ranks[current]
                if (
                    previous.name == following.name
                    and previous.annotation
                    and following.annotation
                    and previous.qualifier == following.qualifier
                ):
                    details.append(
                        (
                            following.name,
                            f"{previous.annotation} → {following.annotation}",
                        )
                    )
                else:
                    details.append(("Trait", f"{previous} → {following}"))
    if not proposals:
        return "", [], []
    projected = compute(
        replace(host, granted=[]),
        index,
        proposed_profile=profile.node.key,
        proposed_changes=proposals,
    ).weapon(profile.node)
    after = cells(projected)
    stat_lines = []
    for label, value in after.items():
        if label not in before or before[label] == value:
            continue
        stat = option.minimum_stat
        if stat and label == stat.full_name:
            start, end = limit_value(stat, before[label]), limit_value(stat, value)
            if end is None or (
                end < option.minimum_value and (start is None or end < start)
            ):
                return (
                    f"{label} would pass its limit of {option.minimum_value}.",
                    [],
                    [],
                )
        stat_lines.append((label, f"{before[label]} → {value}"))

    changes = [
        {"stat": str(c.stat_id), "mode": c.mode, "amount": c.amount}
        if c.stat_id
        else {"trait": str(c.trait_id), **({"mode": c.mode} if c.mode else {})}
        for c in proposals
    ]
    return "", changes, [*stat_lines, *details]


def owned_weapons(record, rule, *, counter_balances=None):
    card = project_counters(
        build_gang_card(record.gang, with_statlines=True), counter_balances
    )
    actor = card.members.get(record.fighter_id)
    if actor is None:
        return
    index = build_modifier_index(carriers(card, *card.members.values()))
    compute_gang(card, index)
    hosts = []
    if not fixed_equipment(record.gang).filter(miniature_id=record.fighter_id).exists():
        hosts.append(([actor], record.fighter.name, str(record.fighter_id), index))
    if rule.include_stash and card.stash_roots:
        stash = Card(None, roots=card.stash_roots)
        copies = [
            Card(None, roots=[node])
            for node in stash.all_nodes()
            if node.assignment
            and (
                isinstance(node.assignable, Weapon)
                or (node.is_weapon_profile and node.assignment.parent_id is None)
            )
        ]
        hosts.append(
            (copies, "Gang stash", "stash", build_modifier_index(carriers(stash)))
        )
    selectors = [scope.as_selector() for scope in scopes(rule)]
    for cards, label, host_id, mod_index in hosts:
        entries = []
        for host in cards:
            fold = compute(host, mod_index)
            nodes = host.all_nodes() if host.miniature else host.roots
            for node in nodes:
                if not node.assignment or node.suppressed or node.broadcast:
                    continue
                if isinstance(node.assignable, Weapon):
                    profiles = [
                        fold.weapon(p)
                        for p in node.children
                        if p.is_weapon_profile and not p.suppressed and p.assignment
                    ]
                    name = node.assignable.name
                elif (
                    isinstance(node.assignable, WeaponProfile)
                    and node.assignment.parent_id is None
                ):
                    profiles = [fold.weapon(node)]
                    name = node.assignable.weapon.name
                else:
                    continue
                profiles = playable_profiles(profiles)
                if profiles and (
                    not selectors
                    or any(
                        selector.matches(p.matchable())
                        for p in profiles
                        for selector in selectors
                    )
                ):
                    entries.append((node, name, profiles, host))
        totals = Counter(name for _, name, _, _ in entries)
        seen = Counter()
        for node, name, profiles, host in sorted(
            entries, key=lambda row: (row[1], str(row[0].key))
        ):
            seen[name] += 1
            yield (
                node,
                name if totals[name] == 1 else f"{name} ({seen[name]})",
                profiles,
                label,
                host_id,
                host,
                mod_index,
            )


def evaluate(profiles, option, source, acquired, host, index):
    writes, groups = [], []
    reason = ""
    for profile in profiles:
        blocked, changes, details = profile_improvement(
            profile, option, source, acquired, host, index
        )
        title = profile.node.assignable.name or (
            "Standard profile" if len(profiles) > 1 else ""
        )
        groups.append(
            {
                "name": title,
                "traits": profile.trait_names,
                "reason": blocked,
                "changes": [
                    {"label": label, "value": value} for label, value in details
                ],
            }
        )
        if blocked and not reason:
            reason = f"{title}: {blocked}" if title else blocked
        writes.append({"assignment": str(profile.node.key), "changes": changes})
    if not reason and not any(group["changes"] for group in groups):
        reason = "This weapon already has the full improvement."
    return reason, writes, groups


def receipt_lines(groups):
    return [
        {
            "label": f"{group['name']} · {line['label']}"
            if group["name"]
            else line["label"],
            "value": line["value"],
        }
        for group in groups
        for line in group["changes"]
    ]


def catalogue_preview(rule, weapon):
    profiles = [
        ComputedWeapon(Node(p, p.pk, is_weapon_profile=True))
        for p in weapon.profiles.selectable()
        .select_related("weapon__statline_type", "statline")
        .prefetch_related(
            "traits",
            "weapon__statline_type__stats__stat",
            "statline__stats__statline_type_stat__stat",
        )
    ]
    profiles = playable_profiles(profiles)
    host = Card(None, roots=[p.node for p in profiles])
    index = ModifierIndex()
    selectors = [s.as_selector() for s in scopes(rule)]
    if not profiles or (
        selectors
        and not any(s.matches(p.matchable()) for s in selectors for p in profiles)
    ):
        return {
            "message": "This weapon does not match the eligible weapons.",
            "rows": [],
        }
    rows = []
    for option in improvements(rule):
        reason, _, groups = evaluate(profiles, option, rule.name, None, host, index)
        rows.append(
            {"name": option.name, "reason": reason, "lines": receipt_lines(groups)}
        )
    return {"message": "", "rows": rows}


def roster(record, rule, *, counter_balances=None):
    options = list(improvements(rule))
    acquired = timezone.now()
    for node, name, profiles, location, host_id, host, index in owned_weapons(
        record, rule, counter_balances=counter_balances
    ):
        for option in options:
            reason, writes, groups = evaluate(
                profiles, option, record.action.name, acquired, host, index
            )
            key = str(node.key)
            row = {
                "value": key + ":" + str(option.pk),
                "fighter": location,
                "fighterKey": host_id,
                "weaponKey": key,
                "weapon": name,
                "profile": option.name,
                "wholeWeapon": True,
                "weaponRating": node.rating_with_extras,
                "profileDetails": groups,
                "stat_changes": receipt_lines(groups),
                "trait_changes": [],
                "reason": reason,
            }
            yield (
                row,
                {
                    "profiles": writes,
                    "rating": node.rating_with_extras,
                    "base_rating": node.rating,
                },
            )


def preview(record, rule, terms, *, counter_balances=None):
    for row, data in roster(record, rule, counter_balances=counter_balances):
        if row["value"] == terms.get("profile") and not row["reason"]:
            row.pop("profileDetails")
            return {
                **row,
                **data,
                "rating_gain": rule.rating_gain,
                "duration": "Permanent",
                "expires_with": None,
                "expired": False,
            }
    raise Refusal("Choose an available improvement for this weapon.")


def adjust_rating(op, record, key, delta):
    if not delta:
        return
    weapon = Assignment.objects.select_related("ledger_entry", "miniature_root").get(
        pk=key, gang_root=op.gang, archived=False
    )
    entry = weapon.ledger_entry
    rating = entry.rating_contribution + delta
    if not -(2**31) < rating < 2**31:
        raise Refusal("The resulting weapon value is outside the allowed range.")
    from n26.core.reconcile import sum_rating

    model = weapon.miniature_root
    total = op.gang.recompute_rating() + delta
    if model:
        held = sum_rating(miniature_root=model, include_dead=True)
        total += held - sum_rating(miniature_root=model)
        if not -(2**31) <= held + delta < 2**31:
            raise Refusal("The resulting model rating is outside the allowed range.")
    if not -(2**31) <= total < 2**31:
        raise Refusal("The resulting gang rating is outside the allowed range.")
    entry.rating_contribution = rating
    entry.save(update_fields=["rating_contribution", "modified"])
    op.event(
        weapon,
        LedgerEvent.Kind.AMENDED,
        action_record=record,
        rating_delta=delta,
        note=str(record.action),
    )
    op.touched(weapon.miniature_root)


def apply(op, record, target):
    adjust_rating(op, record, target["weaponKey"], target["rating_gain"])
    WeaponProfileChange.objects.bulk_create(
        [
            WeaponProfileChange(
                record=record,
                assignment_id=profile["assignment"],
                source=record.action.name,
                stat_id=line.get("stat"),
                mode=line.get("mode", ""),
                amount=line.get("amount", 0),
                trait_id=line.get("trait"),
            )
            for profile in target["profiles"]
            for line in profile["changes"]
        ]
    )

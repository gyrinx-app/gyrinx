from n26.core.render import group_campaign_assets, render_gang


def _each(lines):
    for line in lines:
        for _ in range(line.count):
            yield line


def _line_label(line):
    return str(line.name) + line.brought_mark


def _names(lines):
    return sorted(_line_label(line) for line in _each(lines))


def _assets(lines):
    return sorted(
        (str(line.type_label), str(line.name), str(line.income)) for line in lines
    )


def _asset_groups(block):
    lines = [*block.lines, *block.holdings]
    names = {}
    for line in lines:
        names.setdefault(line.asset_type_id, []).append(str(line.name))
    type_names = {key: tuple(sorted(values)) for key, values in names.items()}
    ordered = sorted(
        lines,
        key=lambda line: (
            str(line.type_plural),
            type_names[line.asset_type_id],
            str(line.name),
        ),
    )
    return sorted(
        (group.label, tuple((str(item.name), item.count) for item in group.names))
        for group in group_campaign_assets(ordered, types=block.asset_types)
    )


def _rated(lines):
    return sorted((_line_label(line), line.rating) for line in _each(lines))


def _item_choices(lines):
    return sorted(
        (_line_label(line), tuple(_choices(line.choices)))
        for line in _each(lines)
        if line.choices
    )


def _choices(lines):
    return sorted((line.kind_label, line.chosen or "") for line in lines)


def _statline(statline):
    return [(cell.short_name, str(cell.value)) for cell in statline.cells]


def _weapons(lines):
    return sorted(
        (
            _line_label(weapon),
            weapon.base_rating,
            tuple(
                (
                    _line_label(profile),
                    profile.rating,
                    _statline(profile.statline),
                    tuple(sorted(t.name for t in profile.traits)),
                )
                for profile in weapon.profiles
            ),
            tuple(sorted(_line_label(a) for a in weapon.accessories)),
            tuple(_choices(weapon.choices)),
        )
        for weapon in lines
    )


def _remarks(notes):
    return sorted(str(note.text) for note in notes)


def _model_state(card):
    return {
        "name": card.name,
        "rating": card.rating,
        "profile": card.profile_name,
        "type_line": card.type_line,
        "owner": card.owner_line,
        "statline": _statline(card.statline),
        "subtypes": _names(card.subtypes),
        "weapons": _weapons(card.weapons),
        "skills": _names(card.skills),
        "powers": _names(card.powers),
        "rules": _names(card.rules),
        "equipment": _rated(card.equipment),
        "equipment_choices": _item_choices(card.equipment),
        "gear_groups": [
            (group.name, _rated(group.lines)) for group in card.gear_groups
        ],
        "gear_group_choices": [
            (group.name, _item_choices(group.lines))
            for group in card.gear_groups
            if _item_choices(group.lines)
        ],
        "collections": _names(card.collections),
        "choices": _choices(card.row_questions),
        "remarks": _remarks(card.remarks),
        "xp": card.xp,
        "xp_target": card.xp_target,
    }


def gang_state(gang):
    sheet = render_gang(gang)
    return {
        "name": sheet.name,
        "gang_type": sheet.gang_type,
        "rating": sheet.rating,
        "credits": sheet.credits,
        "wealth": sheet.wealth,
        "rows": _names(sheet.rows),
        "rules": _names(sheet.rules),
        "choices": _choices(sheet.choices),
        "counters": sorted(
            (str(counter.name), str(counter.value)) for counter in sheet.counters
        ),
        "campaign": (
            {
                "name": sheet.campaign.name,
                "choices": _choices(sheet.campaign.choices),
                "lines": _assets(sheet.campaign.lines),
                "assets": _asset_groups(sheet.campaign),
                "counters": sorted(
                    (str(counter.name), str(counter.value))
                    for counter in sheet.campaign.counters
                ),
                "holdings": _assets(sheet.campaign.holdings),
            }
            if sheet.campaign
            else None
        ),
        "stash": _rated(sheet.stash),
        "stash_rating": sheet.stash_rating,
        "notes": _remarks(sheet.remarks),
        "models": {card.id: _model_state(card) for card in sheet.models},
    }


def differences(before, after, at=""):
    if isinstance(before, dict) and isinstance(after, dict):
        found = []
        for key in sorted(set(before) | set(after)):
            here = f"{at}.{key}" if at else str(key)
            if key not in before:
                found.append(f"{here}: appears ({after[key]!r})")
            elif key not in after:
                found.append(f"{here}: vanishes ({before[key]!r})")
            else:
                found.extend(differences(before[key], after[key], here))
        return found
    if before != after:
        return [f"{at}: {before!r} -> {after!r}"]
    return []

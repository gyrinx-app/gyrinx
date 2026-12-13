"""JSON documents for the printable gang and scenario sheets.

The islands paint the same print classes the paper stylesheet already
targets. Values here are display text: marks, separators and sanitised
notes are resolved before they leave the server.
"""

from django.template.defaultfilters import capfirst, date

from n26.core.printing import detail_columns
from n26.core.rows import PartKind, part_text, row_text
from n26.core.templatetags.richtext import rich_text_nodes

PAGE = "a4"
MARGIN = "6mm"
ABSENT = "This model is no longer on the roster."
MISSING = (
    "Some saved equipment is no longer on this model. It is not shown on the card."
)
OVERRIDE = "Selected with an availability override."


def gang_print_document(
    *,
    gang,
    rows,
    orientation,
    grid_columns,
    include_header,
    include_notes,
    include_stash,
    campaign=None,
    stash=(),
    stash_rating=0,
    header=None,
    toolbar=None,
    include_gang_notes=True,
    crew=False,
):
    """The gang or crew sheet. A supplied header replaces the gang masthead."""
    notes = None
    if include_gang_notes and include_notes and gang.notes:
        rendered = rich_text_nodes(gang.notes)
        notes = rendered or None
    return {
        "page": PAGE,
        "orientation": orientation,
        "margin": MARGIN,
        "gridColumns": grid_columns,
        "title": f"Print — {gang.name}" + (" crew" if crew else ""),
        "description": (
            "A printable crew sheet." if crew else "A printable gang sheet."
        ),
        "toolbar": toolbar,
        "header": header
        if header is not None
        else (_gang_header(gang, stash_rating) if include_header else None),
        "campaign": _campaign(campaign),
        "notes": notes,
        "stash": _stash(stash, stash_rating) if include_stash and stash else None,
        "models": [_model(row, include_notes=include_notes) for row in rows],
    }


def crew_print_document(*, gang, battle, sheet, rows, back_url):
    """The crew paper: a masthead, then the saved cards, with no gang stash."""
    reserves = sheet.reserves
    reserve = str(len(reserves))
    if reserves:
        reserve = f"{reserve} · {sheet.reserve_rating}¢"
    second = [{"label": "Reinforcements", "value": reserve}]
    if not sheet.crew.confirmed:
        second.append({"label": "Crew", "value": "Draft"})
    return gang_print_document(
        gang=gang,
        rows=rows,
        orientation="portrait",
        grid_columns=2,
        include_header=False,
        include_notes=True,
        include_stash=False,
        header={
            "title": f"{gang.name} crew",
            "subtitle": f"{battle.title} · {date(battle.date, 'j F Y')}",
            "badge": "",
            "columns": [
                [
                    {
                        "label": "Starting crew",
                        "value": f"{len(sheet.starting)} · {sheet.starting_rating}¢",
                    }
                ],
                second,
            ],
        },
        toolbar={
            "label": "Crew print controls",
            "backHref": back_url,
            "backLabel": "Back to crew",
        },
        include_gang_notes=False,
        crew=True,
    )


def scenario_print_document(scenario, back_url):
    """One card per scenario result, in the order the generator resolved them."""
    return {
        "page": PAGE,
        "orientation": "portrait",
        "margin": MARGIN,
        "title": "Your scenario",
        "backHref": back_url,
        "backLabel": "Back to scenario",
        "results": [
            {
                "heading": result.heading,
                "label": result.entry.label,
                "face": result.face,
                "parts": [
                    {"text": words, "bold": bold}
                    for words, bold in result.entry.parts()
                ],
                "imageUrl": result.entry.image_url,
                "imageAlt": result.entry.diagram_alt,
            }
            for result in scenario
        ],
    }


def grouped_columns(card):
    """Print columns for a card or campaign block, with display parts attached."""
    return [[_group(group) for group in column] for column in detail_columns(card)]


def _gang_header(gang, stash_rating):
    return {
        "title": gang.name,
        "subtitle": gang.gang_type.name,
        "badge": f"{gang.wealth}¢",
        "columns": [
            [
                {"label": "Rating", "value": f"{gang.rating}¢"},
                {"label": "Credits", "value": f"{gang.credits}¢"},
            ],
            [
                {"label": "Stash", "value": f"{stash_rating}¢"},
                {"label": "Wealth", "value": f"{gang.wealth}¢"},
            ],
        ],
    }


def _campaign(campaign):
    if campaign is None:
        return None
    return {"title": campaign.name, "columns": grouped_columns(campaign)}


def _stash(lines, stash_rating):
    return {
        "badge": f"{stash_rating}¢",
        "rows": [
            {
                "name": f"{line.name}{line.slot_mark}{line.brought_mark}{line.count_mark}",
                "kind": capfirst(line.kind),
                "rating": f"{line.rating}¢",
            }
            for line in lines
        ],
    }


def _model(row, *, include_notes):
    card = row.get("card")
    if card is None:
        return {
            "title": row["member"].miniature_name,
            "subtitle": row.get("subtitle", ""),
            "badge": "",
            "absent": ABSENT,
            "statline": None,
            "typeLine": "",
            "xp": "",
            "weapons": None,
            "columns": [],
            "missing": "",
            "override": "",
            "foot": None,
        }
    member = row.get("member")
    return {
        "title": card.name,
        "subtitle": row.get("subtitle", ""),
        "badge": f"{card.rating}¢",
        "absent": "",
        "statline": _statline(card.statline),
        "typeLine": card.type_line,
        "xp": card.xp_display,
        "weapons": _weapons(card) if card.weapons else None,
        "columns": grouped_columns(card) if "columns" not in row else _given(row),
        "missing": MISSING if row.get("missing_equipment") else "",
        "override": OVERRIDE
        if member is not None and member.eligibility_override
        else "",
        "foot": _foot(card) if include_notes else None,
    }


def _given(row):
    """Use columns the caller already balanced, such as a saved crew card."""
    return [[_group(group) for group in column] for column in row["columns"]]


def _foot(card):
    return {
        "notes": rich_text_nodes(card.notes) if card.notes else [],
        "writeInLabel": "" if card.notes else "Notes",
        "imageUrl": card.image_url or "",
        "imageAlt": f"A picture of {card.name}" if card.image_url else "",
    }


def _statline(statline):
    return [
        [
            {
                "shortName": cell.short_name,
                "value": cell.value,
                "highlighted": cell.highlighted,
                "modified": cell.modified,
            }
            for cell in group
        ]
        for group in statline.groups()
    ]


def _weapons(card):
    return {
        "columns": [
            {
                "shortName": cell.short_name,
                "fullName": cell.full_name,
                "firstOfGroup": cell.first_of_group,
            }
            for cell in card.weapon_columns
        ],
        "rows": [_weapon(weapon) for weapon in card.weapons],
    }


def _weapon(weapon):
    own = weapon.own_line
    stats = weapon.own_stats
    return {
        "name": f"{weapon.name}{weapon.slot_mark}{weapon.tier_mark}{weapon.brought_mark}",
        "subname": _subname(weapon),
        "stats": _cells(stats) if stats else None,
        "traits": [trait.name for trait in own.traits] if own is not None else [],
        "profiles": [
            {
                "name": f"{profile.name}{profile.brought_mark}",
                "stats": _cells(profile.statline.cells),
                "traits": [trait.name for trait in profile.traits],
            }
            for profile in weapon.named_profiles
        ],
    }


def _cells(cells):
    return [
        {"value": cell.value or "-", "firstOfGroup": cell.first_of_group}
        for cell in cells
    ]


def _subname(weapon):
    """Keep the print table's separators: a semicolon between fittings, not after the last choice."""
    accessories = list(weapon.accessories)
    rows = list(weapon.other_choice_rows)
    if not accessories and not weapon.other_choices:
        return ""
    parts = []
    for index, accessory in enumerate(accessories):
        parts.append(f"+ {accessory.name}{accessory.brought_mark}")
        if index < len(accessories) - 1 or weapon.other_choices:
            parts.append("; ")
    for index, choice in enumerate(rows):
        parts.append(f"{choice.label}: {row_text(choice)}")
        if index < len(rows) - 1:
            parts.append("; ")
    return "".join(parts)


def _group(group):
    return {
        "label": group.label,
        "text": group.text,
        "parts": [_part(part) for part in group.parts],
    }


def _part(part):
    if part.kind == PartKind.ASSET_GROUP and part.value.names:
        return {
            "kind": "names",
            "label": part.value.label,
            "names": [name.text for name in part.value.names],
        }
    return {"kind": "text", "text": part_text(part)}

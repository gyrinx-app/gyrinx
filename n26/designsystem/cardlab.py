"""The Night Shift sandbox roster, expressed as display fixtures.

Keep one ModelCard per equipment selection. Render the owner, visitor, editor
and paper views from that card without looking up or modifying any player data.
"""

from dataclasses import replace

from django.templatetags.static import static

from n26.core.colours import GANG_COLOURS
from n26.core.gang_sheet_display import member_props
from n26.core.model_card_display import model_card_props, model_management_links
from n26.core.printing import detail_columns
from n26.core.render import (
    AssignableLine,
    ChoiceLine,
    CounterLine,
    ModelCard,
    StatCell,
    Statline,
    WeaponLine,
    WeaponProfileLine,
)
from n26.core.status import Status, label_for, status_colour

from .sampledata import _fighter_statline


def _weapon(name, rating, profiles):
    columns = ("SR", "LR", "Str", "AP", "L")
    return WeaponLine(
        name,
        rating,
        profiles=[
            WeaponProfileLine(
                label,
                0,
                Statline(
                    [
                        StatCell(key, key, value)
                        for key, value in zip(columns, values.split(), strict=True)
                    ]
                ),
            )
            for label, values in profiles
        ],
    )


def _roster():
    boltgun = _weapon("Boltgun", 55, [("Bolt", '12" 24" 4 -1 2')])
    shotgun = _weapon(
        "Combat shotgun",
        35,
        [
            ("Salvo ammo", '4" 12" 4 - 1'),
            ("Shredder ammo", "T - 3 - 1"),
            ("Firestorm", '4" 8" 5 -1 1'),
        ],
    )
    shotgun.accessories = [AssignableLine("Telescopic sight")]
    shotgun.profiles[-1].traits = [AssignableLine("Blaze")]
    skill = ChoiceLine(
        "Primary skill", None, key="primary", href="#choose", dismiss_href="#dismiss"
    )
    runner = ModelCard(
        "Pip",
        45,
        _fighter_statline(),
        profile_type="Fighter",
        profile_name="Escher Wyld Runner",
        subtypes=[AssignableLine("Ganger")],
        rules=[AssignableLine("Nimble")],
    )

    def stats(values):
        return Statline(
            [
                StatCell(
                    c.short_name,
                    c.full_name,
                    v,
                    first_of_group=c.first_of_group,
                    highlighted=c.highlighted,
                )
                for c, v in zip(runner.statline.cells, values.split(), strict=True)
            ]
        )

    runner = replace(runner, statline=stats('5" 4+ 4+ 3 3 1 4 1 6+ 6 6 7 7'))
    leader = replace(
        runner,
        name="Wren, Last Daughter of the Thirteen Ashen Spires",
        rating=190,
        profile_name="Escher Gang Queen",
        subtypes=[AssignableLine("Leader")],
        statline=stats('5" 3+ 3+ 3 3 3 5 3 5+ 8 8 7 7'),
        weapons=[boltgun],
        skill_choices=[skill],
        xp=12,
        xp_target=19,
        action_names=("Advancement", "Training"),
        notes="<p>Keep the crew together.</p>",
        lore="<p>Last seen at the gates of <strong>Ashen Spire</strong>.</p>",
    )
    champion = replace(
        runner,
        name="Nyx",
        rating=260,
        profile_name="Escher Gang Matriarch",
        subtypes=[AssignableLine("Champion")],
        statline=stats('5" 3+ 3+ 3 3 2 5 2 5+ 7 7 6 7'),
        weapons=[boltgun, shotgun],
        equipment=[AssignableLine("Armoured undersuit")],
        skill_choices=[skill],
    )
    veteran = replace(
        champion,
        name="Rook",
        rating=165,
        status=Status.RECOVERY,
        statline=stats('5" 3+ 5+ 4 3 2 5 2 5+ 7 7 6 7'),
        weapons=[boltgun],
        skills=[AssignableLine("True Grit")],
        equipment=[AssignableLine("Strength advancement")],
        counters=[CounterLine("Kills", 3)],
        choices=[
            ChoiceLine(
                "Lasting Injuries",
                "Eye Injury (x2)",
                takes_several=True,
                is_full=False,
                href="#injury",
            )
        ],
    )
    crew = ModelCard(
        "Axle",
        110,
        stats('6" 4+ 4+ 4 4 2 4 2 5+ 6 6 7 7'),
        profile_name="Escher Road Crew",
        profile_type="Fighter",
        weapons=[boltgun],
    )
    vehicle = replace(
        crew,
        name="The Iron Orchid",
        rating=175,
        profile_name="Cargo-8 Ridgehauler",
        profile_type="Vehicle",
        status=Status.CRITICAL,
    )
    return [
        ("Leader", [leader]),
        ("New hire", [runner]),
        ("Veteran", [veteran]),
        ("Critical injury", [replace(runner, name="Ash", status=Status.CRITICAL)]),
        (
            "Captured",
            [
                replace(
                    runner,
                    name="Sera Vex",
                    status=Status.CAPTURED,
                    choices=[ChoiceLine("Escape", None, href="#escape")],
                )
            ],
        ),
        ("Ransomed", [replace(runner, name="Jade", status=Status.RANSOMED)]),
        ("Dead", [replace(runner, name="Violet", rating=0, status=Status.DEAD)]),
        (
            "Champion",
            [
                champion,
                replace(champion, rating=205, weapons=[shotgun]),
                replace(champion, rating=190, weapons=[shotgun], equipment=[]),
            ],
        ),
        (
            "Pet owner",
            [
                replace(
                    runner,
                    name="Echo",
                    rating=100,
                    equipment=[AssignableLine("Phyrr cat")],
                )
            ],
        ),
        (
            "Pet",
            [
                replace(
                    crew,
                    name="Phyrr cat",
                    rating=0,
                    profile_name="Phyrr cat",
                    weapons=[],
                    owned_by="Echo",
                    owner_href="#echo",
                    generated_member=True,
                )
            ],
        ),
        ("Vehicle", [vehicle]),
        (
            "Destroyed",
            [
                replace(
                    vehicle,
                    name="Ash crawler",
                    rating=0,
                    status=Status.DEAD,
                    weapons=[],
                )
            ],
        ),
        ("Crew", [crew]),
    ]


def examples():
    portrait = static("designsystem/card-lab/portrait.jpg")
    cases = []
    paper = []
    for label, cards in _roster():
        selections = []
        vehicle = cards[0].profile_type == "Vehicle"
        for kit, card in zip(
            ("All equipment", "Breach", "Light kit"), cards, strict=False
        ):
            key = f"sample-{len(paper)}"
            card.id = key
            card.status = card.status or Status.ACTIVE
            card.status_label = (
                "" if card.status == Status.ACTIVE else label_for(card.status, vehicle)
            )
            card.image_url = portrait
            paper.append(
                {
                    "key": key,
                    "card": card,
                    "columns": detail_columns(card),
                    "subtitle": " · ".join(
                        filter(None, [card.profile_name, card.owner_line])
                    ),
                }
            )
            visitor = member_props(
                card, yours=False, may_mark=False, sheet_url="#sheet"
            )
            card.skills_href = "#skills"
            card.model_cards_href = "#cards" if card.status != Status.DEAD else ""
            card.sheet_actions = model_management_links(
                key,
                "#sheet",
                mark_href="#status",
                ransom_href="#ransom" if card.status == Status.RANSOMED else "",
                may_clone=not card.generated_member,
                may_refund=True,
            )
            owner = member_props(card, yours=True, may_mark=True, sheet_url="#sheet")
            editor = replace(
                card,
                base_rating_href="#rating",
            )
            if card.xp:
                editor.counters = [
                    CounterLine("XP", card.xp, is_xp=True, adjust_href="#xp")
                ]
            selections.append(
                {
                    "key": key,
                    "kit": kit,
                    "owner": owner,
                    "visitor": visitor,
                    "edit": model_card_props(
                        editor, rename_href="#rename", status_href="#status"
                    ),
                }
            )
        cases.append(
            {
                "label": label,
                "selections": selections,
                "statuses": [
                    {
                        "value": s.value,
                        "label": label_for(s, vehicle),
                        "colour": status_colour(s),
                    }
                    for s in Status
                ],
            }
        )
    return {"paper": paper, "lab": {"cases": cases, "colours": GANG_COLOURS}}

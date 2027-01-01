"""Build React's presentation recipes from the Cotton templates Django uses.

Only static primitives cross this boundary. Behaviour belongs to React; Alpine
directives and user content are never compiled into the generated module.
"""

import json
import os
import re
from html.parser import HTMLParser
from itertools import batched
from pathlib import Path

import django
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler


class Elements(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.elements = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


def attributes(source, *tags):
    """Fail the build if a primitive's extracted tag sequence changes."""
    rendered = Template(CottonCompiler().process(source)).render(Context())
    elements = Elements(rendered).elements
    found = [(tag, attrs) for tag, attrs in elements if tag in tags]
    if tuple(tag for tag, _ in found) != tags:
        raise ValueError(f"Cotton structure changed: {source}: {found}")
    return [attrs for _, attrs in found]


def class_name(attrs):
    return " ".join(attrs.get("class", "").split())


def alert_recipe():
    variants = {}
    for tone in ("info", "success", "warning", "error"):
        source = (
            f'<c-ui.alert variant="{tone}" :dismissible="True">Message</c-ui.alert>'
        )
        rendered = Template(CottonCompiler().process(source)).render(Context())
        elements = Elements(rendered).elements
        divs = [attrs for tag, attrs in elements if tag == "div"]
        svgs = [attrs for tag, attrs in elements if tag == "svg"]
        paths = [attrs for tag, attrs in elements if tag == "path"]
        buttons = [attrs for tag, attrs in elements if tag == "button"]
        if (
            len(divs) != 3
            or len(svgs) != 2
            or len(paths) != 2
            or len(buttons) != 1
            or divs[0].get("role") != "alert"
        ):
            raise ValueError("Cotton alert structure changed")
        titled = Template(
            CottonCompiler().process(
                f'<c-ui.alert variant="{tone}" title="Title" :dismissible="False">Message</c-ui.alert>'
            )
        ).render(Context())
        titled_divs = [
            attrs for tag, attrs in Elements(titled).elements if tag == "div"
        ]
        if len(titled_divs) != 4:
            raise ValueError("Cotton alert title structure changed")
        variants[tone] = {
            "root": class_name(divs[0]),
            "content": class_name(divs[1]),
            "body": class_name(divs[2]),
            "title": class_name(titled_divs[2]),
            "titledBody": class_name(titled_divs[3]),
            "icon": class_name(svgs[0]),
            "path": paths[0]["d"],
            "dismiss": class_name(buttons[0]),
            "close": class_name(svgs[1]),
            "closePath": paths[1]["d"],
        }
    return variants


def tooltip_recipe():
    source = (
        '<c-ui.tooltip><button type="button">Info</button>'
        '<c-slot name="content">Help</c-slot></c-ui.tooltip>'
    )
    rendered = Template(CottonCompiler().process(source)).render(Context())
    panels = [
        attrs
        for tag, attrs in Elements(rendered).elements
        if tag == "div" and attrs.get("role") == "tooltip"
    ]
    if len(panels) != 1:
        raise ValueError("Cotton tooltip panel changed")
    small = Elements(
        Template(
            CottonCompiler().process(
                '<c-ui.tooltip size="sm">Help<c-slot name="content">Text</c-slot></c-ui.tooltip>'
            )
        ).render(Context())
    ).elements
    return {
        "panel": _without(class_name(panels[0]), "absolute", "pointer-events-none"),
        "small": _without(
            class_name(
                next(attrs for tag, attrs in small if attrs.get("role") == "tooltip")
            ),
            "absolute",
            "pointer-events-none",
        ),
        "arrow": class_name(
            next(
                attrs
                for tag, attrs in small
                if "w-2" in attrs.get("class", "").split()
                and "h-2" in attrs.get("class", "").split()
            )
        ),
    }


def gang_figures_recipe():
    from types import SimpleNamespace
    from unittest import mock

    from n26.core.render import RosterGroup, RosterLine, RosterSummary

    summary = RosterSummary(
        groups=[RosterGroup(profile="Ganger", category="Fighter", count=1)],
        models=[RosterLine(name="Vex", rating=60)],
        count=1,
        rating=60,
    )
    sheet = SimpleNamespace(
        trade_points_left=0,
        visiting_trading_post=False,
        rating=60,
        credits=40,
        stash_rating=0,
        wealth=100,
        credits_unlimited=False,
    )
    # The roster fallback supplies its classes before Vite writes the manifest.
    with mock.patch(
        "n26.core.templatetags.react._entry", return_value=("/island.js", "")
    ):
        rendered = Template(
            CottonCompiler().process(
                '<c-n26.gang-figures :gang="sheet" :summary="summary" />'
            )
        ).render(Context({"sheet": sheet, "summary": summary}))
    elements = Elements(rendered).elements

    def find(tag, *tokens, without=()):
        found = {
            class_name(attrs)
            for name, attrs in elements
            if name == tag
            and set(tokens) <= set(attrs.get("class", "").split())
            and not set(without) & set(attrs.get("class", "").split())
        }
        if len(found) != 1:
            raise ValueError(f"Gang figures recipe changed: {tag}, {tokens}: {found}")
        return found.pop()

    return {
        "root": find("div", "flex", "items-center", "max-sm:w-full"),
        "wealth": find("div", "min-w-0", "max-lg:flex-auto"),
        "scroll": find("div", "overflow-x-auto"),
        "list": find("dl"),
        "figure": find(
            "div", "flex-col", "items-center", "lg:px-2", without=("border-r",)
        ),
        "firstFigure": find("div", "flex-col", "items-center", "border-r"),
        "label": find("dt"),
        "value": find("dd", "tabular-nums"),
        "absent": find("dd", "text-muted"),
        "rosterGrid": find("span", "grid", "grid-rows-2"),
        "rosterCount": find("span", "col-span-2", "tabular-nums"),
        "rosterBody": find("div", "px-3", "py-2"),
        "table": find("table"),
        "name": find("td", "pr-3", "text-ink-900"),
        "category": find("td", "pr-3", "text-muted"),
        "number": find("td", "py-0.5", "text-right"),
        "totalRow": find("tr", "border-t", "font-semibold"),
        "totalLabel": find("td", "pt-1", without=("text-right",)),
        "totalNumber": find("td", "pt-1", "text-right"),
    }


def panel_tabs_recipe():
    variants = {}
    compact_buttons = {}
    for variant in ("default", "segmented"):
        buttons = {}
        for size in ("sm", "md", "lg"):
            elements = Elements(
                Template(
                    CottonCompiler().process(
                        f'<c-ui.tabs variant="{variant}" size="{size}" :narrow_tabs="3">'
                        '<c-ui.tabs.tab name="Panel">Content</c-ui.tabs.tab>'
                        "</c-ui.tabs>"
                    )
                ).render(Context())
            ).elements
            tab = next(
                attrs
                for tag, attrs in elements
                if tag == "button" and "isActive(tab.name)" in attrs.get(":class", "")
            )
            buttons[size] = class_name(tab)
            if variant == "default":
                narrow = next(
                    attrs
                    for tag, attrs in elements
                    if tag == "button"
                    and attrs.get("x-show", "").startswith("tabs.length <=")
                )
                compact_buttons[size] = class_name(narrow)

        active = re.search(r"'([^']+)'\s*:\s*isActive", tab[":class"])
        inactive = re.search(r"'([^']+)'\s*:\s*!isActive", tab[":class"])
        if active is None or inactive is None:
            raise ValueError(f"{variant} panel tab states changed")
        strip_token = "no-scrollbar" if variant == "segmented" else "sm:flex"
        strip = next(
            class_name(attrs)
            for tag, attrs in elements
            if tag == "div" and strip_token in attrs.get("class", "").split()
        )
        variants[variant] = {
            "list": strip
            if variant == "segmented"
            else f"{_without(strip, 'hidden', 'sm:flex')} flex",
            "button": buttons,
            "active": active[1],
            "inactive": inactive[1],
            "icon": next(
                class_name(attrs)
                for tag, attrs in elements
                if tag == "span" and attrs.get("x-html") == "tab.icon"
            ),
        }
        if variant == "default":
            end = next(
                class_name(attrs)
                for tag, attrs in elements
                if tag == "span"
                and "min-w-0 flex-1 border-b-2" in attrs.get("class", "")
            )
    panel = next(
        class_name(attrs)
        for tag, attrs in elements
        if tag == "div" and attrs.get("role") == "tabpanel"
    )
    return {
        "variants": variants,
        "end": end,
        "panel": panel,
        "compactButton": compact_buttons,
    }


def hire_catalogue_recipe():
    from types import SimpleNamespace

    from n26.core.hire import HireEntry, HireGroup, HireOption

    profile = SimpleNamespace(
        pk="profile", name="Ganger", profile_type=SimpleNamespace(name="Fighter")
    )
    entry = HireEntry(
        profile=profile,
        card_url="/preview/",
        groups=[
            HireGroup(
                "one",
                [
                    HireOption(
                        "Plain",
                        0,
                        60,
                        True,
                        None,
                        default_set=SimpleNamespace(pk="plain"),
                        card_url="/preview/",
                    ),
                    HireOption(
                        "Equipped",
                        25,
                        85,
                        False,
                        None,
                        default_set=SimpleNamespace(pk="equipped"),
                        card_url="/preview/",
                    ),
                ],
            ),
            HireGroup(
                "any",
                [
                    HireOption(
                        "Extra",
                        10,
                        70,
                        False,
                        None,
                        default_set=SimpleNamespace(pk="extra"),
                    )
                ],
            ),
        ],
    )
    source = (
        '<c-n26.profile-picker :categories="categories" :sections="sections">'
        '<c-n26.collection-picker.section name="Fighters">'
        '<c-n26.collection-picker.category name="Gangers">'
        '<c-n26.profile-picker.row :entry="entry" value="profile" />'
        "</c-n26.collection-picker.category></c-n26.collection-picker.section>"
        "</c-n26.profile-picker>"
    )
    rendered = Template(CottonCompiler().process(source)).render(
        Context(
            {
                "entry": entry,
                "categories": ["Gangers"],
                "sections": ["Fighters"],
            }
        )
    )
    elements = Elements(rendered).elements

    def find(tag, *tokens, role=None, without=()):
        found = {
            class_name(attrs)
            for name, attrs in elements
            if name == tag
            and set(tokens) <= set(attrs.get("class", "").split())
            and not set(without) & set(attrs.get("class", "").split())
            and (role is None or attrs.get("role") == role)
        }
        if len(found) != 1:
            raise ValueError(f"Hire catalogue recipe changed: {tag}, {tokens}: {found}")
        return found.pop()

    tab = next(
        attrs
        for tag, attrs in elements
        if tag == "button" and attrs.get("role") == "tab"
    )
    states = re.search(r"\?\s*'([^']+)'\s*:\s*'([^']+)'", tab.get(":class", ""))
    if states is None:
        raise ValueError("Collection picker tab states changed")
    scope_source = (
        '<c-n26.tab-links :tabs="tabs" label="Who can be hired" :narrow_tabs="3" />'
    )
    scope_elements = Elements(
        Template(CottonCompiler().process(scope_source)).render(
            Context(
                {
                    "tabs": [
                        {"label": "Gang list", "href": "/", "current": True},
                        {"label": "All profiles", "href": "/all/", "current": False},
                    ],
                }
            )
        )
    ).elements

    def scope_link(current):
        found = {
            class_name(attrs)
            for tag, attrs in scope_elements
            if tag == "a"
            and (attrs.get("aria-current") == "page") == current
            and "px-3" in attrs.get("class", "").split()
        }
        if len(found) != 1:
            raise ValueError("Scope link classes changed")
        return found.pop()

    return {
        "sticky": find("div", "sticky", "z-20"),
        "summary": find("div", "min-h-6", "gap-x-3"),
        "summaryCount": find("span", "font-semibold", "tabular-nums"),
        "summaryActions": find("span", "ml-auto", "gap-3"),
        "filterButton": find(
            "button", "rounded", "text-accent-text", "hover:underline"
        ),
        "tab": class_name(tab),
        "tabActive": states[1],
        "tabInactive": states[2],
        "tabCount": find("span", "rounded-full", "px-1.5", "tabular-nums"),
        "tabEnd": find("span", "order-last", "flex-1", "border-b-2"),
        "empty": find("div", "py-10", "text-center"),
        "category": find("button", "min-h-9", "w-full", "py-1"),
        "categoryName": find("span", "flex-1", "uppercase"),
        "categoryCount": find("span", "shrink-0", "tabular-nums", "text-muted"),
        "gutter": find("span", "n26-cp-gutter"),
        "row": find("div", "min-h-11", "px-1", "py-1"),
        "rowHeader": find("div", "min-h-9", "flex", "gap-2"),
        "nameBlock": find("span", "flex", "min-w-0", "flex-1"),
        "rail": find("span", "n26-cp-rail"),
        "name": find("span", "min-w-0", "font-semibold", "sm:truncate"),
        "disclosure": find("button", "shrink-0", "rounded-control", "text-xs"),
        "price": find("div", "n26-cp-price"),
        "inset": find("div", "n26-cp-inset"),
        "optionLabel": find("label", "min-h-9", "rounded-control"),
        "optionInput": find("input", "size-4", "focus-ring"),
        "optionName": find("span", "min-w-0", "text-sm", "sm:truncate"),
        "optionPrice": find(
            "span", "shrink-0", "text-xs", "text-muted", without=("tabular-nums",)
        ),
        "groupHeader": find("div", "min-h-8", "border-t"),
        "groupName": find(
            "span", "text-xs", "font-semibold", "uppercase", without=("flex-1",)
        ),
        "details": find("div", "pb-2", "pt-1"),
        "scopeActive": f"{_without(scope_link(True), 'px-3')} px-2 sm:px-3",
        "scopeInactive": f"{_without(scope_link(False), 'px-3')} px-2 sm:px-3",
    }


def tally_recipe():
    from n26.core.confirm import Fact

    result = {}
    for ruled in (False, True):
        for strong in (False, True):
            source = '<c-n26.tally :facts="facts" />'
            rendered = Template(CottonCompiler().process(source)).render(
                Context(
                    {
                        "facts": [
                            Fact(
                                "Remaining",
                                "3",
                                sub="Open action",
                                ruled=ruled,
                                strong=strong,
                            )
                        ]
                    }
                )
            )
            elements = Elements(rendered).elements
            if tuple(tag for tag, _ in elements) != ("dl", "div", "dt", "span", "dd"):
                raise ValueError("Cotton tally structure changed")
            result[f"{int(ruled)}{int(strong)}"] = dict(
                zip(
                    ("root", "row", "label", "sub", "value"),
                    (class_name(attrs) for _, attrs in elements),
                    strict=True,
                )
            )
    return result


def equipment_rail_recipe():
    rendered = Template('{% include "n26/includes/equip_rail.html" %}').render(
        Context(
            {
                "collection_tabs": [
                    {
                        "label": "In stash",
                        "href": "?list=stash",
                        "title": "",
                        "current": True,
                    },
                    {
                        "label": "Trading Post",
                        "href": "?list=post",
                        "title": "",
                        "current": False,
                    },
                ]
            }
        )
    )
    elements = Elements(rendered).elements
    nav = [attrs for tag, attrs in elements if tag == "nav"]
    links = [attrs for tag, attrs in elements if tag == "a"]
    if len(nav) != 1 or len(links) != 2:
        raise ValueError("Equipment list navigation changed")
    return {
        "root": class_name(nav[0]),
        "active": class_name(links[0]),
        "inactive": class_name(links[1]),
    }


def equipment_recipe():
    from types import SimpleNamespace
    from unittest import mock

    from n26.core.listing import Action, Listing, OwnedCopyRow, OwnedPartRow

    action = Action("Sell", "link", "/?sell=copy", "danger")
    row = Listing(
        key="gear",
        name="Sword",
        price=35,
        trade_points=2,
        is_exclusive=False,
        notes=(SimpleNamespace(text="Check the equipment list.", level="warning"),),
        price_field="gear:price",
        parts_field="gear:parts",
        options=(),
        buy=Action("Buy", "submit", "gear", "primary"),
    )
    copy = OwnedCopyRow(
        id="copy",
        key="gear",
        name="Sword",
        rating=35,
        parts=(OwnedPartRow("part", "part", "Sight", 10, action, ()),),
        sell=action,
        more=(),
        chosen=("Equipped",),
    )
    source = (
        '{% include "n26/includes/equip_line.html" %}'
        '<c-n26.owned-lines :copies="copies" />'
    )
    with mock.patch(
        "n26.core.templatetags.react._entry", return_value=("/island.js", "")
    ):
        rendered = Template(CottonCompiler().process(source)).render(
            Context({"row": row, "copies": [copy], "price_cap": 100000})
        )
    elements = Elements(rendered).elements

    def find(tag, *tokens, without=()):
        found = {
            class_name(attrs)
            for name, attrs in elements
            if name == tag
            and set(tokens) <= set(attrs.get("class", "").split())
            and not set(without) & set(attrs.get("class", "").split())
        }
        if len(found) != 1:
            raise ValueError(
                f"Equipment presentation changed: {tag}, {tokens}: {found}"
            )
        return found.pop()

    return {
        "priceInput": find("input", "w-16", "text-right"),
        "copyList": find("div", "flex-col", "gap-1"),
        "copyLine": find("div", "min-h-9", "gap-2", without=("pl-4",)),
        "partLine": find("div", "min-h-9", "pl-4"),
        "copyNameBlock": find("span", "flex-col", "justify-center"),
        "copyName": find(
            "span", "text-sm", "text-ink-900", without=("shrink-0", "flex-1")
        ),
        "partName": find("span", "min-w-0", "flex-1", without=("flex",)),
        "rating": find("span", "n26-cp-price"),
        "chosen": find("span", "text-xs", "text-muted"),
        "note": find("div", "n26-cp-inset", "pb-1"),
        "tradePoints": find("span", "shrink-0", "text-xs", "tabular-nums"),
    }


def model_preview_recipe():
    from n26.core.render import (
        AssignableLine,
        ChoiceLine,
        CounterLine,
        ModelCard,
        Provenance,
        StatCell,
        Statline,
        WeaponLine,
        WeaponProfileLine,
    )

    def render(source, **context):
        return Elements(
            Template(CottonCompiler().process(source)).render(Context(context))
        ).elements

    card = ModelCard(
        "Name",
        125,
        Statline(
            [
                StatCell("M", "Movement", "5", modified_by=[Provenance(source="Gear")]),
                StatCell("T", "Toughness", "4", first_of_group=True),
            ]
        ),
        profile_name="Profile",
        skills=[
            AssignableLine("Skill", provenance=Provenance(source="Gear", computed=True))
        ],
        skill_choices=[ChoiceLine("Skills", None)],
        counters=[CounterLine("Tally", 0)],
        equipment=[AssignableLine("Gear", choices=[ChoiceLine("Setting", "Blue")])],
        weapons=[
            WeaponLine(
                "Weapon",
                20,
                profiles=[
                    WeaponProfileLine(
                        "",
                        0,
                        Statline([StatCell("S", "Strength", "4")]),
                        traits=[AssignableLine("Trait")],
                    ),
                    WeaponProfileLine(
                        "Focused", 0, Statline([StatCell("S", "Strength", "6")])
                    ),
                ],
                accessories=[AssignableLine("Sight")],
                choices=[ChoiceLine("Channel", "Blue")],
            ),
            WeaponLine("Without stats", 0),
        ],
    )
    elements = render('<c-n26.model-card :card="card" :plain="True" />', card=card)

    def find(tag, *tokens, without=()):
        found = {
            class_name(attrs)
            for name, attrs in elements
            if name == tag
            and set(tokens) <= set(attrs.get("class", "").split())
            and not set(without) & set(attrs.get("class", "").split())
        }
        if len(found) != 1:
            raise ValueError(f"Model preview recipe changed: {tag}, {tokens}: {found}")
        return found.pop()

    stats = {}
    for group in (False, True):
        for highlighted in (False, True):
            cells = [
                StatCell("M", "Movement", "5"),
                StatCell(
                    "T", "Toughness", "4", first_of_group=group, highlighted=highlighted
                ),
            ]
            source = '<table><tr><c-n26.statline.header :cells="cells" /></tr><tr><c-n26.statline.cells :cells="cells" /></tr></table>'
            rendered = render(source, cells=cells)
            stats[f"{int(group)}{int(highlighted)}"] = {
                tag: class_name([attrs for name, attrs in rendered if name == tag][1])
                for tag in ("th", "td")
            }
    return {
        "root": find("div", "rounded-box"),
        "header": find("div", "border-b"),
        "headerGrid": find("div", "grid-cols-[minmax(0,1fr)_auto]"),
        "heading": find("div", "min-w-0", without=("col-start-1", "col-start-2")),
        "name": find("div", "font-semibold"),
        "profilePosition": find("div", "col-start-1", "row-start-2"),
        "profile": find("div", "n26-model-profile"),
        "headerActions": find("div", "col-start-2", "row-start-2"),
        "figures": find("div", "col-start-2", "tabular-nums"),
        "statRoot": find("div", "overflow-x-auto", without=("border-t",)),
        "table": find("table"),
        "statRowDivider": find("tr", "border-b"),
        "typeHeader": find("th", "border-l"),
        "typeCell": find("td", "border-l", without=("tabular-nums",)),
        "xpCell": find("td", "border-l", "tabular-nums"),
        "xpPair": find(
            "span", "inline-flex", "items-baseline", without=("max-w-full",)
        ),
        "muted": find("span", "text-muted", without=("text-xs",)),
        "changed": find("span", "text-accent-text"),
        "information": find("span", "cursor-help", "underline", "decoration-dotted"),
        "details": find("dl"),
        "detailLabel": find("dt"),
        "detailValue": find("dd"),
        "part": find("span", "max-w-full", "items-baseline"),
        "names": find("span", "min-w-0", without=("flex",)),
        "gearPart": find("div", "inline-flex", "max-w-full", "items-baseline"),
        "separator": find("span", "me-2"),
        "prompt": find("span", "text-xs", "text-muted"),
        "counter": find("span", "tabular-nums"),
        "itemChoice": find("span", "block", "pl-2"),
        "weaponRoot": find("div", "overflow-x-auto", "border-t"),
        "weaponHeaderRow": find("thead"),
        "weaponHeader": find("th", "text-left"),
        "weaponBody": find("tbody", "[&>tr:last-child>td]:pb-2"),
        "weaponDivider": find("tr", "border-t"),
        "weaponName": find("td", "px-4", "py-1.5"),
        "weaponNameGroup": find("span", "inline-flex", "flex-wrap", "gap-1"),
        "weaponNoStats": find("td", "px-4", "pt-2"),
        "weaponProfileName": find("span", "flex", "pl-2"),
        "weaponProfileText": find("span", "flex", "min-w-0", "gap-1"),
        "weaponTraits": find("td", "px-2", "text-xs"),
        "weaponExtra": find("td", "px-4", "pb-2"),
        "accessories": find("span", "pl-2", without=("flex", "block")),
        "weaponChoices": find("ul", "pl-2"),
        "stats": stats,
    }


def model_card_recipe():
    from unittest import mock

    from n26.core.listing import Action
    from n26.core.render import CounterLine

    source = (
        '<c-n26.owned-actions :sell="sell" layout="menu" label="Weapon" />'
        '<c-n26.counter-controls :counter="counter" />'
    )
    # Only the server-rendered trigger supplies the recipe. Vite has yet to
    # write the action menu's asset manifest during a clean build.
    with mock.patch(
        "n26.core.templatetags.react._entry", return_value=("/island.js", "")
    ):
        rendered = Template(CottonCompiler().process(source)).render(
            Context(
                {
                    "sell": Action("Sell", "link", "/sell/", "danger"),
                    "counter": CounterLine("XP", 1, tallied=1, href="/counter/"),
                }
            )
        )
    controls = Elements(rendered).elements

    def control(label):
        return class_name(
            next(
                attrs
                for tag, attrs in controls
                if tag in ("a", "button") and attrs.get("aria-label") == label
            )
        )

    tabs = [
        {"label": "Edit", "href": "/edit/", "current": False},
        {"label": "Equip", "href": "/equip/", "current": True},
    ]
    source = '<c-n26.tab-links :tabs="tabs" :narrow_tabs="3" label="Model screens" />'
    rendered = Template(CottonCompiler().process(source)).render(
        Context({"tabs": tabs})
    )
    elements = Elements(rendered).elements
    return {
        "menuTrigger": control("More for Weapon"),
        "counterStep": control("Add one to XP"),
        "compactLink": classes(
            '<c-ui.button href="/" size="xs" variant="ghost" :compact="True">Active</c-ui.button>',
            "a",
        )[0],
        "pictureTrigger": classes(
            '<c-ui.button size="xs" variant="ghost" :compact="True">Picture</c-ui.button>',
            "button",
        )[0],
        "status": {
            colour: classes(
                f'<c-ui.badge color="{colour}" size="sm" href="/">Status</c-ui.badge>',
                "a",
            )[0]
            for colour in ("ink", "amber", "red")
        },
        "panels": classes('<c-ui.card padding="none" />', "div")[0],
        "foundingMark": classes("<c-n26.founding-mark />", "span")[0],
        "tabStrip": _without(
            class_name(
                next(
                    attrs
                    for tag, attrs in elements
                    if tag == "div" and "sm:hidden" in attrs.get("class", "").split()
                )
            ),
            "sm:hidden",
        ),
        "tabEnd": class_name(
            next(
                attrs
                for tag, attrs in elements
                if tag == "span" and "order-last" in attrs.get("class", "").split()
            )
        ),
        "tab": {
            str(current).lower(): _without(
                class_name(
                    next(
                        attrs
                        for tag, attrs in elements
                        if tag == "a"
                        and (attrs.get("aria-current") == "page") == current
                    )
                ),
                "px-3",
            )
            + " px-2 sm:px-3"
            for current in (False, True)
        },
    }


def classes(source, *tags):
    return [class_name(attrs) for attrs in attributes(source, *tags)]


def checked_classes(attrs):
    """Extract only the fixed class alternatives of the checkbox's picked state."""
    expression = attrs.get(":class", "")
    match = re.fullmatch(r"picked\s*\?\s*'([^']*)'\s*:\s*'([^']*)'", expression)
    if not match:
        raise ValueError(f"Checkbox class expression changed: {expression}")
    return {"checked": match[1], "unchecked": match[2]}


def sortable_group_recipe():
    return {
        name: classes(
            '<c-n26.sortable-table.group label="Held" count="2 territories" '
            + attrs
            + " />",
            "tbody",
            "tr",
            "th",
            "span",
        )
        for name, attrs in (("default", ""), ("mobile", ':mobile_cards="True"'))
    }


def native_select_recipe(size="", *, multiple=False):
    size_attribute = f'size="{size}"' if size else ""
    multiple_attribute = ':multiple="True"' if multiple else ""
    (select,) = attributes(
        f'<c-ui.select.native placeholder="" {size_attribute} {multiple_attribute} />',
        "select",
    )
    style = select.get("style", "").strip()
    if multiple:
        if (
            style
            or "multiple" not in select
            or "n26-select-multiple" not in class_name(select)
        ):
            raise ValueError("Native multiple-select styles changed.")
        return {"className": class_name(select), "style": {}}
    match = re.fullmatch(
        r"background-image:\s*(url\('[^']*'\));\s*background-size:\s*([^;]+);?",
        style,
    )
    if not match:
        raise ValueError(f"Native select chevron style changed: {style}")
    return {
        "className": class_name(select),
        "style": {"backgroundImage": match[1], "backgroundSize": match[2]},
    }


def radio_option_recipe(grouped=False):
    variant = ' :grouped="True"' if grouped else ""
    root, control, content, label, description = classes(
        f'<c-n26.radio-option label="Income" description="Income contribution."{variant} />',
        "label",
        "input",
        "span",
        "span",
        "span",
    )
    return dict(
        root=root,
        control=control,
        content=content,
        label=label,
        description=description,
    )


def input_recipe(size=""):
    size_attribute = f'size="{size}"' if size else ""
    root, control = classes(
        f'<c-ui.input type="text" {size_attribute} />', "div", "input"
    )
    addon_root, addon_control, addon = classes(
        f'<c-ui.input type="number" {size_attribute}><c-slot name="right_addon">¢</c-slot></c-ui.input>',
        "div",
        "input",
        "div",
    )
    return {
        "root": root,
        "control": control,
        "addonRoot": addon_root,
        "addonControl": addon_control,
        "addon": addon,
    }


def workflow_page_recipe():
    header = classes(
        '<c-n26.page-header title="Title" lead="Lead"><c-slot name="breadcrumb">Trail</c-slot>'
        '<c-slot name="actions">Action</c-slot></c-n26.page-header>',
        "div",
        "div",
        "div",
        "div",
        "div",
        "h1",
        "p",
        "div",
    )
    section = classes(
        '<c-n26.form-section title="Section" description="Help">Fields</c-n26.form-section>',
        "section",
        "div",
        "h2",
        "p",
        "div",
    )
    trail = attributes(
        '<c-ui.breadcrumbs><c-ui.breadcrumbs.item href="/">Gang</c-ui.breadcrumbs.item>'
        '<c-ui.breadcrumbs.item :current="True">Current</c-ui.breadcrumbs.item></c-ui.breadcrumbs>',
        "ol",
        "li",
        "a",
        "li",
        "span",
    )
    form = attributes(
        '<c-n26.form-page title="Title" submit_label="Save" />',
        "form",
        "div",
        "div",
        "div",
        "div",
        "div",
    )
    flow_root, flow_columns, flow_body = classes(
        "<c-n26.flow-layout>Fields</c-n26.flow-layout>", "div", "div", "div"
    )
    return {
        "root": class_name(form[0]),
        "wideRoot": _without(class_name(form[0]), "max-w-3xl"),
        "footer": class_name(form[-2]),
        "flowLayout": {
            "root": flow_root,
            "wideRoot": _without(flow_root, "max-w-5xl"),
            "columns": flow_columns,
            "body": flow_body,
        },
        "header": header,
        "section": section,
        "breadcrumb": {
            "list": class_name(trail[0]),
            "style": trail[0]["style"],
            "item": class_name(trail[1]),
            "link": class_name(trail[2]),
            "current": class_name(trail[4]),
        },
    }


def model_header_recipe():
    from types import SimpleNamespace
    from unittest import mock

    source = '<c-n26.model-header :miniature="miniature" />'
    # The narrow tab overflow is an island, but recipes precede its Vite build.
    with mock.patch(
        "n26.core.templatetags.react._entry", return_value=("/island.js", "")
    ):
        rendered = Template(CottonCompiler().process(source)).render(
            Context({"miniature": SimpleNamespace(pk="model", name="Model")})
        )
    elements = Elements(rendered).elements
    if not elements or elements[0][0] != "div":
        raise ValueError("Model header no longer starts with its layout container")
    return class_name(elements[0][1])


def tab_links_recipe():
    from unittest import mock

    tabs = [
        {"label": "One", "href": "/one/", "current": False},
        {"label": "Two", "href": "/two/", "current": True},
        {"label": "Three", "href": "/three/", "current": False},
    ]
    source = '<c-n26.tab-links :tabs="tabs" label="Which list" />'
    # Overflow composes an island before the manifest exists during a clean build.
    with mock.patch(
        "n26.core.templatetags.react._entry", return_value=("/island.js", "")
    ):
        rendered = Template(CottonCompiler().process(source)).render(
            Context({"tabs": tabs})
        )
    elements = Elements(rendered).elements

    def find(tag, *tokens, href=None):
        found = {
            class_name(attrs)
            for name, attrs in elements
            if name == tag
            and set(tokens) <= set(attrs.get("class", "").split())
            and (href is None or attrs.get("href") == href)
        }
        if len(found) != 1:
            raise ValueError(f"Tab-link recipe changed: {tag}, {tokens}: {found}")
        return found.pop()

    link_index = next(
        index
        for index, (tag, attrs) in enumerate(elements)
        if tag == "a" and "border-b-2" in attrs.get("class", "").split()
    )
    label_tag, label_attrs = elements[link_index + 1]
    if label_tag != "span":
        raise ValueError("Tab-link text no longer has its own span")
    return {
        "full": find("div", "sm:flex", "gap-x-1"),
        "narrow": find("div", "sm:hidden", "gap-x-1"),
        "current": find("a", "border-b-2", href="/two/"),
        "other": find("a", "border-b-2", href="/one/"),
        "label": class_name(label_attrs),
        "end": find("span", "order-last"),
        "overflow": find("span", "shrink-0", "border-b-2"),
    }


def name_list_recipe():
    root, item, separator, text = classes(
        "<c-n26.name-list :names=\"[{'text': 'Old Ruins'}]\" />",
        "ul",
        "li",
        "span",
        "span",
    )
    return dict(root=root, item=item, separator=separator, text=text)


def _switch_face(size="md", checked=False, accent=True):
    parts = ['<c-ui.switch.face name="example"', f' size="{size}"']
    if checked:
        parts.append(' :checked="True"')
    if not accent:
        parts.append(' :accent="False"')
    parts.append(" />")
    root, control, track, thumb = attributes(
        "".join(parts), "div", "input", "button", "span"
    )
    return root, control, class_name(track), class_name(thumb)


def _without(full, *removed):
    skip = set()
    for classes in removed:
        skip.update(classes.split())
    return " ".join(token for token in full.split() if token not in skip)


def switch_recipe():
    """Class strings from the server-drawn switch face, per size and state."""
    sizes = ("xs", "sm", "md", "lg", "xl", "2xl")
    root, control, _, _ = _switch_face()
    tracks = {}
    thumbs = {}
    for size in sizes:
        _, _, tracks[size], thumbs[size] = _switch_face(size=size)
        _, _, on_track, on_thumb = _switch_face(size=size, checked=True)
        tracks[f"{size}-on"] = on_track
        thumbs[f"{size}-on"] = on_thumb
    _, _, muted, _ = _switch_face(checked=True, accent=False)

    def expect(found, expected, label):
        if found != expected:
            raise ValueError(f"Cotton switch {label} classes changed: {found}")
        return found

    def track_state(classes, background, label):
        # Keep the resting colours pinned, and copy the state's pointer colours too.
        resting = " ".join(
            token
            for token in classes.split()
            if not token.startswith(("[--switch-", "dark:[--switch-"))
        )
        expect(resting, background, label)
        return classes

    track_checked = track_state(
        _without(tracks["md-on"], tracks["md"]), "bg-accent", "checked track"
    )
    track_unchecked = track_state(
        _without(tracks["md"], tracks["md-on"]),
        "bg-ink-200 dark:bg-ink-700",
        "unchecked track",
    )
    track_muted = track_state(
        _without(muted, tracks["md-on"]),
        "bg-[var(--color-accent-muted,currentColor)]",
        "muted track",
    )
    expected_tracks = {
        "xs": "h-4 w-7",
        "sm": "h-5 w-9",
        "md": "h-6 w-11",
        "lg": "h-7 w-14",
        "xl": "h-8 w-16",
        "2xl": "h-9 w-[4.5rem]",
    }
    expected_thumbs = {
        "xs": "h-3 w-3",
        "sm": "h-4 w-4",
        "md": "h-5 w-5",
        "lg": "h-6 w-6",
        "xl": "h-7 w-7",
        "2xl": "h-8 w-8",
    }
    size_recipes = {}
    for size in sizes:
        # md is the baseline the other sizes are diffed against, so its own
        # difference is empty. The tokens still have to be on the rendered face.
        if size == "md":
            track = expected_tracks["md"]
            thumb = expected_thumbs["md"]
            if track not in tracks["md"] or thumb not in thumbs["md"]:
                raise ValueError(
                    "Cotton switch md size classes changed: "
                    f"{tracks['md']} / {thumbs['md']}"
                )
        else:
            track = expect(
                _without(tracks[size], tracks["md"]),
                expected_tracks[size],
                f"{size} track",
            )
            thumb = expect(
                _without(thumbs[size], thumbs["md"]),
                expected_thumbs[size],
                f"{size} thumb",
            )
        on = expect(
            _without(thumbs[f"{size}-on"], thumbs[size]),
            {
                "xs": "translate-x-[0.875rem]",
                "sm": "translate-x-[1.125rem]",
                "md": "translate-x-[1.375rem]",
                "lg": "translate-x-[1.875rem]",
                "xl": "translate-x-[2.125rem]",
                "2xl": "translate-x-[2.375rem]",
            }[size],
            f"{size} thumb on",
        )
        off = expect(
            _without(thumbs[size], thumbs[f"{size}-on"]),
            "translate-x-0.5",
            f"{size} thumb off",
        )
        size_recipes[size] = {"track": track, "thumb": thumb, "on": on, "off": off}

    track_transition = root.get("data-track-transition")
    thumb_transition = root.get("data-thumb-transition")
    if (track_transition, thumb_transition) != (
        "transition-colors",
        "transition-transform",
    ):
        raise ValueError(
            f"Cotton switch transitions changed: {track_transition}, {thumb_transition}"
        )
    if (
        control.get("type") != "checkbox"
        or class_name(control) != "sr-only peer/switch"
    ):
        raise ValueError("Cotton switch checkbox changed")
    return {
        "root": class_name(root),
        "control": class_name(control),
        "track": _without(
            tracks["md"],
            "h-6 w-11",
            track_unchecked,
            track_checked,
        ),
        "thumb": _without(
            thumbs["md"], "h-5 w-5", "translate-x-0.5", size_recipes["md"]["on"]
        ),
        "trackTransition": track_transition,
        "trackChecked": track_checked,
        "trackCheckedMuted": track_muted,
        "trackUnchecked": track_unchecked,
        "thumbTransition": thumb_transition,
        "thumbChecked": size_recipes["md"]["on"],
        "thumbUnchecked": size_recipes["md"]["off"],
        "sizes": size_recipes,
    }


def _state_classes(checked_cls, unchecked_cls):
    """Split the classes shared by both states from the ones each state adds."""
    checked, unchecked = checked_cls.split(), unchecked_cls.split()
    checked_set, unchecked_set = set(checked), set(unchecked)
    base = [token for token in checked if token in unchecked_set]
    on = [token for token in checked if token not in unchecked_set]
    off = [token for token in unchecked if token not in checked_set]
    return " ".join(base), " ".join(on), " ".join(off)


def checkbox_card_recipe():
    """Class strings from the server-drawn card, including both ticked states.

    Inert lives in React. The static card never sets it, because nothing
    would clear it again.
    """
    tags = ("div", "label", "input", "span", "span", "span", "div")
    checked = attributes(
        '<c-n26.checkbox-card :static="True" :checked="True" '
        'label="Model" description="Profile">Controls</c-n26.checkbox-card>',
        *tags,
    )
    unchecked = attributes(
        '<c-n26.checkbox-card :static="True" '
        'label="Model" description="Profile">Controls</c-n26.checkbox-card>',
        *tags,
    )
    names = ("root", "header", "checkbox", "text", "label", "description", "body")
    parts = {}
    selection = nested = {}
    for name, on_attrs, off_attrs in zip(names, checked, unchecked, strict=True):
        if any(key.startswith(("x-", "@", ":")) for key in (*on_attrs, *off_attrs)):
            raise ValueError(f"Checkbox card {name} still carries Alpine")
        on_cls, off_cls = class_name(on_attrs), class_name(off_attrs)
        if name in ("root", "body"):
            base, picked, clear = _state_classes(on_cls, off_cls)
            parts[name] = base
            state = {"checked": picked, "unchecked": clear}
            if name == "root":
                selection = state
            else:
                nested = state
        elif on_cls != off_cls:
            raise ValueError(f"Checkbox card {name} classes changed with state")
        else:
            parts[name] = on_cls
    if checked[2].get("type") != "checkbox":
        raise ValueError("Checkbox card control changed")
    return {
        **parts,
        "selection": selection,
        "nested": nested,
        **checkbox_card_item_recipe(),
    }


def checkbox_card_item_recipe():
    """Class strings of a nested tick and of the header's meta text.

    The island's fallback draws both from data, so they are read from that
    fallback holding one item. React's rows then match the markup it replaces.
    The fallback is rendered on its own: the island's host needs the React
    build's manifest, which this export runs before.
    """
    from n26.core.checkbox_card import CheckboxCardItem
    from n26.core.templatetags.checkbox_card import checkbox_card_props

    props = checkbox_card_props(
        label="Model", meta="1¢", items=[CheckboxCardItem("n", "v", "Item", meta="1¢")]
    )
    rendered = Template('{% include "n26/includes/checkbox_card_face.html" %}').render(
        Context({"props_": props, "label": "Model", "checked": False, "attrs": ""})
    )
    elements = Elements(rendered).elements
    metas = [attrs for _, attrs in elements if "data-checkbox-meta" in attrs]
    start = next(
        (i for i, (_, attrs) in enumerate(elements) if "data-checkbox-item" in attrs),
        None,
    )
    row = elements[start : start + 4] if start is not None else []
    if len(metas) != 1 or [tag for tag, _ in row] != ["label", "input", "span", "span"]:
        raise ValueError(f"Checkbox card item structure changed: {row}")
    if row[1][1].get("type") != "checkbox":
        raise ValueError("Checkbox card item control changed")
    item, control, text, figure = (class_name(attrs) for _, attrs in row)
    return {
        "meta": class_name(metas[0]),
        "item": item,
        "itemInput": control,
        "itemLabel": text,
        "itemMeta": figure,
    }


def callout_recipe():
    """Extract the static, icon-free warning used beside selection controls."""
    root, content, body = classes(
        '<c-ui.alert variant="warning" :icon="False">Explanation.</c-ui.alert>',
        "div",
        "div",
        "div",
    )
    return {"root": root, "content": content, "body": body}


def radio_cards_recipe():
    """Extract the wrapping group and the card states used by the composer."""
    fieldset, legend, description, grid = attributes(
        '<c-n26.radio-cards label="Kind" description="Help" min="var(--radio-card-min)" />',
        "fieldset",
        "legend",
        "p",
        "div",
    )
    style = grid.get("style", "").strip()
    match = re.fullmatch(r"grid-template-columns:\s*([^;]+);?", style)
    if not match or "var(--radio-card-min)" not in match[1]:
        raise ValueError(f"Radio-card grid style changed: {style}")

    enabled_source = (
        '<c-n26.radio-cards.card name="kind" value="one" label="One" '
        'description="Description" example="Example" :wrap="True">'
        '<c-slot name="flair"><c-ui.badge color="amber" size="sm">'
        "Deprecated</c-ui.badge></c-slot></c-n26.radio-cards.card>"
    )
    enabled_tags = (
        "label",
        "input",
        "span",
        "span",
        "span",
        "span",
        "span",
        "span",
        "span",
        "svg",
        "span",
    )
    enabled = attributes(enabled_source, *enabled_tags)
    unwrapped = attributes(
        enabled_source.replace(':wrap="True"', ':wrap="False"'), *enabled_tags
    )
    detail_source = (
        '<c-n26.radio-cards.card label="One">Details</c-n26.radio-cards.card>'
    )
    detail_elements = Elements(
        Template(CottonCompiler().process(detail_source)).render(Context())
    ).elements
    detail = [
        attrs
        for tag, attrs in detail_elements
        if tag == "span"
        and {"mt-2", "border-t", "pt-2"} <= set(attrs.get("class", "").split())
    ]
    if len(detail) != 1:
        raise ValueError("Radio-card detail slot changed")
    disabled = attributes(
        '<c-n26.radio-cards.card name="kind" value="one" label="One" '
        'reason="Reason" :wrap="True" :disabled="True" />',
        "label",
        "input",
        "span",
        "span",
        "span",
        "span",
    )
    if enabled[1].get("type") != "radio" or "disabled" not in disabled[1]:
        raise ValueError("Radio-card controls changed")

    return {
        "group": {
            "root": class_name(fieldset),
            "legend": class_name(legend),
            "description": class_name(description),
            "grid": class_name(grid),
            "gridTemplateColumns": match[1],
        },
        "card": {
            "enabled": class_name(enabled[0]),
            "disabled": class_name(disabled[0]),
            "input": class_name(enabled[1]),
            "content": class_name(enabled[2]),
            "label": class_name(enabled[3]),
            "labelUnwrapped": class_name(unwrapped[3]),
            "flairText": class_name(enabled[4]),
            "flairTextUnwrapped": class_name(unwrapped[4]),
            "flair": class_name(enabled[5]),
            "flairUnwrapped": class_name(unwrapped[5]),
            "description": class_name(enabled[7]),
            "descriptionUnwrapped": class_name(unwrapped[7]),
            "details": class_name(detail[0]),
            "reason": class_name(disabled[5]),
            "example": class_name(enabled[8]),
            "exampleIcon": class_name(enabled[9]),
            "exampleText": class_name(enabled[10]),
        },
    }


def filter_menu_recipe():
    """Render the kit pieces behind the React filter menu with one option."""
    source = """
<c-ui.checkbox.group name="filter" :values="[]" class="contents">
    <div class="inline-block">
        <c-ui.dropdown align="start" position="bottom" min_width="20rem">
            <c-slot name="trigger">
                <c-ui.button size="sm" variant="default">
                    <span class="flex items-center justify-center gap-1.5">
                        Filter
                        <span class="rounded-full bg-ink-500/15 px-1.5 text-xs tabular-nums"></span>
                        <c-n26.icon name="chevron-down" class="size-4" stroke_width="2" />
                    </span>
                </c-ui.button>
            </c-slot>
            <div class="p-3">
                <div class="pb-2 text-sm">
                    <button type="button" class="rounded text-accent-text hover:underline focus-ring">All</button>
                    <span class="px-1 text-muted">/</span>
                    <button type="button" class="rounded text-accent-text hover:underline focus-ring">None</button>
                </div>
                <div class="max-h-72 space-y-2 overflow-y-auto py-1">
                    {% for option in options %}
                        <div class="flex items-center gap-2">
                            <c-ui.checkbox value="{{ option.value }}" label="{{ option.label }}" />
                            <span class="text-muted">·</span>
                            <button type="button" class="shrink-0 rounded text-sm text-accent-text hover:underline focus-ring">only</button>
                        </div>
                    {% endfor %}
                </div>
                <div class="mt-3 border-t border-box-border pt-3"></div>
            </div>
        </c-ui.dropdown>
    </div>
</c-ui.checkbox.group>
"""
    rendered = Template(CottonCompiler().process(source)).render(
        Context({"options": [{"value": "one", "label": "One"}]})
    )
    elements = Elements(rendered).elements
    expected = (
        "fieldset",
        "div",
        "div",
        "div",
        "div",
        "button",
        "span",
        "span",
        "svg",
        "path",
        "div",
        "div",
        "div",
        "button",
        "span",
        "button",
        "div",
        "div",
        "label",
        "input",
        "div",
        "div",
        "svg",
        "path",
        "div",
        "div",
        "span",
        "button",
        "div",
    )
    if tuple(tag for tag, _ in elements) != expected:
        raise ValueError(f"Cotton filter-menu structure changed: {elements}")

    def at(index):
        return " ".join(elements[index][1].get("class", "").split())

    def state_classes(index, attribute, expected):
        found = tuple(
            " ".join(value.split())
            for value in re.findall(r"'([^']+)'\s*:", elements[index][1][attribute])
        )
        if found != expected:
            raise ValueError(
                f"Cotton filter-menu state classes changed: {index}: {found}"
            )
        return found

    indicator_states = state_classes(
        21,
        ":class",
        (
            "border-accent bg-accent",
            "border-ink-300 dark:border-ink-600",
        ),
    )
    check_states = state_classes(
        22,
        ":class",
        ("scale-100", "scale-0", "text-accent-foreground"),
    )
    indicator_base = at(21).replace(indicator_states[1], "").strip()
    check_base = at(22).replace(check_states[1], "").strip()

    return {
        "root": at(3),
        "trigger": at(5),
        "triggerContent": at(6),
        "count": at(7),
        "panel": at(10),
        "body": at(11),
        "quickActions": at(12),
        "quickAction": at(13),
        "separator": at(14),
        "options": at(16),
        "option": at(17),
        "checkbox": at(18),
        "checkboxInput": at(19),
        "checkboxIndicatorWrap": at(20),
        "checkboxIndicator": indicator_base,
        "checkboxIndicatorChecked": indicator_states[0],
        "checkboxIndicatorUnchecked": indicator_states[1],
        "checkboxCheck": check_base,
        "checkboxCheckChecked": f"{check_states[0]} {check_states[2]}",
        "checkboxCheckUnchecked": check_states[1],
        "checkboxContent": at(24),
        "checkboxText": at(25),
        "only": at(27),
        "actions": at(28),
        "triggerXs": classes(
            '<c-ui.button size="xs" variant="default">Filter</c-ui.button>',
            "button",
        )[0],
        "triggerMd": classes(
            '<c-ui.button size="md" variant="default">Filter</c-ui.button>',
            "button",
        )[0],
    }


def quick_switcher_recipe():
    """Extract the static presentation of the navigation quick switcher.

    Rendered with one current and one ordinary row, so the row states are
    read from the real item template rather than restated here.
    """
    source = (
        '<c-n26.quick-switcher label="Label" href="/" menu_label="Switch">'
        '<c-n26.quick-switcher.item label="Here" href="/here" :current="True" />'
        '<c-n26.quick-switcher.item label="There" href="/there" />'
        "</c-n26.quick-switcher>"
    )
    rendered = Template(CottonCompiler().process(source)).render(Context())
    elements = Elements(rendered.split("<noscript>")[0]).elements
    expected = (
        "div",
        "div",
        "a",
        "span",
        "span",
        "div",
        "div",
        "button",
        "span",
        "svg",
        "path",
        "div",
        "div",
        "div",
        "div",
        "div",
        "svg",
        "path",
        "circle",
        "input",
        "div",
        "a",
        "span",
        "svg",
        "path",
        "a",
        "span",
        "p",
    )
    if tuple(tag for tag, _ in elements) != expected:
        raise ValueError(f"Cotton quick-switcher structure changed: {elements}")

    def at(index):
        return " ".join(elements[index][1].get("class", "").split())

    current_state = (
        "bg-ink-100 font-medium text-ink-900 dark:bg-ink-800 dark:text-ink-100"
    )
    other_state = "text-ink-700 dark:text-ink-300"
    if not at(21).endswith(current_state) or not at(25).endswith(other_state):
        raise ValueError("Cotton quick-switcher row states changed")
    highlight = re.fullmatch(
        r"\{\s*'([^']+)'\s*:\s*active === id\s*\}", elements[25][1].get(":class", "")
    )
    if not highlight:
        raise ValueError("Cotton quick-switcher highlight changed")
    worded = Template(
        CottonCompiler().process(
            '<c-n26.quick-switcher menu_label="Add" trigger_words="Add a skill">'
            '<c-n26.quick-switcher.choice label="Here" />'
            "</c-n26.quick-switcher>"
        )
    ).render(Context())
    parts = Elements(worded.split("<noscript>")[0]).elements
    chevrons = [
        a
        for tag, a in parts
        if tag == "button"
        and a.get("aria-haspopup")
        and "n26-switcher-trigger" in class_name(a).split()
    ]
    choices = [a for tag, a in parts if tag == "button" and a.get("role") == "menuitem"]
    words = [
        a
        for tag, a in parts
        if tag == "span" and "n26-switcher-words" in class_name(a).split()
    ]
    if len(chevrons) != 1 or len(choices) != 1 or len(words) != 1:
        raise ValueError("Cotton quick-switcher trigger words or choice changed")

    return {
        "root": at(0),
        "group": at(1),
        "label": at(2),
        "chevronWords": class_name(chevrons[0]),
        "triggerWords": class_name(words[0]),
        "choice": class_name(choices[0]),
        "labelContent": at(3),
        "labelText": at(4),
        "chevron": at(7),
        "chevronIcon": at(8),
        "chevronSvg": at(9),
        "panel": at(11),
        "body": at(12),
        "header": at(13),
        "inputGroup": at(14),
        "inputIcon": at(15),
        "input": at(19),
        "row": at(25).removesuffix(other_state).strip(),
        "rowCurrent": current_state,
        "rowOther": other_state,
        "rowHighlight": highlight[1],
        "rowLabel": at(22),
        "rowCheck": at(23),
        "empty": at(27),
    }


def action_menu_recipe():
    """Extract the link menu's panel, items and separator from the dropdown.

    Alpine supplies the dropdown's state and placement; React owns them for the
    action menu. The element sequence still comes from the real component, so a
    structural change fails this build instead of silently drifting the adapter.
    """
    source = (
        '<c-ui.dropdown strategy="fixed" trigger_text="Actions">'
        '<c-ui.dropdown.item href="/one">One</c-ui.dropdown.item>'
        "<c-ui.dropdown.separator />"
        '<c-ui.dropdown.item href="/two" variant="danger">Two</c-ui.dropdown.item>'
        "</c-ui.dropdown>"
    )
    rendered = Template(CottonCompiler().process(source)).render(Context())
    elements = Elements(rendered).elements
    expected = ("div", "button", "svg", "path", "div", "a", "span", "div", "a", "span")
    if tuple(tag for tag, _ in elements) != expected:
        raise ValueError(f"Cotton dropdown structure changed: {elements}")

    def at(index):
        return class_name(elements[index][1])

    panel, item, separator, danger = (elements[i][1] for i in (4, 5, 7, 8))
    if (
        panel.get("role") != "menu"
        or {item.get("role"), danger.get("role")} != {"menuitem"}
        or {item.get("tabindex"), danger.get("tabindex")} != {"-1"}
        or separator.get("role") != "separator"
        or "text-red-600" not in at(8)
        # The n26 override, not the kit file, is what pages draw.
        or "overscroll-contain" not in at(4)
    ):
        raise ValueError("Cotton dropdown roles or states changed")
    return {
        "panel": at(4),
        "item": at(5),
        "itemLabel": at(6),
        "separator": at(7),
        "itemDanger": at(8),
    }


def pick_list_recipe():
    """Extract the pick list's boxes and group headings from their Cotton."""
    from types import SimpleNamespace

    def box(**fields):
        defaults = {"detail": "", "granted_by": "", "fixed_because": ""}
        option = SimpleNamespace(
            key="k", name="Name", is_current=False, **(defaults | fields)
        )
        rendered = Template(
            CottonCompiler().process('<c-n26.pick-list.box :option="option" />')
        ).render(Context({"option": option}))
        return Elements(rendered).elements

    free = box(detail="Detail")
    held = box(granted_by="Keen-eyed")
    if [tag for tag, _ in free] != ["label", "input", "span", "span", "span"]:
        raise ValueError(f"Cotton pick-list box structure changed: {free}")
    if held[0][0] != "label" or "disabled" not in held[1][1]:
        raise ValueError("Cotton pick-list box no longer disables a granted option")
    legend, caption = classes(
        '<c-n26.pick-list.legend name="Name" caption="Caption" />', "legend", "span"
    )
    muted_legend = classes(
        '<c-n26.pick-list.legend name="Name" tone="muted" />', "legend"
    )[0]
    return {
        "box": class_name(free[0][1]),
        "boxFixed": class_name(held[0][1]),
        "checkbox": class_name(free[1][1]),
        "text": class_name(free[2][1]),
        "name": class_name(free[3][1]),
        "remark": class_name(free[4][1]),
        "legend": legend,
        "mutedLegend": muted_legend,
        "caption": caption,
    }


def flow_progress_recipe():
    from bs4 import BeautifulSoup

    from n26.core.flow import FlowStep

    def draw(steps, layout="inline"):
        source = f'<c-n26.flow-progress :steps="steps" layout="{layout}" />'
        return BeautifulSoup(
            Template(CottonCompiler().process(source)).render(
                Context({"steps": steps})
            ),
            "html.parser",
        )

    short = draw([FlowStep("First"), FlowStep("Next")])
    long = draw([FlowStep("Step") for _ in range(5)])
    sidebar = draw(
        [
            FlowStep("First"),
            FlowStep("Second"),
            FlowStep("Current", current=True),
            FlowStep("Next"),
        ],
        "sidebar",
    )
    states = {}
    sidebar_dots = {}

    def classes(node):
        return " ".join(node.get("class", []))

    for name in ("current", "complete", "skipped", "future"):
        options = {name: True} if name != "future" else {}
        plain = draw([FlowStep("Step", **options)])
        linked = draw([FlowStep("Step", href="/", **options)])

        states[name] = {
            "circle": classes(plain.select_one("li > span")),
            "label": classes(plain.select("li > span")[1]),
            "link": classes(linked.select_one("li > a")) if name != "skipped" else "",
        }
        sidebar_dots[name] = classes(
            draw([FlowStep("Step", **options)], "sidebar").select_one("[data-flow-dot]")
        )
    return {
        "shortList": " ".join(short.ol["class"]),
        "longList": " ".join(long.ol["class"]),
        "shortItem": " ".join(short.li["class"]),
        "longItem": " ".join(long.li["class"]),
        "separator": " ".join(short.select_one("li > span[aria-hidden]")["class"]),
        "states": states,
        "sidebar": {
            "root": classes(sidebar.nav),
            "list": classes(sidebar.ol),
            "item": classes(sidebar.li),
            "currentItem": classes(sidebar.select_one('[aria-current="step"]')),
            "pastMarker": classes(sidebar.select_one("[data-flow-past]")),
            "currentMarker": classes(sidebar.select_one("[data-flow-current]")),
            "nextMarker": classes(sidebar.select_one("[data-flow-next]")),
            "connector": classes(sidebar.select_one("[data-flow-connector]")),
            "dots": sidebar_dots,
        },
    }


def dialog_recipe():
    dialog, form, header, title, lead, actions = attributes(
        '<c-n26.dialog title="Title" lead="Lead" action="/" cancel_url="/" submit_label="Save">Content</c-n26.dialog>',
        "dialog",
        "form",
        "div",
        "h2",
        "p",
        "div",
    )
    promoted = re.search(r"'([^']*)': promoted", dialog.get(":class", ""))
    if promoted is None:
        raise ValueError("Cotton dialog's modal class changed")
    return {
        "root": f"{_without(class_name(dialog), 'static', 'm-0')} {promoted[1]}",
        "form": class_name(form),
        "header": class_name(header),
        "title": class_name(title),
        "lead": class_name(lead),
    }


def _tick_list_html(disabled):
    """One group, one option, so the list's class strings can be read off."""
    from django.template import Context, Template

    from n26.core.render import ChoiceOffer, Choosable, ChoosableGroup

    offer = ChoiceOffer(
        label="Who is visiting",
        groups=[
            ChoosableGroup(
                name="2 Trade Points each",
                options=[Choosable(key="1", name="Vex")],
            )
        ],
    )
    flag = "True" if disabled else "False"
    source = f'<c-n26.tick-list :offer="offer" name="visiting" :disabled="{flag}" />'
    return Template(CottonCompiler().process(source)).render(Context({"offer": offer}))


def tick_list_recipe():
    """Class strings from the cotton tick list, enabled and shut."""
    enabled = Elements(_tick_list_html(False)).elements
    shut = Elements(_tick_list_html(True)).elements
    wanted = ("div", "fieldset", "legend", "div", "label", "input", "span", "span")
    found = [tag for tag, _attrs in enabled if tag in wanted]
    # The two spans are the text wrap and the option name. Keep that order.
    if tuple(found) != wanted:
        raise ValueError(f"Cotton tick list structure changed: {found}")
    picked = [attrs for tag, attrs in enabled if tag in wanted]
    root, _fieldset, legend, options, label, control, text, name = picked
    shut_label = next(attrs for tag, attrs in shut if tag == "label")
    return {
        "root": class_name(root),
        "legend": class_name(legend),
        "options": class_name(options),
        "label": class_name(label),
        "labelDisabled": class_name(shut_label),
        "input": class_name(control),
        "text": class_name(text),
        "name": class_name(name),
    }


def svg_tags():
    from n26.badges import SVG_TAGS

    return SVG_TAGS


def svg_props():
    from n26.badges import SVG_PROPS

    return SVG_PROPS


def range_menu_recipe():
    """Extract the two-thumb range menu: its trigger, panel, slider and ends.

    The kit dropdown and the slider's Alpine supply its behaviour, so React
    owns those; the element sequence still comes from the real component.
    """
    source = (
        '<c-n26.range-menu label="Range" model_min="lo" model_max="hi" '
        'min="0" max="100" at_max_label="Any" />'
    )
    rendered = Template(CottonCompiler().process(source)).render(Context())
    elements = Elements(rendered).elements
    expected = (
        "div",
        "div",
        "div",
        "button",
        "span",
        "span",
        "span",
        "span",
        "span",
        "span",
        "svg",
        "path",
        "div",
        "div",
        "div",
        "span",
        "span",
        "span",
        "span",
        "div",
        "div",
        "div",
        "input",
        "input",
        "div",
        "span",
        "span",
    )
    if tuple(tag for tag, _ in elements) != expected:
        raise ValueError(f"Cotton range-menu structure changed: {elements}")

    def at(index):
        return " ".join(elements[index][1].get("class", "").split())

    single = Elements(
        Template(
            CottonCompiler().process(
                '<c-n26.range-slider model="value" min="0" max="100" />'
            )
        ).render(Context())
    ).elements
    inputs = [attrs for tag, attrs in single if tag == "input"]
    if len(inputs) != 1:
        raise ValueError("Cotton single range slider changed")
    return {
        "valueLabel": inputs[0]["aria-label"],
        "root": at(0),
        "anchor": at(1),
        "trigger": at(3),
        "triggerContent": at(4),
        "value": at(5),
        "panel": at(12),
        "body": at(13),
        "heading": at(14),
        "headingLabel": at(15),
        "headingValue": at(16),
        "slider": at(19),
        "track": at(20),
        "fill": at(21),
        "minimumLabel": elements[22][1]["aria-label"],
        "maximumLabel": elements[23][1]["aria-label"],
        "ends": at(24),
    }


def toggle_recipe():
    """The label <c-n26.toggle> wraps round its switch and words.

    The switch inside is an island, and this export runs before Vite has
    written the manifest that names its module, so a stand-in module is used.
    """
    from unittest import mock

    with mock.patch(
        "n26.core.templatetags.react._entry", return_value=("/island.js", "")
    ):
        return classes('<c-n26.toggle label="Hide" />', "label", "span", "span")[0]


def user_link_recipe():
    """A person's name in the surrounding colour, with their badge's wrapper."""
    link, text, flair = attributes(
        '<c-n26.flair-link text="Name" href="/u/" tone="current" label="Badge">'
        '<svg viewBox="0 0 1 1"></svg></c-n26.flair-link>',
        "a",
        "span",
        "span",
    )
    if flair.get("role") != "img":
        raise ValueError("Flair-link no longer names its flair as an image")
    # Without an href the name is plain text in a span, as a trigger needs.
    plain, _ = attributes(
        '<c-n26.flair-link text="Name" tone="current" underline="none" label="Badge">'
        '<svg viewBox="0 0 1 1"></svg></c-n26.flair-link>',
        "span",
        "span",
    )
    (wrapped,) = classes(
        '<c-n26.user-link href="/u/" tone="current" :wrap="True" />', "a"
    )
    return {
        "link": class_name(link),
        "wrap": wrapped.removeprefix(class_name(link)).strip(),
        "text": class_name(text),
        "flair": class_name(flair),
        "plain": class_name(plain),
    }


def site_nav_trigger_recipe():
    """The account button <c-n26.site.nav> draws until the account-menu
    island mounts, including the phone icon and the name shown on larger screens."""
    from unittest import mock

    with mock.patch(
        "n26.core.templatetags.react._entry", return_value=("/island.js", "")
    ):
        rendered = Template(
            CottonCompiler().process(
                '<c-n26.site.nav user_label="Name" :unread="2" :account="account" />'
            )
        ).render(Context({"account": {"label": "Open account menu"}}))
    elements = Elements(rendered).elements
    at = next(
        index
        for index, (tag, attrs) in enumerate(elements)
        if tag == "button" and attrs.get("title") == "Open account menu"
    )
    button, name, icons = (elements[at + offset] for offset in (0, 1, 2))
    if (
        name[0] != "span"
        or icons[0] != "span"
        or "n26-icon-only" not in class_name(icons[1])
    ):
        raise ValueError(f"Site nav account button changed: {elements[at : at + 3]}")
    badge_at, badge = next(
        (index, attrs)
        for index, (tag, attrs) in enumerate(elements[at:], start=at)
        if tag == "span" and "rounded-full" in class_name(attrs)
    )
    (mobile_icon,) = (
        attrs
        for tag, attrs in elements[at:badge_at]
        if tag == "svg" and "@min-[40rem]/site:hidden" in class_name(attrs).split()
    )
    pill = count_badge_recipe()["root"].split()
    return {
        "button": class_name(button[1]),
        "name": class_name(name[1]),
        "icons": class_name(icons[1]),
        "mobileIcon": class_name(mobile_icon),
        # Only what the bar adds to the count pill: where it sits.
        "badge": " ".join(c for c in class_name(badge).split() if c not in pill),
    }


def dropdown_group_recipe():
    """A labelled section of a dropdown: its wrapper and its heading."""
    root, label = classes(
        '<c-ui.dropdown.group label="Theme">Item</c-ui.dropdown.group>', "div", "div"
    )
    return {"root": root, "label": label}


def colour_picker_recipe():
    from n26.core.colours import GANG_COLOURS

    values = ("", *GANG_COLOURS)
    control_tags = ("label", "input", "span", "span")
    _, legend, description, grid, *controls = attributes(
        '<c-n26.colour-picker label="Colour" description="Help" />',
        "fieldset",
        "legend",
        "p",
        "div",
        *(control_tags * len(values)),
    )
    choices = []
    for value, (label, field, tile, text) in zip(
        values, batched(controls, len(control_tags), strict=True), strict=True
    ):
        if field.get("value") != value or field.get("type") != "radio":
            raise ValueError(f"Cotton gang colour picker does not offer {value!r}")
        choices.append(
            {
                "value": value,
                "label": label["title"],
                "labelClass": class_name(label),
                "inputClass": class_name(field),
                "tileClass": class_name(tile),
                "textClass": class_name(text),
            }
        )
    return {
        "legend": class_name(legend),
        "description": class_name(description),
        "grid": class_name(grid),
        "choices": choices,
    }


def count_badge_recipe():
    """The red count pill, with its visible face and its spoken words."""
    root, face, spoken = attributes(
        '<c-n26.count-badge :count="120" label="unread notifications" />',
        "span",
        "span",
        "span",
    )
    if face.get("aria-hidden") != "true" or "sr-only" not in class_name(spoken):
        raise ValueError("Count badge no longer hides its face and speaks its count")
    return {"root": class_name(root), "spoken": class_name(spoken)}


def _svg_props(attrs):
    """SVG attributes under React's names: stroke-width becomes strokeWidth."""
    return {re.sub(r"-([a-z])", lambda m: m[1].upper(), k): v for k, v in attrs.items()}


def react_mark_recipe():
    """Extract the gallery's React mark: a dot and three orbits in one group."""
    svg, dot, group, *orbits = attributes(
        '{% include "designsystem/_react_mark.html" with size="size-3" %}',
        "svg",
        "circle",
        "g",
        "ellipse",
        "ellipse",
        "ellipse",
    )
    if svg.get("role") != "img" or not svg.get("aria-label"):
        raise ValueError("React mark is no longer a labelled image")
    return {
        # HTMLParser lowercases attribute names; React needs viewBox.
        "viewBox": svg["viewbox"],
        "className": class_name(svg),
        "label": svg["aria-label"],
        "dot": _svg_props(dot),
        "group": _svg_props(group),
        "orbits": [_svg_props(orbit) for orbit in orbits],
    }


def button_recipe():
    """Separate size from appearance so buttons and links share one scale."""
    sizes = ("xs", "sm", "md", "lg", "xl", "2xl")
    variants = (
        "default",
        "primary",
        "success",
        "subtle",
        "danger",
        "ghost",
        "tint",
        "text",
        "text-danger",
    )

    def render(
        tag="button", variant="default", *, size=None, compact=False, outlined=False
    ):
        options = [f'variant="{variant}"']
        if tag == "a":
            options.append('href="/"')
        if outlined:
            options.append(':outlined="True"')
        if compact:
            options.append(':compact="True"')
        # Suppress only the default size when extracting the rest of the recipe.
        if size is None:
            options.append(":size_classes=\"{'md': ''}\"")
        else:
            options.append(f'size="{size}"')
        return classes(f"<c-ui.button {' '.join(options)}>Save</c-ui.button>", tag)[0]

    def appearance(tag):
        return {
            "plain": {variant: render(tag, variant) for variant in variants},
            "outlined": {
                variant: render(tag, variant, outlined=True) for variant in variants
            },
        }

    base = render()
    return {
        "button": appearance("button"),
        "link": appearance("a"),
        "sizes": {size: _without(render(size=size), base) for size in sizes},
        "compact": {
            size: _without(render(size=size, compact=True), base) for size in sizes
        },
    }


def action_facts_recipe():
    context = {
        "changes": [{"label": "XP", "value": "4 → 0"}],
        "attempts": [
            {
                "roll": 2,
                "result_name": "Dodge",
                "is_available": False,
                "unavailable_reason": "Already selected",
            }
        ],
    }
    source = '<c-n26.action-facts stage="{stage}" model_name="Mara" outcome="Advance" :show_outcome="True" description="Description" selection_title="Dodge" selection_description="Effect" selection_meta="Rating +5¢" change_href="/" :changes="changes" :correction="True" :retained_payment="True" :retained_roll="True" hold_reason="On hold" roll_value="12" roll_explanation="Choose a result" :attempts="attempts">Rating</c-n26.action-facts>'
    result = {}
    for stage in (
        "review",
        "done",
        "on-hold",
        "undo",
        "by-hand",
        "cancel",
        "roll",
        "attempts",
        "detail",
        "back",
        "danger",
    ):
        rendered = Template(
            CottonCompiler().process(source.format(stage=stage))
        ).render(Context(context))
        for _, attrs in Elements(rendered).elements:
            if key := attrs.get("data-action-part"):
                value = class_name(attrs)
                if key in result and result[key] != value:
                    raise ValueError(f"Cotton action facts variant changed: {key}")
                result[key] = value
    ghost = class_name(
        attributes('<c-ui.button href="/" variant="ghost">Back</c-ui.button>', "a")[0]
    )
    for key in ("back", "danger"):
        result[key] = _without(result[key], *ghost.split())
    expected = {
        "summary",
        "outcome",
        "caption",
        "muted",
        "selection",
        "title",
        "description",
        "changes",
        "note",
        "cancel",
        "rollValue",
        "explanation",
        "attempts",
        "attemptValue",
        "detail",
        "back",
        "danger",
    }
    if result.keys() != expected:
        raise ValueError(
            f"Cotton action fact parts changed: {result.keys() ^ expected}"
        )
    return result


def payment_figures_recipe():
    from n26.core.flow import PaymentFigures

    figures = PaymentFigures(label="XP", available="0", price="2", remaining="0")
    rendered = Template(
        CottonCompiler().process('<c-n26.payment-figures :figures="figures" />')
    ).render(Context({"figures": figures}))
    elements = Elements(rendered).elements
    expected = (
        "div",
        "dl",
        "div",
        "dt",
        "dd",
        "span",
        "span",
        "div",
        "dt",
        "dd",
        "span",
        "span",
    )
    if tuple(tag for tag, _ in elements) != expected:
        raise ValueError("Cotton payment figures structure changed")
    parts = [class_name(attrs) for _, attrs in elements]
    if parts[2:7] != parts[7:12]:
        raise ValueError("Cotton payment figures columns no longer share a recipe")
    return dict(
        zip(
            ("root", "list", "figure", "label", "value", "number", "unit"),
            parts[:7],
            strict=True,
        )
    )


def pagination_recipe():
    """Classes and chevrons from c-ui.pagination, including the disabled state."""

    def link(source, *, icon=False):
        rendered = Template(CottonCompiler().process(source)).render(Context())
        elements = Elements(rendered).elements
        anchors = [attrs for tag, attrs in elements if tag == "a"]
        paths = [attrs for tag, attrs in elements if tag == "path"]
        icons = [attrs for tag, attrs in elements if tag == "svg"]
        if len(anchors) != 1 or (icon and (len(paths) != 1 or len(icons) != 1)):
            raise ValueError(f"Cotton pagination link changed: {source}")
        return (
            class_name(anchors[0]),
            paths[0]["d"] if icon else "",
            class_name(icons[0]) if icon else "",
        )

    previous, previous_path, icon = link(
        '<c-ui.pagination.prev href="/prev" />', icon=True
    )
    disabled, _, _ = link('<c-ui.pagination.prev :disabled="True" />', icon=True)
    idle, _, _ = link('<c-ui.pagination.item href="/n">2</c-ui.pagination.item>')
    current, _, _ = link(
        '<c-ui.pagination.item href="/n" :current="True">1</c-ui.pagination.item>'
    )
    following, next_path, _ = link('<c-ui.pagination.next href="/next" />', icon=True)
    if following != previous or "pointer-events-none" not in disabled:
        raise ValueError("Cotton pagination ends no longer share one recipe")
    nav, items = classes(
        '<c-ui.pagination class="n26-pagination"></c-ui.pagination>',
        "nav",
        "ul",
    )
    return {
        "nav": nav,
        "list": items,
        "previous": previous,
        "disabled": disabled,
        "idle": idle,
        "current": current,
        "ellipsis": classes("<c-ui.pagination.ellipsis />", "span")[0],
        "icon": icon,
        "previousPath": previous_path,
        "nextPath": next_path,
    }


BADGE_COLOURS = (
    "ink",
    "red",
    "orange",
    "amber",
    "yellow",
    "lime",
    "green",
    "emerald",
    "teal",
    "cyan",
    "sky",
    "blue",
    "indigo",
    "violet",
    "purple",
    "fuchsia",
    "pink",
    "rose",
)


def badge_link_recipe():
    """Small linked badges, soft and solid, for every kit colour."""
    soft = {}
    solid = {}
    for color in BADGE_COLOURS:
        soft[color] = classes(
            f'<c-ui.badge href="/" color="{color}" size="sm">{color}</c-ui.badge>',
            "a",
        )[0]
        solid[color] = classes(
            f'<c-ui.badge href="/" color="{color}" size="sm" variant="solid">'
            f"{color}</c-ui.badge>",
            "a",
        )[0]
    return {"soft": soft, "solid": solid}


def navlist_sidebar_recipe():
    """Sidebar navlist classes. Scroll memory stays in React."""
    idle = classes(
        '<c-ui.navlist variant="sidebar" aria-label="Entries">'
        '<c-ui.navlist.item href="/next">Next</c-ui.navlist.item>'
        "</c-ui.navlist>",
        "nav",
        "a",
        "span",
    )
    current = classes(
        '<c-ui.navlist variant="sidebar" aria-label="Entries">'
        '<c-ui.navlist.item href="/here" :current="True">Here</c-ui.navlist.item>'
        "</c-ui.navlist>",
        "nav",
        "a",
        "span",
    )
    if "is-current" not in current[1]:
        raise ValueError("Navlist current marker changed")
    return {
        "nav": idle[0],
        "item": idle[1],
        "current": current[1],
        "label": idle[2],
    }


def changelog_recipe():
    """List and entry classes from the Cotton changelog components."""
    filled = classes(
        '<c-n26.changelog heading="">'
        '<c-n26.changelog.entry title="Title" date="1 Aug 2026" href="/e/" '
        'body="<p>Hi</p>">'
        '<c-slot name="tags"><span>N26</span></c-slot>'
        "</c-n26.changelog.entry></c-n26.changelog>",
        "section",
        "div",
        "div",
        "div",
        "h3",
        "a",
        "span",
        "span",
        "div",
        "span",
        "div",
        "p",
    )
    empty = classes(
        '<c-n26.changelog heading="" empty="Nothing yet."></c-n26.changelog>',
        "section",
        "p",
    )
    body = classes('<c-n26.rich-text value="<p>Hi</p>" class="mt-6" />', "div")
    aligned = Template(
        CottonCompiler().process(
            '<c-n26.changelog heading="Latest updates" href="/changelog/" '
            ':align_rule="True">'
            '<c-n26.changelog.entry title="Title" date="1 Aug 2026" href="/e/" '
            'body="<p>Hi</p>">'
            "</c-n26.changelog.entry></c-n26.changelog>"
        )
    ).render(Context())
    aligned_elements = Elements(aligned).elements
    aligned_tags = [tag for tag, _ in aligned_elements[:7]]
    if aligned_tags != ["section", "div", "h2", "a", "span", "span", "div"]:
        raise ValueError(f"Aligned changelog structure changed: {aligned_tags}")
    view_all = class_name(aligned_elements[3][1])
    if not view_all.endswith(" text-sm"):
        raise ValueError(f"Aligned changelog view-all class changed: {view_all}")
    return {
        "section": filled[0],
        "list": filled[1],
        "entry": filled[2],
        "row": filled[3],
        "title": filled[4],
        "date": filled[7],
        "tags": filled[8],
        "summary": filled[10],
        "empty": empty[1],
        "body": body[0],
        "alignedSection": class_name(aligned_elements[0][1]),
        "alignedHeader": class_name(aligned_elements[1][1]),
        "alignedHeading": class_name(aligned_elements[2][1]),
        "alignedViewAll": "text-sm",
        "alignedList": class_name(aligned_elements[6][1]),
    }


def recipes():
    from n26.core.icons import resolve
    from n26.frontend.tooling.export_choice_recipes import choice_recipes

    search = classes(
        '<c-n26.search-bar :live="True" model="query" />',
        "form",
        "div",
        "span",
        "label",
        "input",
        "button",
    )
    field = classes(
        '<c-ui.field label="Name" description_trailing="Help" for="recipe-field">Control</c-ui.field>',
        "div",
        "label",
        "span",
        "div",
    )
    toggle_field = classes(
        '<c-ui.field variant="toggle" label="Name" description_trailing="Help" for="recipe-field">Control</c-ui.field>',
        "div",
        "div",
        "div",
        "label",
        "span",
        "div",
        "div",
    )
    (
        toggle_root,
        toggle_row,
        toggle_text,
        toggle_label,
        toggle_label_text,
        toggle_control,
        toggle_description,
    ) = toggle_field
    if (
        toggle_root,
        toggle_label,
        toggle_label_text,
        toggle_description,
    ) != tuple(field):
        raise ValueError("Cotton toggle field no longer reuses the block field recipe")
    return {
        "dialog": dialog_recipe(),
        "flowProgress": flow_progress_recipe(),
        "paymentFigures": payment_figures_recipe(),
        "actionFacts": action_facts_recipe(),
        "choice": choice_recipes(Elements, class_name),
        "buttonGroup": classes("<c-n26.button-group />", "div")[0],
        "buttons": button_recipe(),
        "checkboxCard": checkbox_card_recipe(),
        "callout": callout_recipe(),
        "alert": alert_recipe(),
        "radioCards": radio_cards_recipe(),
        "radioOption": radio_option_recipe(),
        "groupedRadioOption": radio_option_recipe(grouped=True),
        "input": input_recipe(),
        "inputLarge": input_recipe("lg"),
        "textarea": classes("<c-ui.textarea />", "textarea")[0],
        "workflowPage": workflow_page_recipe(),
        "modelHeader": model_header_recipe(),
        "tabLinks": tab_links_recipe(),
        "modelPreview": model_preview_recipe(),
        "modelCard": model_card_recipe(),
        "spinner": {
            tone: classes(
                f'<c-ui.spinner size="xs" color="{tone}" />', "svg", "circle", "path"
            )
            for tone in ("ink", "current")
        },
        "gangFigures": gang_figures_recipe(),
        "panelTabs": panel_tabs_recipe(),
        "hireCatalogue": hire_catalogue_recipe(),
        "equipment": equipment_recipe(),
        "equipmentRail": equipment_rail_recipe(),
        "tally": tally_recipe(),
        "tooltip": tooltip_recipe(),
        "nameList": name_list_recipe(),
        "nativeSelect": native_select_recipe(),
        "nativeSelectSmall": native_select_recipe("sm"),
        "nativeSelectLarge": native_select_recipe("lg"),
        "nativeSelectMultiple": native_select_recipe(multiple=True),
        "nativeSelectMultipleSmall": native_select_recipe("sm", multiple=True),
        "nativeSelectMultipleLarge": native_select_recipe("lg", multiple=True),
        "field": {
            **dict(
                zip(
                    ("root", "label", "labelText", "description"),
                    field,
                    strict=True,
                )
            ),
            "toggleRow": toggle_row,
            "toggleText": toggle_text,
            "toggleControl": toggle_control,
            "error": classes('<c-ui.error message="Select a model." />', "div")[0],
        },
        "switch": switch_recipe(),
        "divider": classes("<c-n26.divider />", "div", "span", "span"),
        "formActions": classes("<c-n26.form-actions />", "div")[0],
        "ratingBaseline": classes(
            '<c-n26.rating-baseline rating="100" />', "div", "span", "span"
        ),
        "ratingReceipt": classes(
            "<c-n26.rating-receipt />", "dl", "div", "dt", "dd", "div", "dt", "dd"
        ),
        "card": classes('<c-ui.card padding="sm" />', "div")[0],
        "bevelledCard": classes(
            '<c-n26.bevelled-card><c-slot name="header">Heading</c-slot>Content</c-n26.bevelled-card>',
            "div",
            "div",
            "div",
        ),
        "cardWithHeader": classes(
            '<c-ui.card><c-slot name="header">Heading</c-slot>Content</c-ui.card>',
            "div",
            "div",
            "div",
        ),
        "flushCardWithHeader": classes(
            '<c-ui.card padding="none"><c-slot name="header">Heading</c-slot>Content</c-ui.card>',
            "div",
            "div",
            "div",
        ),
        "table": classes("<c-ui.table />", "div", "table"),
        "tableStatic": classes('<c-ui.table :hover="False" />', "div", "table"),
        "tableCompact": classes('<c-ui.table density="compact" />', "div", "table"),
        "sortableGroup": sortable_group_recipe(),
        "layout": {
            variant: classes(f'<c-n26.layout variant="{variant}" />', "div")[0]
            for variant in (
                "tight-stack",
                "compact-stack",
                "stack",
                "roomy-stack",
                "generous-stack",
                "spacious-stack",
                "page-stack",
                "inline",
                "inline-stretch",
                "inline-roomy",
                "split",
            )
        },
        "typography": {
            "heading": {
                variant: classes(
                    f'<c-n26.typography element="h2" variant="{variant}">Title</c-n26.typography>',
                    "h2",
                )[0]
                for variant in (
                    "section",
                    "compact",
                    "card",
                    "prominent",
                    "group",
                    "model",
                    "step",
                    "strong",
                    "emphasis",
                    "summary",
                    "supporting-label",
                    "hidden",
                )
            },
            "text": {
                variant: classes(
                    f'<c-n26.typography variant="{variant}">Copy</c-n26.typography>',
                    "p",
                )[0]
                for variant in (
                    "body",
                    "small",
                    "supporting",
                    "muted",
                    "caption",
                    "fine",
                    "compactLabel",
                    "emphasis",
                    "strong",
                    "eyebrow",
                    "figure",
                    "small-label",
                    "small-emphasis",
                    "supporting-label",
                    "compact",
                    "summary",
                    "prominent",
                    "section",
                    "caption-label",
                    "name",
                    "small-strong",
                    "fine-strong",
                    "inherit",
                    "error",
                    "small-error",
                )
            },
        },
        "link": classes('<c-n26.link href="/">Name</c-n26.link>', "a", "span"),
        "linkCurrent": classes(
            '<c-n26.link href="/" tone="current">Name</c-n26.link>', "a", "span"
        ),
        "linkMuted": classes(
            '<c-n26.link href="/" tone="muted">Name</c-n26.link>', "a", "span"
        ),
        "linkDanger": classes(
            '<c-n26.link href="/" tone="danger">Delete</c-n26.link>', "a", "span"
        ),
        "linkUnderline": {
            mode: classes(
                f'<c-n26.link href="/" underline="{mode}">Name</c-n26.link>', "span"
            )[0]
            for mode in ("hover", "always", "dashed", "none")
        },
        "explanationTrigger": classes(
            '<c-n26.link href="/" tone="current" underline="dashed">Rating</c-n26.link>',
            "a",
            "span",
        ),
        "badge": {
            color: classes(
                f'<c-ui.badge color="{color}" size="sm">{color}</c-ui.badge>', "span"
            )[0]
            for color in BADGE_COLOURS
        },
        "badgeLink": badge_link_recipe(),
        "navlistSidebar": navlist_sidebar_recipe(),
        "changelog": changelog_recipe(),
        "actionLinks": classes("<c-n26.action-links />", "div")[0],
        "actionBar": classes(
            '<c-n26.action-bar :surface="True"><c-slot name="trailing">Action</c-slot></c-n26.action-bar>',
            "div",
            "div",
        ),
        "actionBarPlain": classes(
            "<c-n26.action-bar>Control</c-n26.action-bar>", "div"
        )[0],
        "pagination": pagination_recipe(),
        "search": dict(
            zip(
                ("root", "group", "icon", "label", "input", "clear"),
                search,
                strict=True,
            )
        ),
        "filterMenu": filter_menu_recipe(),
        "actionMenu": action_menu_recipe(),
        "dropdownGroup": dropdown_group_recipe(),
        "siteNavTrigger": site_nav_trigger_recipe(),
        "countBadge": count_badge_recipe(),
        "quickSwitcher": quick_switcher_recipe(),
        "pickList": pick_list_recipe(),
        "tickList": tick_list_recipe(),
        "reactMark": react_mark_recipe(),
        # The platform's SVG tag allowlist, which UserLink checks again.
        "svgTags": svg_tags(),
        "svgProps": svg_props(),
        "rangeMenu": range_menu_recipe(),
        "userLink": user_link_recipe(),
        "colourPicker": colour_picker_recipe(),
        "colorSwatch": classes('<c-n26.color-swatch color="red" />', "span")[0],
        "toggle": toggle_recipe(),
        "popover": {
            "panel": classes(
                '<c-ui.popover panel_label="Help">Body</c-ui.popover>',
                "div",
                "div",
                "div",
                "div",
            )[3]
        },
        "icons": {
            name: [
                {"tag": tag, "attrs": attrs}
                for tag, attrs in Elements(str(resolve(name).body)).elements
            ]
            for name in (
                "plus",
                "search",
                "share-2",
                "x",
                "chevron-down",
                "chevron-right",
                "users",
                "user-round",
                "ellipsis-vertical",
                "ellipsis",
                "history",
                "grip-vertical",
                "eye",
                "eye-off",
                "info",
                "check",
                "check-check",
                "loader-circle",
                "circle-question-mark",
                "circle",
                "circle-check",
                "triangle-alert",
                "external-link",
                "sun",
                "moon",
                "monitor",
                "arrow-up",
                "arrow-down",
                "pin",
                "cog",
                "star",
                "map-pin",
                "menu",
                "circle-user",
                "arrow-right",
                "pencil",
                "copy",
                "image",
                "layers",
                "panel-left",
                "undo-2",
                "redo-2",
                "folder-open",
                "folder",
                "file-text",
                "lock",
                "flag",
                "circle-fading-arrow-up",
                "cat",
                "trash-2",
                "printer",
                "dices",
                "trophy",
                "layout-grid",
                "gallery-horizontal",
                "book-open",
                "chevron-left",
                "chevron-right",
                "rotate-cw",
                "circle-minus",
                "zoom-in",
                "zoom-out",
            )
        },
    }


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "gyrinx.settings")
    django.setup()
    target = Path(__file__).parents[1] / "generated" / "cotton.json"
    target.parent.mkdir(exist_ok=True)
    content = json.dumps(recipes(), indent=2) + "\n"
    if not target.exists() or target.read_text() != content:
        target.write_text(content)


if __name__ == "__main__":
    main()

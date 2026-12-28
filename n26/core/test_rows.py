"""Heading composition preserves independent values, addresses and display owners."""

import dataclasses

import pytest
from bs4 import BeautifulSoup
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler

from n26.core.printing import detail_groups
from n26.core.render import (
    AssetBoonEffect,
    AssetBoonLine,
    AssignableLine,
    CampaignAssetLine,
    CampaignBlock,
    ChoiceLine,
    CounterLine,
    GangSheet,
    GearGroup,
    ModelCard,
    Provenance,
    Statline,
    WeaponLine,
    hide_dismissed,
)
from n26.core.render_text import render_gang_sheet, render_model_card
from n26.core.rows import (
    Contribution,
    PartKind,
    RowPart,
    Separation,
    compose_rows,
    row_text,
)


def card_with(**kwargs):
    return ModelCard(name="Scout", rating=80, statline=Statline(), **kwargs)


def card_html(card, mode="edit"):
    return BeautifulSoup(
        Template(
            CottonCompiler().process(
                '<c-n26.model-card.body :card="card" mode="{{ mode }}" />'
            )
        ).render(Context({"card": card, "mode": mode})),
        "html.parser",
    )


class TestChoiceControls:
    def test_editable_detail_values_default_to_subtle_buttons(self):
        html = BeautifulSoup(
            Template(
                CottonCompiler().process(
                    '<c-n26.detail-list.row label="Type" value="Goliath" :editable="False" />'
                    '<c-n26.detail-list.row label="Variant" value="Choose" href="/choose/" />'
                )
            ).render(Context()),
            "html.parser",
        )
        fixed, editable = html.select("dd")
        assert fixed.get_text(strip=True) == "Goliath"
        assert not fixed.select("a, button")
        assert "bg-current/8" in editable.select_one('a[href="/choose/"]')["class"]

    def test_gang_choices_use_the_same_subtle_controls_as_fighter_cards(self):
        choices = [
            ChoiceLine("Archetype", "Brawler", href="/archetype/"),
            ChoiceLine("Variant", None, href="/variant/", dismiss_href="/dismiss/"),
            ChoiceLine("Allegiance", "Guild"),
        ]
        html = BeautifulSoup(
            Template(
                CottonCompiler().process('<c-n26.choice-slots :choices="choices" />')
            ).render(Context({"choices": choices})),
            "html.parser",
        )
        controls = html.select("a, button")
        assert [control.get_text(strip=True) for control in controls] == [
            "Brawler",
            "Choose",
            "",
        ]
        assert "Guild" in html.get_text()
        for control in controls:
            assert "bg-current/8" in control["class"]
            assert "n26-inline-choice" in control["class"]
        group = controls[1].find_parent(role="group")
        assert group is not None
        assert controls[2].find_parent(role="group") is group

    def test_no_comma_between_the_last_skill_and_a_choice_button(self):
        card = card_with(
            skills=[
                AssignableLine("Backstab"),
                AssignableLine(
                    "Inspiring", provenance=Provenance(source="Rank", computed=True)
                ),
            ],
            skill_choices=[ChoiceLine("Primary skill", None, href="/skills/")],
        )
        html = card_html(card)
        skill = html.select_one('[x-ref="trigger"]')
        assert skill.get_text(strip=True) == "Inspiring(From Rank)"
        assert skill.find_parent("dd").get_text(strip=True).count(",") == 1
        assert (
            html.find("a", href="/skills/").get_text(strip=True)
            == "Choose primary skill"
        )
        readonly = card_html(card, "readonly")
        assert (
            readonly.select_one('[x-ref="trigger"]').get_text(strip=True)
            == "Inspiring(From Rank)"
        )

    def test_an_open_choice_and_its_dismiss_share_one_group(self):
        card = card_with(
            skill_choices=[
                ChoiceLine(
                    "Primary skill",
                    None,
                    href="/skills/",
                    dismiss_href="/dismiss-skill/",
                    back="/back/",
                )
            ],
            choices=[
                ChoiceLine(
                    "Gang Legacy",
                    None,
                    href="/legacy/",
                    dismiss_href="/dismiss-legacy/",
                    back="/back/",
                ),
                ChoiceLine("Archetype", "Brawler", href="/archetype/", is_full=True),
            ],
        )
        html = card_html(card, "edit")
        skill = html.find("a", href="/skills/")
        legacy = html.find("a", href="/legacy/")
        held = html.find("a", href="/archetype/")
        assert skill.get_text(strip=True) == "Choose primary skill"
        group = skill.find_parent(attrs={"role": "group"})
        assert group.name == "span"
        dismiss = group.find("button")
        assert dismiss["aria-label"] == "Dismiss Primary skill"
        legacy_group = legacy.find_parent(attrs={"role": "group"})
        assert legacy_group.find("form", action="/dismiss-legacy/")
        assert "bg-current/8" in held["class"]
        assert "n26-inline-choice" in held["class"]
        assert held.find_parent(attrs={"role": "group"}) is None

    def test_a_held_injury_matches_the_add_button_beside_it(self):
        card = card_with(
            choices=[
                ChoiceLine(
                    "Lasting Injuries",
                    "Head Injury",
                    href="/injury/",
                    takes_several=True,
                    is_full=False,
                    dismiss_href="/dismiss/",
                    back="/back/",
                )
            ]
        )
        html = card_html(card, "edit")
        links = html.find_all("a", href="/injury/")
        injury = next(
            link for link in links if link.get_text(strip=True) == "Head Injury"
        )
        add = next(link for link in links if link.get_text(strip=True) == "Add")
        assert "n26-inline-choice" in injury["class"]
        assert "n26-inline-choice" in add["class"]
        assert injury.find_parent("dd") is add.find_parent("dd")


class TestHeadingComposition:
    def test_equal_headings_combine_without_discarding_duplicate_values_or_controls(
        self,
    ):
        choices = [
            ChoiceLine(
                "  Legendary   name ", "One Shot", key="battle", href="/battle/"
            ),
            ChoiceLine("legendary name", "One Shot", key="rank", href="/rank/"),
            ChoiceLine("LEGENDARY NAME", None, key="recruit", href="/recruit/"),
        ]
        card = card_with(choices=choices)
        row = next(row for row in card.detail_rows if row.label == "Legendary name")
        assert [part.value for part in row.parts] == choices
        assert [part.value.key for part in row.parts] == ["battle", "rank", "recruit"]
        assert [part.value.href for part in row.parts] == [
            "/battle/",
            "/rank/",
            "/recruit/",
        ]
        assert row_text(row) == "One Shot, One Shot, —"
        html = card_html(card)
        assert (
            len(
                [
                    dt
                    for dt in html.select("dt")
                    if dt.get_text(strip=True) == "Legendary name"
                ]
            )
            == 1
        )
        assert all(html.find("a", href=choice.href) for choice in choices)
        assert [(group.label, group.text) for group in detail_groups(card)] == [
            ("Legendary name", "One Shot, One Shot, —")
        ]
        assert "Legendary name: One Shot, One Shot, — (not chosen)" in "\n".join(
            render_model_card(card)
        )

    def test_arbitrary_choice_labels_join_ordinary_rows_and_keep_typed_members(self):
        counter = CounterLine(name="Rules", value=7)
        rule = AssignableLine(name="Fast")
        choice = ChoiceLine(" rules ", "Fearless", href="/choose/")
        card = card_with(counters=[counter], rules=[rule], choices=[choice])
        rows = [row for row in card.detail_rows if row.label == "Rules"]
        assert len(rows) == 1
        assert [part.kind for part in rows[0].parts] == [
            PartKind.COUNTER,
            PartKind.NAMES,
            PartKind.CHOICE,
        ]
        assert row_text(rows[0]) == "7, Fast, Fearless"
        html = card_html(card)
        assert (
            len([dt for dt in html.select("dt") if dt.get_text(strip=True) == "Rules"])
            == 1
        )
        assert "Fast" in html.get_text()
        assert html.find("a", href="/choose/")

    def test_headings_do_not_use_fuzzy_plural_matching(self):
        card = card_with(
            choices=[ChoiceLine("Name", "Ash"), ChoiceLine("Names", "Birch")]
        )
        assert [row.label for row in card.detail_rows][-2:] == ["Name", "Names"]

    def test_projection_reads_linking_and_dismissal_each_time(self):
        first = ChoiceLine("Legacy", None, key="first")
        second = ChoiceLine("Legacy", None, key="second")
        card = card_with(choices=[first, second])
        assert len(card.detail_rows[-1].parts) == 2
        first.href = "/first/"
        second.href = "/second/"
        second.dismiss_href = "/dismiss-second/"
        html = card_html(card)
        assert html.find("form", action="/dismiss-second/")
        assert hide_dismissed({"first"}, card) == 1
        row = card.detail_rows[-1]
        assert [part.value for part in row.parts] == [second]
        assert card_html(card).find("a", href="/second/")
        assert not card_html(card).find("a", href="/first/")

    def test_equal_counters_are_not_added_together(self):
        card = card_with(
            counters=[
                CounterLine(
                    name="Marks",
                    value=2,
                    tallied=2,
                    href="/marks/first/",
                    assignment_id="first",
                ),
                CounterLine(
                    name="Marks",
                    value=3,
                    tallied=3,
                    href="/marks/second/",
                    assignment_id="second",
                ),
            ]
        )
        assert row_text(card.detail_rows[0]) == "2, 3"
        html = card_html(card)
        assert html.find("form", action="/marks/first/")
        assert html.find("form", action="/marks/second/")

    def test_an_explicit_separation_requires_both_key_and_reason(self):
        for key, reason in [("", "Different meaning"), ("scope", " ")]:
            with pytest.raises(ValueError, match="key and a reason"):
                Separation(key, reason)
        part = RowPart(PartKind.CHOICE, ChoiceLine("Legacy", "Ash"))
        exception = Separation(
            "separate-meaning", "This heading describes a different rule."
        )
        rows = compose_rows(
            [
                Contribution("model", "Legacy", part),
                Contribution("model", "Legacy", part, exception),
                Contribution("other-model", "Legacy", part),
            ]
        )
        assert len(rows) == 3
        assert rows[1].separation == exception

    def test_unknown_part_kinds_fail_instead_of_silently_splitting_or_disappearing(
        self,
    ):
        with pytest.raises(ValueError, match="Unsupported row part"):
            RowPart("future-kind", object())


class TestOwnersAndSurfaces:
    def test_two_identically_named_items_keep_their_own_choices_and_controls(self):
        kit = [
            AssignableLine(
                name="Rig",
                id=str(index),
                choices=[
                    ChoiceLine("Colour", "Red", href=f"/colour/{index}/"),
                    ChoiceLine("Colour", "Blue", href=f"/other-colour/{index}/"),
                ],
            )
            for index in range(2)
        ]
        card = card_with(equipment=kit, choices=[ChoiceLine("Colour", "Green")])
        assert kit[0].other_choice_rows[0].owner != kit[1].other_choice_rows[0].owner
        assert all(len(item.other_choice_rows[0].parts) == 2 for item in kit)
        html = card_html(card)
        assert all(html.find("a", href=f"/colour/{index}/") for index in range(2))
        assert all(html.find("a", href=f"/other-colour/{index}/") for index in range(2))
        gear = next(dt for dt in html.select("dt") if dt.get_text(strip=True) == "Gear")
        assert "Rig" in gear.find_next_sibling("dd").get_text()
        assert [(group.label, group.text) for group in detail_groups(card)] == [
            ("Gear", "Rig, Rig"),
            ("Colour", "Green"),
            ("Rig — Colour", "Red, Blue"),
            ("Rig — Colour", "Red, Blue"),
        ]

    def test_weapons_group_their_own_questions_on_screen_and_paper(self):
        card = card_with(
            weapons=[
                WeaponLine(
                    name="Launcher",
                    base_rating=0,
                    id=str(index),
                    choices=[
                        ChoiceLine("Colour", "Red", href=f"/red/{index}/"),
                        ChoiceLine("Colour", "Blue", href=f"/blue/{index}/"),
                    ],
                )
                for index in range(2)
            ]
        )
        html = card_html(card)
        assert all(html.find("a", href=f"/red/{index}/") for index in range(2))
        assert all(html.find("a", href=f"/blue/{index}/") for index in range(2))
        assert html.get_text().count("Colour:") == 2
        printed = Template(
            CottonCompiler().process('<c-n26.print.weapons :card="card" />')
        ).render(Context({"card": card}))
        assert printed.count("Colour:") == 2
        assert printed.count("Red, Blue") == 2

    def test_gang_rules_and_dynamic_choices_share_the_same_composer(self):
        sheet = GangSheet(
            name="Gang",
            gang_type="House",
            rating=0,
            credits=0,
            wealth=0,
            rules=[AssignableLine("Stubborn")],
            choices=[ChoiceLine("Rules", "Tough")],
        )
        assert [(row.label, row_text(row)) for row in sheet.detail_rows] == [
            ("Rules", "Stubborn, Tough")
        ]
        assert "Rules: Stubborn, Tough" in render_gang_sheet(sheet)

    def test_choice_only_detail_lists_combine_and_keep_restore_controls(self):
        choices = [
            ChoiceLine("Legacy", "Ash", href="/ash/"),
            ChoiceLine(
                "Legacy", None, dismissed=True, restore_href="/restore/", back="/back/"
            ),
        ]
        html = BeautifulSoup(
            Template(
                CottonCompiler().process('<c-n26.choice-slots :choices="choices" />')
            ).render(Context({"choices": choices})),
            "html.parser",
        )
        assert len(html.select("dt")) == 1
        assert html.find("a", href="/ash/")
        assert html.find("form", action="/restore/")

    @pytest.mark.parametrize("row,bucket", list(ModelCard.QUESTION_BUCKETS.items()))
    def test_readonly_named_rows_hide_prompts_before_separators_and_keep_empty_placeholders(
        self, row, bucket
    ):
        questions = [
            ChoiceLine("Primary choice", None),
            ChoiceLine("Other choice", None),
        ]
        card = card_with(**{row: [AssignableLine("Known ability")], bucket: questions})
        label = next(
            field.metadata["row_label"]
            for field in dataclasses.fields(ModelCard)
            if field.name == row
        )
        html = card_html(card, "readonly")
        heading = next(
            dt for dt in html.select("dt") if dt.get_text(strip=True) == label
        )
        assert (
            heading.find_next_sibling("dd").get_text(" ", strip=True) == "Known ability"
        )
        setattr(card, row, [])
        html = card_html(card, "readonly")
        heading = next(
            dt for dt in html.select("dt") if dt.get_text(strip=True) == label
        )
        assert heading.find_next_sibling("dd").get_text(" ", strip=True) == "—"
        assert not html.select("a, form, button")
        assert getattr(card, bucket) == questions

    @pytest.mark.parametrize("prominent", [False, True])
    def test_boon_choices_group_within_each_copy_and_keep_each_control_and_effect(
        self, prominent
    ):
        choices = [
            ChoiceLine(
                "Legacy",
                name,
                href=f"/choose/{key}/{index}/",
                asset_key=key,
                asset_name="Depot",
            )
            for key in ("holding:1", "holding:2")
            for index, name in enumerate(("Red", "Blue"))
        ]
        campaign = CampaignBlock(
            "Campaign",
            "campaign",
            choices=choices,
            boon_assets=[
                AssetBoonLine(key, "Depot", effects=(AssetBoonEffect("Reputation", 3),))
                for key in ("holding:1", "holding:2")
            ],
        )
        boons = campaign.boons
        assert all(
            len(boon.detail_rows) == 1 and len(boon.detail_rows[0].parts) == 2
            for boon in boons
        )
        assert boons[0].detail_rows[0].owner != boons[1].detail_rows[0].owner
        html = BeautifulSoup(
            Template('{% include "n26/includes/asset_boons.html" %}').render(
                Context({"boons": boons, "prominent_choices": prominent})
            ),
            "html.parser",
        )
        assert len(html.select("dt")) == 2
        assert html.get_text().count("Reputation") == 2
        assert all(html.find("a", href=choice.href) for choice in choices)
        assert len(campaign.owned_choice_rows) == 2
        assert all(group.text == "Red, Blue" for group in detail_groups(campaign))

    def test_readonly_has_one_heading_and_no_choice_or_dismissal_controls(self):
        card = card_with(
            choices=[ChoiceLine("Legacy", "Ash"), ChoiceLine("Legacy", None)]
        )
        html = card_html(card, "readonly")
        assert (
            len([dt for dt in html.select("dt") if dt.get_text(strip=True) == "Legacy"])
            == 1
        )
        assert "Ash" in html.get_text()
        assert not html.select("a, form, button")

    def test_campaign_rows_share_headings_without_losing_dialog_or_counter_controls(
        self,
    ):
        campaign = CampaignBlock(
            name="Campaign",
            campaign_id="campaign",
            assets_href="/assets/",
            choices=[
                ChoiceLine(
                    "Standing",
                    "Outlaw",
                    href="/standing/",
                    dismiss_href="/dismiss/",
                    back="/gang/",
                )
            ],
            counters=[
                CounterLine(
                    name=" standing ",
                    value=7,
                    tallied=7,
                    href="/counter/",
                    assignment_id="counter",
                )
            ],
            lines=[
                CampaignAssetLine("Standing", "Cooperative"),
                CampaignAssetLine(
                    "Territory",
                    "Depot",
                    type_plural="Standing",
                    asset_type_id="territory",
                    campaign_asset_id="holding",
                ),
            ],
        )
        (row,) = campaign.detail_rows
        assert row.label == "Standing"
        assert row_text(row) == "Outlaw, 7, Cooperative, Depot"
        html = BeautifulSoup(
            Template(
                CottonCompiler().process(
                    '<c-n26.campaign-block :campaign="campaign" />'
                )
            ).render(Context({"campaign": campaign})),
            "html.parser",
        )
        assert len(html.select("dt")) == 1
        assert html.find("a", href="/standing/")["hx-get"] == "/standing/"
        assert html.find("form", action="/counter/")
        assert html.find("form", action="/dismiss/")
        assert html.find(id="n26-counter-counter")
        assert html.find("a", href="/assets/")
        assert [(group.label, group.text) for group in detail_groups(campaign)] == [
            ("Standing", "Outlaw, 7, Cooperative, Depot")
        ]
        sheet = GangSheet("Gang", "House", 0, 0, 0, campaign=campaign)
        assert (
            "Standing:\n    - Outlaw\n    - 7\n    - Cooperative\n    - Depot"
            in render_gang_sheet(sheet)
        )

    def test_a_campaign_xp_counter_stays_visible_without_a_model_statline(self):
        campaign = CampaignBlock(
            "Campaign", "campaign", counters=[CounterLine("XP", 3, is_xp=True)]
        )
        assert [(group.label, group.text) for group in detail_groups(campaign)] == [
            ("XP", "3")
        ]

    def test_asset_owned_campaign_choices_keep_their_exact_copy_as_owner(self):
        campaign = CampaignBlock(
            "Campaign",
            "campaign",
            choices=[
                ChoiceLine(
                    "Legacy", "Red", asset_key="holding:1", asset_name="Old Ruins"
                ),
                ChoiceLine(
                    "Legacy", "Blue", asset_key="holding:2", asset_name="Old Ruins"
                ),
                ChoiceLine(
                    "Legacy", "Green", asset_key="holding:1", asset_name="Old Ruins"
                ),
            ],
        )
        assert campaign.detail_rows == []
        rows = campaign.owned_choice_rows
        assert len(rows) == 2
        assert rows[0].owner != rows[1].owner
        assert [row_text(row) for row in rows] == ["Red, Green", "Blue"]
        assert [group.text for group in detail_groups(campaign)] == [
            "Red, Green",
            "Blue",
        ]

    def test_an_asset_choice_without_its_owner_fails_instead_of_splitting_by_source(
        self,
    ):
        campaign = CampaignBlock(
            "Campaign",
            "campaign",
            choices=[ChoiceLine("Legacy", "Red", holding_name="Old Ruins")],
        )
        with pytest.raises(ValueError, match="asset_key"):
            _ = campaign.owned_choice_rows

    @pytest.mark.parametrize("kind", list(PartKind))
    def test_every_part_kind_has_html_print_and_text_support(self, kind):
        if kind in (PartKind.ASSET, PartKind.ASSET_GROUP):
            source = CampaignBlock(
                "Campaign",
                "campaign",
                lines=[
                    CampaignAssetLine(
                        "Sites",
                        "Sentinel",
                        type_plural="Sites" if kind == PartKind.ASSET_GROUP else "",
                        asset_type_id="sites",
                    )
                ],
            )
            html = Template(
                CottonCompiler().process(
                    '<c-n26.campaign-block :campaign="campaign" />'
                )
            ).render(Context({"campaign": source}))
            text = render_gang_sheet(
                GangSheet("Gang", "House", 0, 0, 0, campaign=source)
            )
        else:
            source = card_with(
                **{
                    PartKind.NAMES: {"rules": [AssignableLine("Sentinel")]},
                    PartKind.GEAR: {
                        "gear_groups": [GearGroup("Kit", [AssignableLine("Sentinel")])]
                    },
                    PartKind.COUNTER: {
                        "counters": [CounterLine(name="Sentinel", value=7)]
                    },
                    PartKind.CHOICE: {"choices": [ChoiceLine("Legacy", "Sentinel")]},
                }[kind]
            )
            html = str(card_html(source))
            text = "\n".join(render_model_card(source))
        expected = "7" if kind == PartKind.COUNTER else "Sentinel"
        assert expected in html
        assert any(expected in group.text for group in detail_groups(source))
        assert expected in text

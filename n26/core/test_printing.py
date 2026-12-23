"""Printed card columns balance estimated group heights without changing reading
order or allocating empty columns.
"""

from dataclasses import dataclass

from django.template.loader import render_to_string

from n26.core.printing import balance_columns, detail_groups, estimate_lines
from n26.core.render import AssignableLine, ChoiceLine, EffectLine, ModelCard, Statline


@dataclass(frozen=True)
class Group:
    label: str
    lines: int

    @property
    def height(self) -> int:
        return self.lines


def labels(columns):
    return [[group.label for group in column] for column in columns]


def test_line_estimates_wrap_the_value_and_count_the_label():
    """A blank still takes a row, a long value wraps, and a label is one line per word."""
    assert estimate_lines("Spring Up", 30) == 1
    assert estimate_lines("x" * 61, 30) == 3
    assert estimate_lines("", 30) == 1
    assert estimate_lines("Ash", 30, label="Legendary Names") == 2


def test_cuts_keep_reading_order_and_a_tie_fills_the_first_column():
    """Contiguous cuts only. On an equal tallest column, the later cut wins."""
    assert labels(
        balance_columns([Group("a", 3), Group("b", 1), Group("c", 1), Group("d", 3)])
    ) == [["a", "b"], ["c", "d"]]
    assert [
        group.label
        for column in balance_columns([Group("a", 9), Group("b", 1), Group("c", 1)])
        for group in column
    ] == ["a", "b", "c"]
    # [1, 1, 1] has two splits of tallest 2. The later cut fills the first column.
    assert labels(balance_columns([Group("a", 1), Group("b", 1), Group("c", 1)])) == [
        ["a", "b"],
        ["c"],
    ]
    assert labels(
        balance_columns([Group("a", 20), Group("b", 3), Group("c", 3), Group("d", 3)])
    ) == [["a"], ["b", "c", "d"]]
    assert labels(balance_columns([Group(letter, 2) for letter in "abcdef"], 3)) == [
        ["a", "b"],
        ["c", "d"],
        ["e", "f"],
    ]


def test_short_lists_do_not_invent_empty_columns():
    assert balance_columns([]) == []
    assert labels(balance_columns([Group("a", 5)])) == [["a"]]
    assert labels(balance_columns([Group("a", 1), Group("b", 1)], 1)) == [["a", "b"]]
    assert labels(balance_columns([Group("a", 1), Group("b", 1)], 3)) == [
        ["a"],
        ["b"],
    ]
    assert labels(balance_columns([Group("a", 40), Group("b", 1)])) == [["a"], ["b"]]


def card_with(*choices):
    return ModelCard(
        name="Ozostium",
        rating=430,
        statline=Statline(),
        choices=list(choices),
    )


class TestDetailGroups:
    """Printed detail groups show current content without interactive picker prompts."""

    def test_an_open_skill_prompt_leaves_the_learned_skill_on_its_own(self):
        card = card_with()
        card.skills = [AssignableLine("True Grit")]
        card.skill_choices = [ChoiceLine("Primary skill", None)]
        (group,) = detail_groups(card)
        assert group.text == "True Grit"
        assert (
            render_to_string(
                "n26/includes/print_row_parts.html", {"group": group}
            ).strip()
            == "True Grit"
        )

    def test_printed_values_share_a_comma_with_no_space_before_it(self):
        card = card_with(ChoiceLine("Name", "One Shot"), ChoiceLine("Name", "Ace"))
        (group,) = detail_groups(card)
        html = render_to_string("n26/includes/print_row_parts.html", {"group": group})
        assert " ".join(html.split()) == "One Shot, Ace"

    def test_a_partial_several_pick_prints_what_it_holds(self):
        """Print existing picks without the on-screen Add prompt, which cannot be
        used on paper.
        """
        card = card_with(
            ChoiceLine(
                kind_label="Lasting Injuries",
                chosen="Head Injury",
                takes_several=True,
                is_full=False,
            )
        )
        groups = detail_groups(card)
        assert [(group.label, group.text) for group in groups] == [
            ("Lasting Injuries", "Head Injury")
        ]

    def test_an_unresolved_choice_prints_as_a_blank(self):
        """An unresolved choice leaves a write-in blank on paper."""
        card = card_with(ChoiceLine(kind_label="Archetype", chosen=None))
        groups = detail_groups(card)
        assert [(group.label, group.text) for group in groups] == [("Archetype", "—")]

    def test_an_item_tier_prints_beside_its_name_without_a_separate_group(self):
        card = card_with()
        card.equipment = [
            AssignableLine(
                name="Hunting rig",
                choices=[
                    ChoiceLine(
                        kind_label="Augmentation",
                        chosen="Tier 2",
                        is_tier_ladder=True,
                    ),
                    ChoiceLine(kind_label="Colour", chosen=None),
                ],
            )
        ]

        assert [(group.label, group.text) for group in detail_groups(card)] == [
            ("Gear", "Hunting rig (Tier 2)"),
            ("Hunting rig — Colour", "—"),
        ]

    def test_an_empty_item_tier_adds_no_printed_group(self):
        card = card_with()
        card.equipment = [
            AssignableLine(
                name="Hunting rig",
                choices=[
                    ChoiceLine(
                        kind_label="Augmentation",
                        chosen=None,
                        is_tier_ladder=True,
                    )
                ],
            )
        ]

        assert [(group.label, group.text) for group in detail_groups(card)] == [
            ("Gear", "Hunting rig")
        ]

    def test_stored_effect_prose_is_not_printed(self):
        """Print the resulting state in its dedicated location rather than the stored
        operation description.
        """
        card = card_with()
        card.effects = [EffectLine("marks the model In Recovery", happened=True)]

        assert detail_groups(card) == []

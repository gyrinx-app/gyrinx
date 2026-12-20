"""Verify editing skills and powers through the model page. Both tab modes can reach the
whole library; placements organise display without restricting selection.

Save selections atomically, preserve granted skills, and resolve a starting-skill choice
only when a selected skill matches its offer. Selection changes no credits or rating.
"""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.card import build_card, build_modifier_index
from n26.core.effects import compute
from n26.core.models import Assignment, LedgerEntry
from n26.core.reconcile import assert_reconciled
from n26.core.render import build_model_card
from n26.core.views.edit import ALL_SETS, OWN_SETS
from n26.library.models import Power, Skill
from n26.tests.sandbox.actions import (
    adds,
    assign,
    choose,
    create_category,
    create_collection,
    create_power,
    create_skill,
    create_subtype,
    found_gang,
    hire_with_option,
    modifier,
    offers_choice,
    places,
    section_of,
    select,
    targets_model,
)
from n26.tests.test_react_helpers import fighter_edit_props

pytestmark = pytest.mark.django_db


# --- The content library ---------------------------------------------------


@pytest.fixture
def sets(db):
    return {
        "agility": create_category("Skills", "Agility", position=0),
        "brawn": create_category("Skills", "Brawn", position=1),
        "savant": create_category("Skills", "Savant", position=3),
        "powers": create_category("Wyrd Powers", "Wyrd Powers", position=10),
    }


@pytest.fixture
def library(sets):
    skills = {}
    for set_key, names in [
        ("agility", ["Catfall", "Dodge"]),
        ("brawn", ["Bull Charge"]),
        ("savant", ["Connected"]),
    ]:
        for number, name in enumerate(names, start=1):
            skills[name] = create_skill(name, category=sets[set_key], position=number)
    powers = {
        "Terrify": create_power(
            "Terrify", "Double", category=sets["powers"], position=1
        )
    }
    return {"skills": skills, "powers": powers}


@pytest.fixture
def catalogue(library):
    """Sweep all skills and powers into one collection."""
    return create_collection("Skills & Powers", contains=[Skill, Power])


@pytest.fixture
def tiers(catalogue):
    return {
        "primary": section_of(catalogue, "Primary", 0),
        "secondary": section_of(catalogue, "Secondary", 1),
        "other": section_of(catalogue, "Other", 9, is_default=True),
    }


@pytest.fixture
def gang_sister(make_profile, sets, tiers):
    """Place Agility in Primary and Savant in Secondary, leaving Brawn and powers unplaced."""
    profile = make_profile("Escher Gang Sister", price=55)
    for category, tier in [
        (sets["agility"], tiers["primary"]),
        (sets["savant"], tiers["secondary"]),
    ]:
        modifier(
            f"Gang Sister: {category.name} under {tier.name}",
            targets_model(),
            places(category, tier),
            carried_by=profile,
        )
    return profile


@pytest.fixture
def gridless(make_profile):
    """Profile with no skill placements."""
    return make_profile("Sump Scavenger", price=30)


@pytest.fixture
def player(db):
    return User.objects.create_user("tom")


@pytest.fixture
def gang(gang_type, player):
    return found_gang("The Bad Girls", gang_type, owner=player, budget=1000)


@pytest.fixture
def yolanda(gang, gang_sister, catalogue, tiers):
    return hire_with_option(gang, gang_sister, "Yolanda")


@pytest.fixture
def wyrd(sets, tiers):
    """Subtype placing Wyrd Powers in the Primary tier."""
    subtype = create_subtype("Wyrd")
    modifier(
        "A Wyrd's powers are Primary",
        targets_model(),
        places(sets["powers"], tiers["primary"]),
        carried_by=subtype,
    )
    return subtype


# --- Reading the page ------------------------------------------------------


def edit_url(miniature):
    return reverse("n26-edit-fighter", args=[miniature.pk])


def key_of(thing):
    return f"{thing._meta.label_lower}:{thing.pk}"


def skill_control(response, thing):
    """Find the display option by its submitted content key."""
    skills = fighter_edit_props(response)["skills"]
    return next(
        option
        for group in skills["groups"]
        for option in group["options"]
        if option["key"] == key_of(thing)
    )


def at_tab(miniature, tab=""):
    return edit_url(miniature) + (f"?skills={tab}" if tab else "")


def offer_on(client, miniature, tab=""):
    """Read the skills listing selected by the tab URL."""
    return client.get(at_tab(miniature, tab)).context["skills"]


def more_on(client, miniature, tab=""):
    """Read options available through the listing's add panel."""
    return client.get(at_tab(miniature, tab)).context["skills_more"]


def named(offer):
    return {option.name for group in offer.groups for option in group.options}


def post_skills(client, miniature, *ticked, follow=False, tab=""):
    """Submit the skills action and checked content keys. Unticked or disabled checkboxes
    submit no value.
    """
    sent = {"act": "skills", "skills": [key_of(thing) for thing in ticked]}
    if tab:
        sent["tab"] = tab
    return client.post(edit_url(miniature), sent, follow=follow)


def card_for(miniature):
    card = build_card(miniature, with_statlines=True)
    index = build_modifier_index([node.assignable for node in card.all_nodes()])
    return build_model_card(miniature, card=card, computed=compute(card, index))


def held_by(miniature):
    card = card_for(miniature)
    return [line.name for line in (*card.skills, *card.powers)]


# --- What is on it ---------------------------------------------------------


class TestWhatTheSquareShows:
    """Build the placed and already-held skill groups for the model."""

    def test_it_lists_the_sets_their_grid_reaches(
        self, client, player, yolanda, library
    ):
        client.force_login(player)
        offer = offer_on(client, yolanda)

        assert [group.name for group in offer.groups] == ["Agility", "Savant"]
        assert "Catfall" in named(offer)  # Agility is Primary for her
        assert "Connected" in named(offer)  # Savant is Secondary

    def test_each_set_says_which_tier_it_is(self, client, player, yolanda, library):

        client.force_login(player)
        offer = offer_on(client, yolanda)

        assert [(group.name, group.caption) for group in offer.groups] == [
            ("Agility", "Primary"),
            ("Savant", "Secondary"),
        ]

    def test_the_tier_the_unplaced_fall_into_stays_off_it(
        self, client, player, yolanda, library
    ):
        """Keep the collection's fallback tier outside the placed-set listing."""
        client.force_login(player)
        offer = offer_on(client, yolanda)

        assert [group.caption for group in offer.groups] == ["Primary", "Secondary"]
        assert "Bull Charge" not in named(offer)

    def test_a_placed_family_of_powers_ticks_like_a_skill_set(
        self, client, player, gang, gang_sister, wyrd, library
    ):
        """Use the same placement rules for powers and skills."""
        thalia = hire_with_option(gang, gang_sister, "Thalia")
        assign(wyrd, miniature=thalia)
        client.force_login(player)
        offer = offer_on(client, thalia)

        assert "Wyrd Powers" in [group.name for group in offer.groups]
        assert "Terrify (Double)" in named(offer)

    def test_powers_nobody_placed_are_not_on_it(self, client, player, yolanda, library):
        client.force_login(player)
        assert "Terrify (Double)" not in named(offer_on(client, yolanda))

    def test_what_she_already_knows_arrives_ticked(
        self, client, player, yolanda, library
    ):
        select(yolanda, library["skills"]["Catfall"])
        client.force_login(player)
        page = client.get(edit_url(yolanda))
        assert skill_control(page, library["skills"]["Catfall"])["picked"]
        assert not skill_control(page, library["skills"]["Dodge"])["picked"]

    def test_a_model_no_placement_names_is_asked_about_every_set(
        self, client, player, gang, gridless, catalogue, library
    ):
        """Default gridless models to the full library rather than restricting their
        available selections.
        """
        nobody = hire_with_option(gang, gridless, "Nobody")
        client.force_login(player)
        response = client.get(edit_url(nobody))

        assert response.context["skills_tab"] == ALL_SETS
        assert "Bull Charge" in named(response.context["skills"])
        assert "Save skills" in response.content.decode()

    def test_their_own_listing_says_when_no_set_is_theirs(
        self, client, player, gang, gridless, catalogue, library
    ):
        """Preserve an explicitly requested empty listing and explain its state."""
        nobody = hire_with_option(gang, gridless, "Nobody")
        client.force_login(player)
        page = fighter_edit_props(client.get(at_tab(nobody, OWN_SETS)))
        assert page["skills"]["empty"]
        assert page["skills"]["addable"]

    def test_a_granted_skill_is_drawn_ticked_and_fixed(
        self, client, player, yolanda, sets, library
    ):
        """Computed grants cannot be removed through this form, so render them checked and
        disabled with their source.
        """
        keen = create_subtype("Keen-eyed")
        modifier(
            "Keen-eyed knows how to fall",
            targets_model(),
            adds(library["skills"]["Catfall"]),
            carried_by=keen,
        )
        assign(keen, miniature=yolanda)
        client.force_login(player)
        drawn = skill_control(
            client.get(edit_url(yolanda)), library["skills"]["Catfall"]
        )
        assert drawn["picked"]
        assert drawn["grantedBy"] == "Keen-eyed"

    def test_a_granted_skill_keeps_its_explanation_beside_ordinary_skills(
        self, client, player, yolanda, library
    ):
        keen = create_subtype("Keen-eyed")
        modifier(
            "Keen-eyed knows how to fall",
            targets_model(),
            adds(library["skills"]["Catfall"]),
            carried_by=keen,
        )
        assign(keen, miniature=yolanda)
        select(yolanda, library["skills"]["Connected"])
        select(yolanda, library["skills"]["Dodge"])
        client.force_login(player)
        card = fighter_edit_props(client.get(edit_url(yolanda)))["card"]
        skills = next(row for row in card["details"] if row["label"] == "Skills")
        lines = [line for part in skills["parts"] for line in part.get("lines", [])]
        by_name = {line["text"]: line["explanation"] for line in lines}
        assert "Keen-eyed" in by_name["Catfall"]
        assert {"Dodge", "Connected"} <= by_name.keys()

    def test_a_restricted_skill_keeps_its_place_with_a_note(
        self, client, player, yolanda, library
    ):
        """Inform rather than police. Display a restriction note while keeping the skill
        available.
        """
        from n26.tests.sandbox.actions import restrict_use

        restrict_use(library["skills"]["Catfall"], create_subtype("Walker"))
        client.force_login(player)
        offer = offer_on(client, yolanda)

        catfall = next(
            option
            for group in offer.groups
            for option in group.options
            if option.name == "Catfall"
        )
        assert "only" in catfall.detail

    def test_somebody_elses_model_has_no_page(self, client, yolanda, catalogue):
        client.force_login(User.objects.create_user("stranger"))
        assert client.get(edit_url(yolanda)).status_code == 404


# --- The sets that are not theirs ------------------------------------------


class TestTheRestOfTheLibrary:
    """Reach unplaced sets through either the complete listing or the add panel."""

    def test_the_other_tab_lists_the_sets_nobody_placed(
        self, client, player, yolanda, library
    ):

        client.force_login(player)

        assert "Bull Charge" not in named(offer_on(client, yolanda, OWN_SETS))
        assert "Bull Charge" in named(offer_on(client, yolanda, ALL_SETS))

    def test_the_other_tab_keeps_the_sets_that_are_theirs(
        self, client, player, yolanda, library
    ):
        """The full listing includes placed sets as well as unplaced ones."""
        client.force_login(player)
        offer = offer_on(client, yolanda, ALL_SETS)

        assert {"Catfall", "Connected", "Bull Charge"} <= named(offer)

    def test_each_set_says_its_tier_on_the_wider_listing(
        self, client, player, yolanda, sets, tiers, library
    ):
        """Identify unplaced sets by the collection's fallback tier alongside the model's
        placed tiers.
        """
        client.force_login(player)
        tier = {
            group.name: group.caption
            for group in offer_on(client, yolanda, ALL_SETS).groups
        }

        assert tier["Agility"] == "Primary"
        assert tier["Savant"] == "Secondary"
        assert tier["Brawn"] == "Other"

    def test_the_panel_searches_what_their_own_listing_leaves_out(
        self, client, player, yolanda, library
    ):

        client.force_login(player)
        offered = {option.name for option in more_on(client, yolanda, OWN_SETS)}

        assert "Bull Charge" in offered
        assert "Catfall" not in offered

    def test_the_wider_listing_needs_no_panel(self, client, player, yolanda, library):
        """The complete listing already displays every option."""
        client.force_login(player)

        assert more_on(client, yolanda, ALL_SETS) == []

    def test_a_skill_from_another_set_can_be_selected(
        self, client, player, gang, yolanda, library
    ):

        client.force_login(player)
        post_skills(client, yolanda, library["skills"]["Bull Charge"], tab=ALL_SETS)

        assert held_by(yolanda) == ["Bull Charge"]
        assert_reconciled(gang)

    def test_a_skill_from_another_set_can_be_cleared_again(
        self, client, player, gang, yolanda, library
    ):

        select(yolanda, library["skills"]["Bull Charge"])
        client.force_login(player)
        post_skills(client, yolanda, tab=ALL_SETS)

        assert held_by(yolanda) == []
        assert_reconciled(gang)

    def test_a_set_they_hold_something_in_is_drawn_among_their_own(
        self, client, player, yolanda, library
    ):
        """Include held unplaced skills in the own-sets view so they remain visible for
        removal.
        """
        select(yolanda, library["skills"]["Bull Charge"])
        client.force_login(player)
        offer = offer_on(client, yolanda, OWN_SETS)

        assert "Brawn" in [group.name for group in offer.groups]
        assert "Bull Charge" in named(offer)

    def test_a_held_set_is_not_offered_twice(self, client, player, yolanda, library):
        """Remove already displayed sets from the add panel."""
        select(yolanda, library["skills"]["Bull Charge"])
        client.force_login(player)
        offered = {option.name for option in more_on(client, yolanda, OWN_SETS)}

        assert "Bull Charge" not in offered
        assert "Terrify (Double)" in offered

    def test_a_save_comes_back_to_the_tab_it_was_made_from(
        self, client, player, yolanda, library
    ):
        client.force_login(player)
        response = post_skills(
            client, yolanda, library["skills"]["Bull Charge"], tab=ALL_SETS
        )

        assert response.status_code == 302
        assert response["Location"] == at_tab(yolanda, ALL_SETS)

    def test_a_subtype_in_a_collection_is_not_on_the_listing(
        self, client, player, gang, yolanda, sets, tiers, catalogue, library
    ):
        """Restrict this form to skills and powers even when the collection includes
        subtypes. Subtype edits use a separate operation and must not be cleared by this
        save.
        """
        from n26.library.authoring import add_entry

        badge = create_subtype("Hardened")
        add_entry(catalogue, badge)
        assign(badge, miniature=yolanda)
        client.force_login(player)

        assert "Hardened" not in named(offer_on(client, yolanda, ALL_SETS))

        post_skills(client, yolanda, tab=ALL_SETS)

        assert "Hardened" in [line.name for line in card_for(yolanda).subtypes]
        assert_reconciled(gang)

    def test_a_stranger_cannot_reach_the_wider_listing_either(
        self, client, yolanda, library
    ):
        client.force_login(User.objects.create_user("interloper"))
        assert client.get(at_tab(yolanda, ALL_SETS)).status_code == 404


class TestSkillsPencil:
    """The card opens the same checkbox editor as the Edit page."""

    @pytest.mark.parametrize("tab", ["", OWN_SETS, ALL_SETS])
    def test_the_pencil_can_clear_one_skill_without_removing_another(
        self, client, player, gang, yolanda, library, tab
    ):
        catfall = library["skills"]["Catfall"]
        connected = library["skills"]["Connected"]
        select(yolanda, catfall)
        select(yolanda, connected)
        client.force_login(player)
        card = fighter_edit_props(client.get(at_tab(yolanda, tab)))["card"]
        row = next(row for row in card["details"] if row["label"] == "Skills")
        href = row["editHref"]
        assert href == at_tab(yolanda, tab) + "#n26-skills-box"

        opened = client.get(href)
        assert skill_control(opened, catfall)["picked"]
        assert skill_control(opened, connected)["picked"]
        assert sorted(held_by(yolanda)) == ["Catfall", "Connected"]
        shown_tab = fighter_edit_props(opened)["skills"]["tab"]
        response = post_skills(client, yolanda, connected, tab=shown_tab, follow=True)

        assert response.status_code == 200
        assert held_by(yolanda) == ["Connected"]
        reopened = client.get(href)
        assert not skill_control(reopened, catfall)["picked"]
        assert skill_control(reopened, connected)["picked"]
        assert_reconciled(gang)


# --- The click -------------------------------------------------------------


class TestSavingTheSquare:
    """Save additions and removals through the owner's edit endpoint."""

    def test_saving_the_open_skill_list_updates_the_card(
        self, client, player, gang, yolanda, library, endpoint_result
    ):
        client.force_login(player)
        url = edit_url(yolanda)
        headers = {"Accept": "application/json"}
        page = client.get(url, headers=headers).json()["page"]
        skill = key_of(library["skills"]["Catfall"])
        saved = endpoint_result(
            client.post(
                url,
                {
                    "act": "skills",
                    "tab": page["skills"]["tab"],
                    "skills": [skill],
                    "revision": page["editRevisions"]["details"],
                    "recovery_key": page["recoveryKey"],
                },
                headers=headers,
            )
        )
        assert saved["outcome"] == "completed"
        fresh = client.get(url, headers=headers).json()["page"]
        assert fresh["editRevisions"]["details"] == saved["revision"]
        assert "Catfall" in held_by(yolanda)
        assert_reconciled(gang)

    def test_a_ticked_skill_lands_on_the_card(
        self, client, player, gang, yolanda, library
    ):
        client.force_login(player)
        response = post_skills(client, yolanda, library["skills"]["Catfall"])

        assert response.status_code == 302
        assert response.url == edit_url(yolanda)
        assert "Catfall" in held_by(yolanda)
        assert_reconciled(gang)

    def test_a_ticked_power_lands_on_its_own_row(
        self, client, player, gang, gang_sister, wyrd, library
    ):
        thalia = hire_with_option(gang, gang_sister, "Thalia")
        assign(wyrd, miniature=thalia)
        client.force_login(player)
        post_skills(client, thalia, library["powers"]["Terrify"])

        card = card_for(thalia)
        assert [line.name for line in card.powers] == ["Terrify (Double)"]
        assert card.skills == []
        assert_reconciled(gang)

    def test_several_go_in_one_click(self, client, player, gang, yolanda, library):
        client.force_login(player)
        post_skills(
            client,
            yolanda,
            library["skills"]["Catfall"],
            library["skills"]["Connected"],
        )

        assert sorted(held_by(yolanda)) == ["Catfall", "Connected"]
        assert_reconciled(gang)

    def test_a_cleared_box_takes_the_skill_away(
        self, client, player, gang, yolanda, library
    ):
        """Archive cleared selections while retaining their ledger history."""
        select(yolanda, library["skills"]["Catfall"])
        client.force_login(player)
        post_skills(client, yolanda)

        assert held_by(yolanda) == []
        assert_reconciled(gang)

    def test_a_click_keeps_what_was_left_ticked(
        self, client, player, gang, yolanda, library
    ):

        select(yolanda, library["skills"]["Catfall"])
        select(yolanda, library["skills"]["Connected"])
        client.force_login(player)
        post_skills(client, yolanda, library["skills"]["Connected"])

        assert held_by(yolanda) == ["Connected"]
        assert_reconciled(gang)

    def test_a_second_copy_is_never_written(
        self, client, player, gang, yolanda, library
    ):

        select(yolanda, library["skills"]["Catfall"])
        client.force_login(player)
        post_skills(client, yolanda, library["skills"]["Catfall"])

        assert held_by(yolanda) == ["Catfall"]
        assert_reconciled(gang)

    def test_a_granted_skill_survives_a_save_untouched(
        self, client, player, gang, yolanda, library
    ):
        """Disabled grant checkboxes submit nothing; exclude grants from the removal
        difference.
        """
        keen = create_subtype("Keen-eyed")
        modifier(
            "Keen-eyed knows how to fall",
            targets_model(),
            adds(library["skills"]["Catfall"]),
            carried_by=keen,
        )
        assign(keen, miniature=yolanda)
        client.force_login(player)
        post_skills(client, yolanda, library["skills"]["Connected"])

        assert sorted(held_by(yolanda)) == ["Catfall", "Connected"]
        assert_reconciled(gang)

    def test_a_click_naming_something_off_the_list_writes_nothing(
        self, client, player, gang, yolanda, wyrd, library
    ):
        """Reject keys outside the displayed skills-and-powers contract before writing
        ledger entries.
        """
        client.force_login(player)
        post_skills(client, yolanda, wyrd)

        assert held_by(yolanda) == []
        assert_reconciled(gang)

    def test_a_power_from_a_set_nothing_places_can_be_cleared(
        self, client, player, gang, gang_sister, wyrd, library
    ):
        """Keep held powers selectable after their placement source is removed. An empty
        skills submission clears these ordinary selections across the whole library.
        """
        from n26.tests.sandbox.actions import remove

        thalia = hire_with_option(gang, gang_sister, "Thalia")
        badge = assign(wyrd, miniature=thalia)
        select(thalia, library["powers"]["Terrify"])
        remove(badge)

        client.force_login(player)
        assert "Terrify (Double)" in named(offer_on(client, thalia))

        post_skills(client, thalia)

        assert held_by(thalia) == []
        assert_reconciled(gang)

    def test_the_page_says_what_moved(self, client, player, yolanda, library):
        client.force_login(player)
        response = post_skills(
            client, yolanda, library["skills"]["Catfall"], follow=True
        )

        assert "Yolanda selected Catfall." in response.content.decode()

    def test_saving_the_notes_leaves_the_skills_alone(
        self, client, player, gang, yolanda, library
    ):
        """Only the submitted form action may change its own fields."""
        client.force_login(player)
        post_skills(client, yolanda, library["skills"]["Catfall"])
        client.post(edit_url(yolanda), {"act": "notes", "notes": "<p>Owes Kaine.</p>"})

        assert held_by(yolanda) == ["Catfall"]
        assert_reconciled(gang)

    def test_a_stranger_cannot_tick_anything(self, client, gang, yolanda, library):
        client.force_login(User.objects.create_user("someone-else"))
        response = post_skills(client, yolanda, library["skills"]["Catfall"])

        assert response.status_code == 404
        assert held_by(yolanda) == []
        assert_reconciled(gang)

    def test_none_of_it_is_money(self, client, player, gang, yolanda, library):

        client.force_login(player)
        gang.refresh_from_db()
        before = (gang.rating, gang.credits)

        post_skills(
            client,
            yolanda,
            library["skills"]["Catfall"],
            library["skills"]["Connected"],
        )

        gang.refresh_from_db()
        assert (gang.rating, gang.credits) == before
        assert LedgerEntry.objects.filter(paid__gt=0).count() == 1  # the hire
        assert_reconciled(gang)


# --- An open starting-skill question ---------------------------------------


def _live_skill(miniature, skill):
    return miniature.assignments.get(skill=skill, archived=False)


class TestAnOpenStartingSkill:
    """Resolve the starting-skill offer only with a matching selection. Extra skills
    outside that offer remain ordinary selections.
    """

    @pytest.fixture
    def leader(self, tiers):
        subtype = create_subtype("Leader")
        modifier(
            "A Leader starts with a Primary skill",
            targets_model(),
            offers_choice(Skill, from_section=tiers["primary"]),
            carried_by=subtype,
        )
        return subtype

    @pytest.fixture
    def leader_yolanda(self, yolanda, leader):
        assign(leader, miniature=yolanda)
        return yolanda

    def test_ticking_a_primary_skill_answers_the_question(
        self, client, player, gang, leader_yolanda, library
    ):
        catfall = library["skills"]["Catfall"]
        client.force_login(player)
        post_skills(client, leader_yolanda, catfall)

        card = card_for(leader_yolanda)
        assert card.skill_choices == []
        assert "Catfall" in held_by(leader_yolanda)
        row = _live_skill(leader_yolanda, catfall)
        assert row.chosen_for_offer_id is not None
        assert row.caused_by_id is not None
        assert_reconciled(gang)

    def test_replacing_the_starting_skill_keeps_the_question_closed(
        self, client, player, gang, leader_yolanda, library
    ):
        """Transfer starting-choice provenance to the replacement skill without reopening
        the choice.
        """
        catfall = library["skills"]["Catfall"]
        dodge = library["skills"]["Dodge"]
        choose(
            leader_yolanda.assignments.get(subtype__name="Leader"),
            catfall,
        )
        client.force_login(player)
        post_skills(client, leader_yolanda, dodge)

        card = card_for(leader_yolanda)
        assert card.skill_choices == []
        assert held_by(leader_yolanda) == ["Dodge"]
        row = _live_skill(leader_yolanda, dodge)
        assert row.chosen_for_offer_id is not None
        assert row.caused_by_id is not None
        assert not Assignment.objects.filter(
            miniature_root=leader_yolanda, skill=catfall, archived=False
        ).exists()
        assert_reconciled(gang)

    def test_a_secondary_tick_does_not_answer_the_question(
        self, client, player, gang, leader_yolanda, library
    ):
        """A Secondary skill is selectable here but does not match the Primary
        starting-skill offer.
        """
        connected = library["skills"]["Connected"]
        client.force_login(player)
        post_skills(client, leader_yolanda, connected)

        card = card_for(leader_yolanda)
        assert [line.kind_label for line in card.skill_choices] == ["Primary skill"]
        assert held_by(leader_yolanda) == ["Connected"]
        row = _live_skill(leader_yolanda, connected)
        assert row.chosen_for_offer_id is None
        assert row.caused_by_id is None
        assert_reconciled(gang)

    def test_a_primary_tick_answers_and_a_secondary_tick_is_extra(
        self, client, player, gang, leader_yolanda, library
    ):
        catfall = library["skills"]["Catfall"]
        connected = library["skills"]["Connected"]
        client.force_login(player)
        post_skills(client, leader_yolanda, catfall, connected)

        card = card_for(leader_yolanda)
        assert card.skill_choices == []
        assert sorted(held_by(leader_yolanda)) == ["Catfall", "Connected"]
        starting = _live_skill(leader_yolanda, catfall)
        extra = _live_skill(leader_yolanda, connected)
        assert starting.chosen_for_offer_id is not None
        assert extra.chosen_for_offer_id is None
        assert extra.caused_by_id is None
        assert_reconciled(gang)

    def test_clearing_the_starting_skill_reopens_the_question(
        self, client, player, gang, leader_yolanda, library
    ):
        catfall = library["skills"]["Catfall"]
        choose(
            leader_yolanda.assignments.get(subtype__name="Leader"),
            catfall,
        )
        client.force_login(player)
        post_skills(client, leader_yolanda)

        card = card_for(leader_yolanda)
        assert [line.kind_label for line in card.skill_choices] == ["Primary skill"]
        assert held_by(leader_yolanda) == []
        assert_reconciled(gang)

    def test_keeping_the_starting_skill_and_ticking_another_selects_the_extra(
        self, client, player, gang, leader_yolanda, library
    ):
        catfall = library["skills"]["Catfall"]
        dodge = library["skills"]["Dodge"]
        choose(
            leader_yolanda.assignments.get(subtype__name="Leader"),
            catfall,
        )
        client.force_login(player)
        post_skills(client, leader_yolanda, catfall, dodge)

        card = card_for(leader_yolanda)
        assert card.skill_choices == []
        assert sorted(held_by(leader_yolanda)) == ["Catfall", "Dodge"]
        starting = _live_skill(leader_yolanda, catfall)
        extra = _live_skill(leader_yolanda, dodge)
        assert starting.chosen_for_offer_id is not None
        assert extra.chosen_for_offer_id is None
        assert extra.caused_by_id is None
        assert_reconciled(gang)

    def test_one_new_matching_skill_answers_and_further_ticks_are_ordinary(
        self, client, player, gang, leader_yolanda, library
    ):
        catfall = library["skills"]["Catfall"]
        dodge = library["skills"]["Dodge"]
        client.force_login(player)
        post_skills(client, leader_yolanda, catfall, dodge)

        card = card_for(leader_yolanda)
        assert card.skill_choices == []
        rows = [
            _live_skill(leader_yolanda, catfall),
            _live_skill(leader_yolanda, dodge),
        ]
        picks = [row for row in rows if row.chosen_for_offer_id is not None]
        extras = [row for row in rows if row.chosen_for_offer_id is None]
        assert len(picks) == 1
        assert len(extras) == 1
        assert extras[0].caused_by_id is None
        assert_reconciled(gang)

    def test_the_edit_page_stops_asking_once_a_primary_skill_is_ticked(
        self, client, player, leader_yolanda, library
    ):
        client.force_login(player)
        page = post_skills(
            client, leader_yolanda, library["skills"]["Catfall"], follow=True
        ).content.decode()

        assert "Choose primary skill" not in page
        assert "Catfall" in held_by(leader_yolanda)


class TestSwitchingTabs:
    """Store tab state in the URL. Tab-specific htmx requests return a replacement
    fragment; ordinary page requests return a full page.
    """

    HTMX = {"HX-Request": "true"}

    def test_the_address_says_which_listing_is_open(
        self, client, player, yolanda, library
    ):
        client.force_login(player)
        page = client.get(at_tab(yolanda, ALL_SETS))

        assert page.status_code == 200
        assert page.context["skills_tab"] == ALL_SETS
        assert "<html" in page.content.decode()

    def test_an_address_naming_no_listing_opens_their_own(
        self, client, player, yolanda, library
    ):
        client.force_login(player)
        assert client.get(edit_url(yolanda)).context["skills_tab"] == OWN_SETS

    def test_an_address_naming_nonsense_opens_their_own(
        self, client, player, yolanda, library
    ):

        client.force_login(player)
        page = client.get(edit_url(yolanda) + "?skills=whatever")

        assert page.status_code == 200
        assert page.context["skills_tab"] == OWN_SETS

    def test_a_tab_clicked_with_script_is_answered_with_the_box(
        self, client, player, yolanda, library
    ):
        """Return the stable skills host with out-of-band replacement metadata."""
        client.force_login(player)
        answer = client.get(at_tab(yolanda, ALL_SETS), headers=self.HTMX)
        body = answer.content.decode()

        assert answer.status_code == 200
        assert "<html" not in body
        assert 'id="n26-skills-box"' in body
        assert 'hx-swap-oob="true"' in body
        assert "Bull Charge" in body

    def test_the_answer_moves_the_address_to_the_tab_it_opened(
        self, client, player, yolanda, library
    ):
        """Replace the current URL so reload preserves the tab without adding a history
        entry.
        """
        client.force_login(player)
        answer = client.get(at_tab(yolanda, ALL_SETS), headers=self.HTMX)

        assert answer["HX-Replace-Url"] == at_tab(yolanda, ALL_SETS)

    def test_the_page_itself_is_never_answered_with_a_fragment(
        self, client, player, yolanda, library
    ):
        """Return the full page unless the request explicitly selects a tab fragment."""
        client.force_login(player)
        body = client.get(edit_url(yolanda), headers=self.HTMX).content.decode()

        assert "<html" in body

    def test_direct_address_mounts_the_requested_listing(
        self, client, player, yolanda, library
    ):
        client.force_login(player)
        response = client.get(at_tab(yolanda, ALL_SETS))
        assert "<html" in response.content.decode()
        skills = fighter_edit_props(response)["skills"]
        assert skills["tab"] == ALL_SETS
        assert {
            "label": "All sets",
            "href": at_tab(yolanda, ALL_SETS),
            "current": True,
        } in skills["tabs"]
        assert "Bull Charge" in {
            option["name"] for group in skills["groups"] for option in group["options"]
        }

    def test_switching_the_listing_uses_the_same_typed_contract(
        self, client, player, yolanda, library
    ):
        client.force_login(player)
        url = at_tab(yolanda, ALL_SETS)
        page = client.get(url)
        fetched = client.get(url, headers={"Accept": "application/json"})
        assert fetched.json()["page"]["skills"] == fighter_edit_props(page)["skills"]


class TestTheQueryBudget:
    """Keep query counts constant as the library and the model's held skills grow."""

    def test_which_tab_is_open_costs_nothing(
        self, client, player, yolanda, sets, library
    ):
        """Derive both listings together so selecting a tab adds no queries."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(player)

        def measure(tab):
            with CaptureQueriesContext(connection) as captured:
                assert client.get(at_tab(yolanda, tab)).status_code == 200
            return len(captured.captured_queries)

        # Warm one-time caches before comparing query counts.
        measure(OWN_SETS)
        theirs = measure(OWN_SETS)
        assert measure(ALL_SETS) == theirs

    def test_the_listing_costs_the_same_however_big_the_library(
        self, client, player, yolanda, sets, library
    ):
        """Browse by collection without adding queries per skill."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(player)

        def measure():
            with CaptureQueriesContext(connection) as captured:
                assert client.get(at_tab(yolanda, ALL_SETS)).status_code == 200
            return len(captured.captured_queries)

        measure()
        small = measure()
        for index in range(2, 30):
            create_skill(f"Trick {index}", category=sets["brawn"])

        assert measure() == small

    def test_the_page_costs_the_same_however_much_she_knows(
        self, client, player, gang, yolanda, sets, library
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(player)
        stock = [
            create_skill(f"Trick {index}", category=sets["agility"])
            for index in range(2, 10)
        ]

        def measure():
            with CaptureQueriesContext(connection) as captured:
                response = client.get(edit_url(yolanda))
                assert response.status_code == 200
                assert response.context["skills"] is not None
            return len(captured.captured_queries)

        for skill in stock[:2]:
            select(yolanda, skill)
        # Warm one-time caches before comparing query counts.
        measure()
        few = measure()

        for skill in stock[2:]:
            select(yolanda, skill)
        many = measure()

        assert few == many, f"{few} queries knowing 2, {many} knowing 8"
        assert_reconciled(gang)


def _gang_url(gang):
    return reverse("n26-gang", args=[gang.pk])


def _skills_url(miniature):
    return reverse("n26-skills", args=[miniature.pk])


def _selection_helpers():
    """Observe the shared offer lookup used by both selection adapters and Edit."""
    from n26.core import skill_selection

    return skill_selection


class TestAnsweringDoesNotTouchTheReadPath:
    """Match the starting-skill offer only during writes. Displaying sheets, edit forms or
    skill pages must not trigger that additional browse.
    """

    @pytest.fixture
    def leader(self, tiers):
        subtype = create_subtype("Leader")
        modifier(
            "A Leader starts with a Primary skill",
            targets_model(),
            offers_choice(Skill, from_section=tiers["primary"]),
            carried_by=subtype,
        )
        return subtype

    @pytest.fixture
    def leader_yolanda(self, yolanda, leader):
        assign(leader, miniature=yolanda)
        return yolanda

    def test_reading_the_edit_page_does_not_build_the_choose_list(
        self, client, player, leader_yolanda, monkeypatch
    ):
        selection = _selection_helpers()

        calls = []
        monkeypatch.setattr(
            selection,
            "offered_keys",
            lambda *args, **kwargs: calls.append(1) or frozenset(),
        )
        client.force_login(player)
        assert client.get(edit_url(leader_yolanda)).status_code == 200
        assert calls == []

    def test_reading_the_gang_sheet_does_not_build_the_choose_list(
        self, client, player, leader_yolanda, monkeypatch
    ):
        selection = _selection_helpers()

        calls = []
        monkeypatch.setattr(
            selection,
            "offered_keys",
            lambda *args, **kwargs: calls.append(1) or frozenset(),
        )
        client.force_login(player)
        assert client.get(_gang_url(leader_yolanda.gang)).status_code == 200
        assert calls == []

    def test_reading_the_skills_screen_does_not_build_the_choose_list(
        self, client, player, leader_yolanda, monkeypatch
    ):
        selection = _selection_helpers()

        calls = []
        monkeypatch.setattr(
            selection,
            "offered_keys",
            lambda *args, **kwargs: calls.append(1) or frozenset(),
        )
        client.force_login(player)
        assert client.get(_skills_url(leader_yolanda)).status_code == 200
        assert calls == []

    def test_saving_a_tick_builds_the_choose_list_once(
        self, client, player, leader_yolanda, library, monkeypatch
    ):
        selection = _selection_helpers()

        real = selection.offered_keys
        calls = []

        def counted(*args, **kwargs):
            result = real(*args, **kwargs)
            calls.append(result)
            return result

        monkeypatch.setattr(selection, "offered_keys", counted)
        client.force_login(player)
        post_skills(client, leader_yolanda, library["skills"]["Catfall"])
        assert len(calls) == 1

    def test_the_choose_list_lookup_does_not_grow_with_skills_already_held(
        self, client, player, leader_yolanda, sets, library, monkeypatch
    ):
        """Browse the offer once, independently of the number of held skills."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        selection = _selection_helpers()

        real = selection.offered_keys
        counts = []

        def wrapped(*args, **kwargs):
            with CaptureQueriesContext(connection) as captured:
                result = real(*args, **kwargs)
            counts.append(len(captured.captured_queries))
            return result

        monkeypatch.setattr(selection, "offered_keys", wrapped)
        extras = [
            create_skill(f"Trick {index}", category=sets["agility"])
            for index in range(10, 18)
        ]
        client.force_login(player)

        post_skills(client, leader_yolanda, library["skills"]["Connected"])
        few = counts[-1]
        counts.clear()

        post_skills(
            client,
            leader_yolanda,
            library["skills"]["Connected"],
            *extras,
        )
        many = counts[-1]

        assert few == many, f"{few} queries holding 1, {many} holding 9"
        assert few > 0

    def test_the_gang_sheet_stays_flat_as_leaders_accumulate(
        self, client, player, gang, gang_sister, leader, monkeypatch
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        selection = _selection_helpers()

        calls = []
        monkeypatch.setattr(
            selection,
            "offered_keys",
            lambda *args, **kwargs: calls.append(1) or frozenset(),
        )
        client.force_login(player)

        first = hire_with_option(gang, gang_sister, "Leader 0")
        assign(leader, miniature=first)

        def measure():
            with CaptureQueriesContext(connection) as captured:
                response = client.get(_gang_url(gang))
                assert response.status_code == 200
            return len(captured.captured_queries)

        measure()
        few = measure()
        for index in range(1, 5):
            fighter = hire_with_option(gang, gang_sister, f"Leader {index}")
            assign(leader, miniature=fighter)
        many = measure()

        assert calls == []
        assert few == many, f"{few} queries for 1 Leader, {many} for 5"

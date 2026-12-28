"""Shared picker screens for model and gang choices, including tier-limited skills and
model-triggered gang assignments. Verify addresses, offered options, stored answers,
replacement, dismissal and restoration. Domain-specific fixtures also have coverage in
test_outcast_gang.py, test_venator_skill_trees.py and test_specialist.py.
"""

import json
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.db import transaction
from django.urls import reverse

from n26.core.card import build_card, build_gang_card, build_modifier_index
from n26.core.effects import compute, compute_gang
from n26.core.models import Assignment, DismissedOffer
from n26.core.reconcile import assert_reconciled
from n26.core.render import (
    NONE_KEY,
    _provenance_within,
    build_choice_offer,
    render_gang,
)
from n26.library.models import (
    Affiliation,
    Category,
    Collection,
    CollectionSection,
    GangType,
    Skill,
    Subtype,
)
from n26.tests.fixtures import island_props, library_setup
from n26.tests.sandbox.actions import (
    add_entry,
    adds,
    choose,
    create_affiliation,
    create_category,
    create_collection,
    create_default_set,
    create_gang_type,
    create_hidden,
    create_power,
    create_profile,
    create_skill,
    create_subtype,
    found_gang,
    has_subtypes,
    hire,
    hire_with_option,
    modifier,
    offers_choice,
    places,
    remove,
    section_of,
    targets_every_model,
    targets_gang,
    targets_model,
)
from n26.tests.test_react_helpers import fighter_edit_props

pytestmark = [pytest.mark.django_db, pytest.mark.core]


@pytest.fixture
def owner(db):
    return User.objects.create_user("player")


@library_setup
def _build_sets():
    return {
        name.lower(): create_category("Skills", name, position)
        for position, name in enumerate(["Combat", "Shooting"])
    }


@library_setup
def _build_skills(sets):
    return {
        name: create_skill(name, category=sets[key])
        for key, name in [
            ("combat", "Berserker"),
            ("combat", "Parry"),
            ("shooting", "Marksman"),
        ]
    }


@library_setup
def _build_skills_collection(skills):
    collection = create_collection(
        "Skills", entries=[(skill, {}) for skill in skills.values()]
    )
    return collection, {
        "primary": section_of(collection, "Primary", 0),
        "other": section_of(collection, "Other", 1, is_default=True),
    }


@library_setup
def _build_subtypes():
    return {"leader": create_subtype("Leader"), "ganger": create_subtype("Ganger")}


@library_setup
def _build_archetypes(sets, skills_collection, subtypes):
    """Two affiliations, each placing one skill category in Primary."""
    _, tiers = skills_collection
    made = {}
    for name, set_key in [("Brawler", "combat"), ("Gunslinger", "shooting")]:
        archetype = create_affiliation(name)
        modifier(
            f"{name}: {set_key} is Primary",
            targets_every_model(has_subtypes(subtypes["leader"], subtypes["ganger"])),
            places(sets[set_key], tiers["primary"]),
            carried_by=archetype,
        )
        made[name] = archetype
    return made


@library_setup
def _build_affiliations():
    return {
        name: create_affiliation(name) for name in ("Clanless", "Mutant", "Aranthian")
    }


@library_setup
def _build_pick_lists(archetypes, affiliations):
    made = {}
    for key, name, things in [
        ("archetypes", "Archetypes", archetypes.values()),
        ("affiliations", "Affiliations", affiliations.values()),
    ]:
        collection = create_collection(name, entries=[(t, {}) for t in things])
        made[key] = section_of(collection, name, 0, is_default=True)
    return made


@library_setup
def _build_gang_list(subtypes, skills_collection, pick_lists, affiliations):
    """Offer two gang affiliation choices and a Primary skill choice for each Leader."""
    _, tiers = skills_collection
    gang_type = create_gang_type("Outcasts")

    # Include the offer ID in each address so two offers sharing a carrier stay
    # independent. The second offer has no section restriction and lists the entire
    # kind.
    questions = create_hidden("Gang questions")
    modifier(
        "Outcasts: the gang takes an Affiliation",
        targets_gang(),
        offers_choice(
            Affiliation, from_section=pick_lists["affiliations"], label="affiliation"
        ),
        carried_by=questions,
    )
    modifier(
        "Outcasts: the gang favours one of them outright",
        targets_gang(),
        offers_choice(Affiliation, label="favoured set"),
        carried_by=questions,
    )
    gang_type.built_ins = create_default_set("Outcast built-ins", members=[questions])
    gang_type.save()

    # The gang type broadcasts this offer to every Leader; each answer belongs to its
    # addressed model.
    modifier(
        "Outcasts: a Leader starts with a Primary skill",
        targets_every_model(has_subtypes(subtypes["leader"])),
        offers_choice(Skill, from_section=tiers["primary"]),
        carried_by=gang_type,
    )
    return gang_type


@library_setup
def _seed_choice_catalogue():
    sets = _build_sets()
    skills = _build_skills(sets)
    skills_collection = _build_skills_collection(skills)
    subtypes = _build_subtypes()
    archetypes = _build_archetypes(sets, skills_collection, subtypes)
    affiliations = _build_affiliations()
    pick_lists = _build_pick_lists(archetypes, affiliations)
    _build_gang_list(subtypes, skills_collection, pick_lists, affiliations)


@pytest.fixture(scope="module")
def _prepared_choice_catalogue(django_db_setup, django_db_blocker):
    """Seed only authoring data; function rollback also isolates content edits."""
    with django_db_blocker.unblock(), transaction.atomic():
        _seed_choice_catalogue()
        try:
            yield
        finally:
            transaction.set_rollback(True)


@pytest.fixture
def sets(_prepared_choice_catalogue):
    return {
        name.lower(): Category.objects.get(name=name, section__name="Skills")
        for name in ("Combat", "Shooting")
    }


@pytest.fixture
def skills(_prepared_choice_catalogue):
    return {
        name: Skill.objects.get(name=name)
        for name in ("Berserker", "Parry", "Marksman")
    }


@pytest.fixture
def skills_collection(_prepared_choice_catalogue):
    collection = Collection.objects.get(name="Skills")
    return collection, {
        "primary": CollectionSection.objects.get(collection=collection, name="Primary"),
        "other": CollectionSection.objects.get(collection=collection, name="Other"),
    }


@pytest.fixture
def subtypes(_prepared_choice_catalogue):
    return {
        name.lower(): Subtype.objects.get(name=name) for name in ("Leader", "Ganger")
    }


@pytest.fixture
def archetypes(_prepared_choice_catalogue):
    return {
        name: Affiliation.objects.get(name=name) for name in ("Brawler", "Gunslinger")
    }


@pytest.fixture
def affiliations(_prepared_choice_catalogue):
    return {
        name: Affiliation.objects.get(name=name)
        for name in ("Clanless", "Mutant", "Aranthian")
    }


@pytest.fixture
def pick_lists(_prepared_choice_catalogue):
    return {
        key: CollectionSection.objects.get(collection__name=name, name=name)
        for key, name in (
            ("archetypes", "Archetypes"),
            ("affiliations", "Affiliations"),
        )
    }


@pytest.fixture
def gang_list(_prepared_choice_catalogue):
    return GangType.objects.get(name="Outcasts")


@pytest.fixture
def roster_size(request):
    return getattr(request, "param", 1)


@pytest.fixture
@library_setup
def profiles(gang_list, subtypes, pick_lists, person_type, roster_size):
    made = {}
    rows = [("leader", "Outcast Leader")]
    if roster_size == 2:
        rows.append(("ganger", "Outcast Ganger"))
    for key, name in rows:
        profile = create_profile(name, person_type, gang_list, price=0)
        profile.built_ins = create_default_set(
            f"{name} built-ins", members=[subtypes[key]]
        )
        profile.save()
        made[key] = profile
    # The model answers an offer whose result is assigned to the gang.
    modifier(
        "Outcast Leader: chooses the gang's Archetype",
        targets_model(),
        offers_choice(
            Affiliation,
            from_section=pick_lists["archetypes"],
            label="archetype",
            will_be_assigned_to="gang",
        ),
        carried_by=made["leader"],
    )
    return made


@pytest.fixture
@library_setup
def whispers(gang_list, subtypes, skills_collection):
    """Place a power family in the same collection and Primary tier as skills to verify
    that skill offers still filter by kind.
    """
    collection, tiers = skills_collection
    family = create_category("Wyrd Powers", "Psychoteric Whispers")
    powers = {
        name: create_power(name, "Double", category=family, position=position)
        for position, name in enumerate(["Mind Lock", "Warp Sight"], start=1)
    }
    for power in powers.values():
        add_entry(collection, power)
    modifier(
        "Outcasts: the whispers are Primary for Leaders",
        targets_every_model(has_subtypes(subtypes["leader"])),
        places(family, tiers["primary"]),
        carried_by=gang_list,
    )
    return powers


@pytest.fixture
def gang(gang_list, owner):
    return found_gang("The Forgotten", gang_list, owner=owner)


@pytest.fixture
def crew(gang, profiles):
    made = {"leader": hire_with_option(gang, profiles["leader"], "Sorrow")}
    if "ganger" in profiles:
        made["ganger"] = hire_with_option(gang, profiles["ganger"], "Rat")
    return made


def sheet_slots(gang):
    """Collect addressed choice lines from the gang sheet and every model card, keyed by
    label.
    """
    from n26.core.views.choose import link_slots

    sheet = render_gang(gang)
    link_slots(gang, sheet, *sheet.models)
    found = {line.kind_label: line for line in sheet.choices}
    for card in sheet.models:
        for line in card.questions:
            found[f"{card.name}: {line.kind_label}"] = line
    return found


def offer_for(slot_line):
    """Build picker options for a rendered choice line without requesting the view."""
    from n26.core.views.choose import find_slot

    gang = Assignment.objects.get(pk=slot_line.key.split(":")[1]).gang_root
    found = find_slot(gang, slot_line.key)
    return build_choice_offer(found.slot, found.computed)


def names_on(offer):
    return {option.name for group in offer.groups for option in group.options}


def _slot_href(gang, miniature, kind_label):
    """Construct the address of an answered skill question that no longer appears among the
    card’s open prompts.
    """
    computed = fighter_computed(miniature)
    slot = next(
        line
        for line in computed.choices
        if line.kind_label == kind_label
        and getattr(line.anchor, "assignment", None) is not None
        and line.identity is not None
    )
    key = f"{miniature.pk}:{slot.anchor.assignment.pk}:{slot.identity.pk}"
    return reverse("n26-choose", args=[gang.pk, key])


def _skills_of(gang, name):
    card = next(c for c in render_gang(gang).models if c.name == name)
    return sorted(line.name for line in card.skills)


def gang_computed(gang):
    card = build_gang_card(gang)
    index = build_modifier_index([node.assignable for node in card.all_nodes()])
    return compute_gang(card, index)


def fighter_computed(miniature):
    card = build_card(miniature)
    index = build_modifier_index([node.assignable for node in card.all_nodes()])
    return compute(card, index)


class TestAnOpenSlotIsAnInvitation:
    """Unanswered offers render picker links when they have stored anchors."""

    def test_the_sheet_links_each_open_offer_to_its_own_picker(
        self, client, owner, gang, crew
    ):
        slots = sheet_slots(gang)
        assert set(slots) == {
            "Affiliation",
            "Favoured set",
            "Sorrow: Archetype",
            "Sorrow: Primary skill",
        }
        assert not any(line.is_resolved for line in slots.values())
        assert all(line.href for line in slots.values())

        assert slots["Affiliation"].href != slots["Favoured set"].href
        client.force_login(owner)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "Choose" in body
        assert slots["Affiliation"].href in body
        assert slots["Sorrow: Primary skill"].href in body

    def test_two_cards_asked_the_same_question_get_two_addresses(
        self, gang, crew, profiles
    ):
        hire_with_option(gang, profiles["leader"], "Ash")
        slots = sheet_slots(gang)
        assert slots["Sorrow: Archetype"].href != slots["Ash: Archetype"].href

    def test_a_card_with_no_stored_rows_has_no_address(self, gang_list, profiles):
        """Hire previews lack stored anchors, so their choice lines have no interactive
        addresses.
        """
        from n26.core.card import build_card_from_profile
        from n26.core.render import card_to_model_card

        card = build_card_from_profile(profiles["leader"])
        index = build_modifier_index([node.assignable for node in card.all_nodes()])
        preview = card_to_model_card(card, compute(card, index), name="Nobody")
        assert preview.questions
        assert all(line.key == "" and line.href == "" for line in preview.questions)


class TestWhatOneCardMayPick:
    """Derive options from the offer and the current card’s placements."""

    def test_a_narrowed_offer_lists_only_that_tier(
        self, client, owner, gang, crew, archetypes
    ):
        """The Brawler archetype places Combat in Primary; without an archetype, the skill
        offer is empty.
        """
        slots = sheet_slots(gang)
        assert offer_for(slots["Sorrow: Primary skill"]).is_empty

        client.force_login(owner)
        body = client.get(
            sheet_slots(gang)["Sorrow: Primary skill"].href
        ).content.decode()
        assert island_props(body, "choice-workflow")["offer"]["empty"]

        choose(gang_anchor(gang, "Outcast Leader", crew), archetypes["Brawler"])
        offer = offer_for(sheet_slots(gang)["Sorrow: Primary skill"])
        assert names_on(offer) == {"Berserker", "Parry"}
        assert [group.name for group in offer.groups] == ["Combat"]

    def test_the_whole_kind_offer_and_affiliation_picker_draw_their_own_lists(
        self, client, owner, gang, crew
    ):
        offer = offer_for(sheet_slots(gang)["Favoured set"])
        assert names_on(offer) == {
            "Clanless",
            "Mutant",
            "Aranthian",
            "Brawler",
            "Gunslinger",
        }
        # Whole-kind offers have no collection heading.
        assert [group.name for group in offer.groups] == [""]

        client.force_login(owner)
        body = client.get(sheet_slots(gang)["Affiliation"].href).content.decode()
        for name in ("Clanless", "Mutant", "Aranthian"):
            assert name in body


class TestATierHoldingTwoKinds:
    """A tier may contain skills and powers, but a skill offer lists only skills."""

    def test_powers_remain_browsable_while_the_skill_question_follows_the_archetype(
        self, gang, crew, archetypes, whispers, skills_collection
    ):
        """Powers remain browsable in Primary while the skill question lists only the
        archetype’s skills.
        """
        from n26.core.browse import browse, placements_for, regrouped_by_placement

        assert offer_for(sheet_slots(gang)["Sorrow: Primary skill"]).is_empty

        collection, _ = skills_collection
        computed = fighter_computed(crew["leader"])
        view = regrouped_by_placement(
            browse(collection),
            placements_for(computed, collection),
            fallback=collection.default_section(),
        )

        primary = next(
            section for section in view.sections if section.name == "Primary"
        )
        assert "Psychoteric Whispers" in [
            category.name for category in primary.categories
        ]

        choose(gang_anchor(gang, "Outcast Leader", crew), archetypes["Brawler"])
        offer = offer_for(sheet_slots(gang)["Sorrow: Primary skill"])
        assert names_on(offer) == {"Berserker", "Parry"}
        assert [group.name for group in offer.groups] == ["Combat"]


class TestGettingToTheNextFighter:
    """Model pickers link the roster switcher to equip pages because another model has no
    equivalent question address. Gang pickers omit that switcher.
    """

    @pytest.mark.parametrize("roster_size", [2], indirect=True)
    def test_a_fighters_question_lists_the_roster_and_marks_the_current_model(
        self, client, owner, gang, crew
    ):
        client.force_login(owner)
        body = client.get(sheet_slots(gang)["Sorrow: Archetype"].href).content.decode()

        assert reverse("n26-equip", args=[crew["ganger"].pk]) in body
        assert "Rat" in body

        props = island_props(body, "choice-workflow")
        assert props["switcher"]["current"] == reverse(
            "n26-equip", args=[crew["leader"].pk]
        )

    @pytest.mark.parametrize("roster_size", [2], indirect=True)
    def test_the_gangs_own_question_offers_nobody(self, client, owner, gang, crew):

        client.force_login(owner)
        body = client.get(sheet_slots(gang)["Affiliation"].href).content.decode()

        for miniature in crew.values():
            assert reverse("n26-equip", args=[miniature.pk]) not in body


def gang_anchor(gang, assignable_name, crew):
    """The stored row whose assignable carries an offer."""
    for miniature in crew.values():
        for row in miniature.assignments.all():
            if str(row.assignable) == assignable_name:
                return row
    return next(
        row for row in gang.assignments.all() if str(row.assignable) == assignable_name
    )


class TestMakingOneChoice:
    """Picker submissions create assignments that resolve their addressed questions."""

    def post(self, client, href, thing):
        return client.post(
            href,
            {
                "request_key": str(uuid4()),
                "thing": f"{thing._meta.label_lower}:{thing.pk}",
            },
        )

    def test_the_gangs_own_question(self, client, owner, gang, crew, affiliations):
        client.force_login(owner)
        response = self.post(
            client, sheet_slots(gang)["Affiliation"].href, affiliations["Mutant"]
        )
        assert response.status_code == 302

        chosen = Assignment.objects.get(affiliation=affiliations["Mutant"])
        assert chosen.gang == gang
        assert sheet_slots(gang)["Affiliation"].chosen == "Mutant"
        assert_reconciled(gang)

        slots = sheet_slots(gang)
        assert not slots["Favoured set"].is_resolved
        settled = slots["Affiliation"]
        assert settled.is_resolved and settled.href

        self.post(
            client, sheet_slots(gang)["Affiliation"].href, affiliations["Clanless"]
        )

        assert sheet_slots(gang)["Affiliation"].chosen == "Clanless"
        assert not Assignment.objects.filter(
            affiliation=affiliations["Mutant"], archived=False
        ).exists()
        assert_reconciled(gang)

    def test_what_the_gang_carries_though_a_fighter_was_asked(
        self, client, owner, gang, crew, archetypes
    ):
        """The answer is gang-held while resolving the Leader’s model-anchored offer."""
        client.force_login(owner)
        self.post(
            client, sheet_slots(gang)["Sorrow: Archetype"].href, archetypes["Brawler"]
        )

        chosen = Assignment.objects.get(affiliation=archetypes["Brawler"])
        assert chosen.gang == gang and chosen.miniature is None
        assert sheet_slots(gang)["Sorrow: Archetype"].chosen == "Brawler"
        assert_reconciled(gang)

    def test_a_gang_carried_question_is_chosen_for_per_fighter(
        self, client, owner, gang, crew, profiles, archetypes, skills
    ):
        """A broadcast offer keeps each Leader’s answer attached to that Leader."""
        choose(gang_anchor(gang, "Outcast Leader", crew), archetypes["Brawler"])
        second = hire_with_option(gang, profiles["leader"], "Ash")

        client.force_login(owner)
        self.post(
            client,
            sheet_slots(gang)["Sorrow: Primary skill"].href,
            skills["Berserker"],
        )

        chosen = Assignment.objects.get(skill=skills["Berserker"])
        assert chosen.miniature == crew["leader"]
        # Resolved skills move into the model’s Skills row; the other Leader’s prompt
        # remains open.
        sorrow = next(c for c in render_gang(gang).models if c.name == "Sorrow")
        assert "Berserker" in [line.name for line in sorrow.skills]
        slots = sheet_slots(gang)
        assert "Sorrow: Primary skill" not in slots
        assert not slots["Ash: Primary skill"].is_resolved
        assert second.name == "Ash"
        assert_reconciled(gang)

        self.post(
            client, sheet_slots(gang)["Ash: Primary skill"].href, skills["Berserker"]
        )
        assert _skills_of(gang, "Sorrow") == ["Berserker"]
        assert _skills_of(gang, "Ash") == ["Berserker"]

        self.post(
            client,
            _slot_href(gang, crew["leader"], "Primary skill"),
            skills["Parry"],
        )

        assert _skills_of(gang, "Sorrow") == ["Parry"]
        assert _skills_of(gang, "Ash") == ["Berserker"]
        assert second.name == "Ash"
        assert_reconciled(gang)

    def test_what_was_chosen_dies_with_its_carrier(
        self, client, owner, gang, crew, archetypes
    ):
        """Removing the Leader’s membership archives the gang-held answer it caused."""
        client.force_login(owner)
        self.post(
            client, sheet_slots(gang)["Sorrow: Archetype"].href, archetypes["Brawler"]
        )
        assert gang_computed(gang).choices

        remove(crew["leader"].assignments.get(profile__isnull=False))
        assert not Assignment.objects.filter(
            affiliation=archetypes["Brawler"], archived=False
        ).exists()
        assert_reconciled(gang)

    def test_a_thing_that_is_not_on_offer_writes_nothing(
        self, client, owner, gang, crew, subtypes
    ):

        client.force_login(owner)
        before = Assignment.objects.count()
        response = self.post(
            client, sheet_slots(gang)["Affiliation"].href, subtypes["ganger"]
        )
        assert response.status_code == 302
        assert Assignment.objects.count() == before
        assert not sheet_slots(gang)["Affiliation"].is_resolved


class TestAClickTheDomainWillNotTake:
    """Invalid option submissions report a readable refusal and preserve assignments."""

    def post(self, client, href, thing):
        return client.post(
            href,
            {
                "request_key": str(uuid4()),
                "thing": f"{thing._meta.label_lower}:{thing.pk}",
            },
        )

    def test_a_power_cannot_be_chosen_for_a_question_about_skills(
        self, client, owner, gang, crew, archetypes, whispers
    ):
        """Reject a power submitted to a skill offer without creating an assignment."""
        choose(gang_anchor(gang, "Outcast Leader", crew), archetypes["Brawler"])
        client.force_login(owner)
        href = sheet_slots(gang)["Sorrow: Primary skill"].href
        before = Assignment.objects.count()

        response = self.post(client, href, whispers["Mind Lock"])

        assert response.status_code == 302
        assert Assignment.objects.count() == before
        assert sheet_slots(gang)["Sorrow: Primary skill"].is_resolved is False
        assert (
            "not one of the things available to pick"
            in client.get(href).content.decode()
        )

    def test_a_pick_of_the_wrong_kind_is_refused_in_words(self, gang, crew, whispers):
        """The operation rejects unsupported choice kinds with Refusal and rolls back."""
        from n26.core.operations import Refusal, operation

        before = Assignment.objects.count()
        with pytest.raises(Refusal) as refused:
            with operation(gang, actor=gang.owner) as op:
                op.choose(
                    gang.founding, whispers["Mind Lock"], miniature=crew["leader"]
                )

        assert str(refused.value) == "Outcasts does not offer a choice of power."
        assert Assignment.objects.count() == before


class TestAddressesThatShouldNotResolve:
    def test_a_slot_that_no_longer_exists(self, client, owner, gang, crew, archetypes):

        client.force_login(owner)
        href = sheet_slots(gang)["Sorrow: Archetype"].href
        remove(crew["leader"].assignments.get(profile__isnull=False))
        assert client.get(href).status_code == 404

    def test_a_malformed_address(self, client, owner, gang, crew):
        client.force_login(owner)
        assert (
            client.get(reverse("n26-choose", args=[gang.pk, "rubbish"])).status_code
            == 404
        )

    def test_a_fighter_from_another_roster(self, client, owner, gang, crew, profiles):
        """Use two gangs owned by the same user to isolate the roster check from ownership."""
        other = found_gang("The Others", gang.gang_type, owner=owner)
        client.force_login(owner)
        href = sheet_slots(gang)["Sorrow: Archetype"].href
        stolen = href.replace(str(gang.pk), str(other.pk), 1)
        assert client.get(stolen).status_code == 404


class TestTheStripCostsNothing:
    @pytest.mark.parametrize("roster_size", [2], indirect=True)
    def test_pointing_the_slots_at_their_pickers_adds_no_queries(
        self, django_assert_num_queries, gang, crew, profiles
    ):
        """Generate choice URLs from prepared lines without database queries as the roster
        grows.
        """
        from n26.core.views.choose import link_slots

        def budget():
            sheet = render_gang(gang)
            with django_assert_num_queries(0):
                link_slots(gang, sheet, *sheet.models)
            return sheet

        assert len(budget().models) == 2
        for name in ("Ash", "Kite", "Vex"):
            hire_with_option(gang, profiles["leader"], name)
        assert len(budget().models) == 5


class TestOneLineAskingTwice:
    """Two same-kind offers on one carrier retain separate answers. Explicit picks name
    their offer; legacy unnamed picks resolve one matching, unanswered offer.
    """

    @pytest.fixture
    def twice_asked(self, person_type, gang_list, skills_collection):
        """One subtype offers two separately labelled choices of skill."""
        _, tiers = skills_collection
        carrier = create_subtype("Twice Asked")
        for label, section in [
            ("Primary role", tiers["other"]),
            ("Secondary role", tiers["primary"]),
        ]:
            modifier(
                f"Twice Asked: {label}",
                targets_model(),
                offers_choice(Skill, from_section=section, label=label),
                carried_by=carrier,
            )
        profile = create_profile("Twice Asked", person_type, gang_list, price=0)
        profile.built_ins = create_default_set("Twice Asked kit", members=[carrier])
        profile.save()
        return profile

    def rows(self, fighter):
        return {row.kind_label: row for row in fighter_computed(fighter).choices}

    def test_answering_one_leaves_the_other_open(self, gang, twice_asked, skills):
        vex = hire(gang, twice_asked, "Vex")
        rows = self.rows(vex)

        choose(
            rows["Primary role"].anchor.assignment,
            skills["Berserker"],
            offer=rows["Primary role"].offer,
        )

        settled = self.rows(vex)
        assert settled["Primary role"].chosen_name == "Berserker"
        assert settled["Secondary role"].chosen_name is None
        assert_reconciled(gang)

    def test_each_question_holds_its_own_answer(self, gang, twice_asked, skills):
        vex = hire(gang, twice_asked, "Vex")
        rows = self.rows(vex)
        for label, skill in [
            ("Primary role", "Berserker"),
            ("Secondary role", "Marksman"),
        ]:
            choose(
                rows[label].anchor.assignment, skills[skill], offer=rows[label].offer
            )

        settled = self.rows(vex)
        assert settled["Primary role"].chosen_name == "Berserker"
        assert settled["Secondary role"].chosen_name == "Marksman"
        assert_reconciled(gang)

    def test_a_pick_naming_no_question_settles_one_and_only_one(
        self, gang, twice_asked, skills
    ):
        """A legacy unnamed pick resolves the first matching open offer without also
        resolving the second.
        """
        vex = hire(gang, twice_asked, "Vex")
        rows = self.rows(vex)

        # Leave chosen_for_offer unset to exercise legacy same-kind answer matching.
        pick = choose(rows["Primary role"].anchor.assignment, skills["Marksman"])
        assert pick.chosen_for_offer is None

        settled = self.rows(vex)
        # Both offers accept the same kind, so fallback matching resolves only one.
        assert settled["Primary role"].chosen_name == "Marksman"
        assert settled["Secondary role"].chosen_name is None

        computed = fighter_computed(vex)
        provenance = _provenance_within(computed.card, computed=computed)(
            settled["Primary role"].picks[0]
        )
        assert provenance.chosen
        assert provenance.description == "Chosen from Twice Asked (subtype)"
        assert provenance.annotated

    def test_an_unnamed_pick_leaves_the_other_question_answerable(
        self, gang, twice_asked, skills
    ):

        vex = hire(gang, twice_asked, "Vex")
        rows = self.rows(vex)
        choose(rows["Primary role"].anchor.assignment, skills["Marksman"])

        open_row = self.rows(vex)["Secondary role"]
        choose(open_row.anchor.assignment, skills["Parry"], offer=open_row.offer)

        settled = self.rows(vex)
        assert settled["Primary role"].chosen_name == "Marksman"
        assert settled["Secondary role"].chosen_name == "Parry"
        assert_reconciled(gang)

    def test_an_answer_given_is_never_taken_by_the_other_question(
        self, gang, twice_asked, skills
    ):
        """An unnamed answer must not resolve an offer already holding an explicit answer."""
        vex = hire(gang, twice_asked, "Vex")
        rows = self.rows(vex)
        choose(rows["Secondary role"].anchor.assignment, skills["Marksman"])

        open_row = self.rows(vex)["Primary role"]
        choose(open_row.anchor.assignment, skills["Parry"], offer=open_row.offer)

        settled = self.rows(vex)
        assert settled["Primary role"].chosen_name == "Parry"
        assert settled["Secondary role"].chosen_name == "Marksman"

    def test_rewording_a_question_does_not_empty_the_cards_that_answered_it(
        self, gang, twice_asked, skills
    ):
        """An answer referencing an offer no longer on the card falls back to
        unnamed-answer matching.
        """
        from n26.library.models import OffersChoice

        vex = hire(gang, twice_asked, "Vex")
        rows = self.rows(vex)
        row = rows["Primary role"]
        choose(row.anchor.assignment, skills["Berserker"], offer=row.offer)

        # Reference an offer absent from the card while retaining the answer.
        gone = OffersChoice.objects.create(
            of_kind=row.offer.of_kind, label="Reworded", from_section=None
        )
        Assignment.objects.filter(skill=skills["Berserker"]).update(
            chosen_for_offer=gone
        )

        assert self.rows(vex)["Primary role"].chosen_name == "Berserker"

    def test_deleting_the_question_leaves_the_answer_standing(
        self, gang, twice_asked, skills
    ):
        """Deleting the offering modifier clears the offer reference without deleting the
        stored answer.
        """
        from n26.library.authoring import delete_modifier
        from n26.library.models import Modifier

        vex = hire(gang, twice_asked, "Vex")
        row = self.rows(vex)["Primary role"]
        choose(row.anchor.assignment, skills["Berserker"], offer=row.offer)

        delete_modifier(Modifier.objects.get(name="Twice Asked: Primary role"))

        held = Assignment.objects.get(skill=skills["Berserker"])
        assert held.chosen_for_offer is None
        # Only the remaining offer is computed; the stored answer remains on the ledger.
        assert list(self.rows(vex)) == ["Secondary role"]
        assert_reconciled(gang)


# Dismissal stores a reversible choice-address preference without removing the authored
# offer. All readers hide dismissed prompts; owners restore them from edit pages.


def dismiss_url(gang, line):
    return reverse("n26-dismiss-offer", args=[gang.pk, line.key])


def restore_url(gang, line):
    return reverse("n26-restore-offer", args=[gang.pk, line.key])


def sheet_body(client, gang, **query):
    url = reverse("n26-gang", args=[gang.pk])
    return client.get(url, query).content.decode()


def edit_body(client, miniature, **query):
    url = reverse("n26-edit-fighter", args=[miniature.pk])
    return client.get(url, query).content.decode()


def edit_props(client, miniature, **query):
    url = reverse("n26-edit-fighter", args=[miniature.pk])
    return fighter_edit_props(client.get(url, query))


def card_choices(card):
    def item_choices(item):
        yield from item.get("tiers", [])
        for group in item.get("choices", []):
            yield from group.get("controls", [])

    for row in card["details"]:
        for part in row["parts"]:
            if part["kind"] == "choice":
                yield part["control"]
            for line in part.get("lines", []):
                yield from item_choices(line)
    for weapon in card["weapons"]:
        yield from item_choices(weapon)
        for accessory in weapon["accessories"]:
            yield from item_choices(accessory)


def dismissed_tab(gang):
    return reverse("n26-edit-gang", args=[gang.pk]) + "?tab=dismissed"


def dismissed_keys(gang):
    return set(gang.dismissed_offers.values_list("slot_key", flat=True))


@pytest.fixture
def model_choices(gang, crew, profiles):
    from n26.core.operations import operation
    from n26.library.authoring import (
        add_built_in,
        add_picklist_member,
        create_pickable,
        create_picklist,
        create_slot,
        create_slot_type,
        create_wargear,
        create_weapon,
    )
    from n26.library.models import Power, Rule, Slot, Subtype

    create_power("Test power", "Double")
    modifier(
        "Leader chooses a power",
        targets_model(),
        offers_choice(Power),
        carried_by=profiles["leader"],
    )
    kind = create_slot_type("Augmentation")
    pick = create_pickable("Tier 1", kind)
    table = create_picklist("Weapon tiers", kind)
    add_picklist_member(table, pick, level=1)
    slot = create_slot(
        "Weapon augmentation",
        kind,
        table,
        label="Augmentation",
        mode=Slot.Mode.TIER_LADDER,
    )
    weapon = create_weapon("Augmentable gun", profiles=[("", 0)])
    add_built_in(weapon, slot)
    gear_pick = create_pickable(
        "Gear tier 1",
        kind,
        rating_contribution=15,
        summary="Adds reinforced plating.",
    )
    tier_rule = Rule.objects.create(name="Reinforced plating")
    modifier("Gear tier effect", targets_model(), adds(tier_rule), carried_by=gear_pick)
    gear_table = create_picklist("Gear tiers", kind)
    add_picklist_member(gear_table, gear_pick, level=1)
    gear_slot = create_slot(
        "Wargear augmentation",
        kind,
        gear_table,
        label="Gear tier",
        mode=Slot.Mode.TIER_LADDER,
    )
    wargear = create_wargear("Augmentable rig")
    add_built_in(wargear, gear_slot)
    create_subtype("Scout rig")
    modifier(
        "The rig offers a role",
        targets_model(),
        offers_choice(Subtype, label="Rig role"),
        carried_by=wargear,
    )
    with operation(gang, actor=gang.owner) as op:
        op.buy(crew["leader"], thing=weapon, paid=0)
        op.buy(crew["leader"], thing=wargear, paid=0)
    assert_reconciled(gang)
    return {
        label: sheet_slots(gang)[f"Sorrow: {label}"]
        for label in (
            "Archetype",
            "Primary skill",
            "Power",
            "Augmentation",
            "Gear tier",
            "Rig role",
        )
    }


def test_wargear_tier_stays_beneath_its_exact_carried_item(gang, crew, model_choices):
    card = next(card for card in render_gang(gang).models if card.name == "Sorrow")
    rig = next(line for line in card.equipment if line.name == "Augmentable rig")
    assert [choice.kind_label for choice in rig.choices] == ["Gear tier"]
    assert rig.choices[0].is_tier_ladder is True
    gun = next(weapon for weapon in card.weapons if weapon.name == "Augmentable gun")
    assert gun.choices[0].is_tier_ladder is True
    assert "Gear tier" not in [choice.kind_label for choice in card.row_questions]


def test_printed_card_hides_an_unselected_wargear_tier(gang, crew, model_choices):
    from n26.core.capture import gang_state
    from n26.core.printing import detail_groups
    from n26.core.render_text import render_model_card

    card = next(card for card in render_gang(gang).models if card.name == "Sorrow")

    printed = [(group.label, group.text) for group in detail_groups(card)]
    assert ("Gear", "Augmentable rig") in printed
    assert not any("Gear tier" in label for label, _ in printed)
    assert "Augmentable rig — Gear tier: —" in "\n".join(render_model_card(card))

    captured = gang_state(gang)["models"][str(crew["leader"].pk)]
    assert captured["equipment_choices"] == [("Augmentable rig", (("Gear tier", ""),))]


def test_an_ordinary_choice_from_wargear_stays_on_the_model_card(
    client, owner, gang, crew, model_choices
):
    from bs4 import BeautifulSoup

    card = next(card for card in render_gang(gang).models if card.name == "Sorrow")
    rig = next(line for line in card.equipment if line.name == "Augmentable rig")
    assert [choice.kind_label for choice in rig.choices] == ["Gear tier"]
    role = next(choice for choice in card.choices if choice.kind_label == "Rig role")
    assert role.is_tier_ladder is False

    client.force_login(owner)
    roster = BeautifulSoup(
        client.get(reverse("n26-gang", args=[gang.pk])).content, "html.parser"
    )
    assert "Rig role" in roster.get_text(" ", strip=True)


def test_identical_wargear_copies_keep_their_own_tiers(gang, crew, model_choices):
    from n26.core.operations import operation
    from n26.library.authoring import add_picklist_member, create_pickable
    from n26.library.models import Pickable, Picklist, SlotType, Wargear

    second_tier = create_pickable(
        "Gear tier 2", SlotType.objects.get(name="Augmentation")
    )
    add_picklist_member(Picklist.objects.get(name="Gear tiers"), second_tier, level=2)

    tier = next(
        choice
        for choice in fighter_computed(crew["leader"]).choices
        if choice.kind_label == "Gear tier"
    )
    choose(
        tier.anchor.assignment,
        Pickable.objects.get(name="Gear tier 1"),
    )

    with operation(gang, actor=gang.owner) as op:
        second_rig = op.buy(
            crew["leader"],
            thing=Wargear.objects.get(name="Augmentable rig"),
            paid=0,
        )
    second_slot = next(
        choice
        for choice in fighter_computed(crew["leader"]).choices
        if choice.kind_label == "Gear tier"
        and choice.anchor.caused_by_key == second_rig.pk
    )
    choose(second_slot.anchor.assignment, second_tier)
    card = next(card for card in render_gang(gang).models if card.name == "Sorrow")
    rigs = [line for line in card.equipment if line.name == "Augmentable rig"]
    assert len(rigs) == 2
    assert all(
        [choice.kind_label for choice in rig.choices] == ["Gear tier"] for rig in rigs
    )
    assert sorted(rig.tier_mark for rig in rigs) == [
        " (Gear tier 1)",
        " (Gear tier 2)",
    ]


def test_gang_sheet_choice_links_return_to_the_exact_sheet(
    client, owner, gang, model_choices
):
    from urllib.parse import parse_qs, urlsplit

    from bs4 import BeautifulSoup

    client.force_login(owner)
    here = reverse("n26-gang", args=[gang.pk])
    page = BeautifulSoup(client.get(here).content, "html.parser")
    assert "Gear tier: —" not in page.get_text(" ", strip=True)
    prefix = reverse("n26-choose", args=[gang.pk, model_choices["Archetype"].key])
    link = page.find("a", href=lambda value: value and value.startswith(prefix))
    assert parse_qs(urlsplit(link["href"]).query)["return"] == [here]


def test_picker_uses_an_authored_summary_and_rating(gang, model_choices):
    option = next(
        option
        for group in offer_for(model_choices["Gear tier"]).groups
        for option in group.options
    )
    assert option.rating == 15
    assert option.summary == "Adds reinforced plating."


def test_picker_authored_summaries_have_fixed_query_growth(gang, model_choices):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from n26.core.views.choose import find_slot
    from n26.library.models import Pickable, PicklistMember

    line = model_choices["Gear tier"]
    found = find_slot(gang, line.key)
    with CaptureQueriesContext(connection) as one:
        build_choice_offer(found.slot, found.computed)
    picklist = found.slot.slot.picklist
    for position in range(2, 11):
        pick = Pickable.objects.create(
            name=f"Gear tier {position}",
            slot_type=picklist.slot_type,
            rating_contribution=position,
        )
        PicklistMember.objects.create(
            picklist=picklist, pickable=pick, position=position
        )
    found = find_slot(gang, line.key)
    with CaptureQueriesContext(connection) as ten:
        build_choice_offer(found.slot, found.computed)
    assert len(ten) == len(one)


class TestTheXBesideAnOpenOffer:
    """Owners can dismiss open offers; resolved offers and non-owner views omit dismissal
    controls.
    """

    def test_each_open_model_choice_has_its_dismiss_form_and_picker_link(
        self, client, owner, gang, crew, model_choices
    ):
        from urllib.parse import parse_qs, urlsplit

        client.force_login(owner)
        page = edit_props(client, crew["leader"])
        controls = {choice["key"]: choice for choice in card_choices(page["card"])}
        for line in model_choices.values():
            control = controls[line.key]
            dismiss = urlsplit(control["dismissHref"])
            assert dismiss.path == dismiss_url(gang, line)
            assert parse_qs(dismiss.query)["request_key"]
            assert control["href"].startswith(line.href)

    def test_the_owner_sees_the_x_on_the_sheet_and_the_models_page(
        self, client, owner, gang, crew
    ):
        client.force_login(owner)
        slots = sheet_slots(gang)
        body = sheet_body(client, gang)
        assert dismiss_url(gang, slots["Affiliation"]) in body
        assert dismiss_url(gang, slots["Sorrow: Archetype"]) in body
        assert dismiss_url(gang, slots["Sorrow: Primary skill"]) in body
        page = edit_body(client, crew["leader"])
        assert dismiss_url(gang, slots["Sorrow: Archetype"]) in page
        assert dismiss_url(gang, slots["Sorrow: Primary skill"]) in page

    def test_a_reader_who_does_not_own_the_gang_gets_no_x(
        self, client, gang, crew, django_user_model
    ):
        client.force_login(django_user_model.objects.create_user("reader"))
        body = sheet_body(client, gang)
        assert "Affiliation" in body
        assert "/offers/" not in body

    def test_an_offer_holding_a_pick_has_no_x(
        self, client, owner, gang, crew, affiliations
    ):
        client.force_login(owner)
        line = sheet_slots(gang)["Affiliation"]
        client.post(
            line.href,
            {
                "request_key": str(uuid4()),
                "thing": f"library.affiliation:{affiliations['Mutant'].pk}",
            },
        )
        body = sheet_body(client, gang)
        assert "Mutant" in body
        assert dismiss_url(gang, line) not in body


class TestDismissingAnOffer:
    """Store one dismissal per choice address and hide the prompt across roster, model and
    print views.
    """

    def test_the_offer_leaves_every_screen(self, client, owner, gang, crew):
        client.force_login(owner)
        line = sheet_slots(gang)["Sorrow: Primary skill"]
        response = client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        assert response.status_code == 302
        assert response["Location"] == reverse("n26-gang", args=[gang.pk])
        assert dismissed_keys(gang) == {line.key}

        assert line.href not in sheet_body(client, gang)
        assert line.href not in edit_body(client, crew["leader"])
        for route in ("n26-equip", "n26-fighter-options"):
            page = client.get(reverse(route, args=[crew["leader"].pk]))
            assert page.status_code == 200
            assert dismiss_url(gang, line) not in page.content.decode()
            assert restore_url(gang, line) not in page.content.decode()
        printed = client.get(reverse("n26-print", args=[gang.pk])).content.decode()
        assert "Primary skill" not in printed
        assert "Archetype" in printed, "the offer beside it still prints"

    def test_a_stranger_stops_seeing_it_too(
        self, client, owner, gang, crew, django_user_model
    ):
        line = sheet_slots(gang)["Affiliation"]
        DismissedOffer.objects.create(gang=gang, slot_key=line.key)
        client.force_login(django_user_model.objects.create_user("reader"))
        body = sheet_body(client, gang)
        assert "Favoured set" in body
        assert "Affiliation" not in body

    def test_the_gangs_own_offer_goes_from_the_strip(self, client, owner, gang, crew):
        client.force_login(owner)
        line = sheet_slots(gang)["Affiliation"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        body = sheet_body(client, gang)
        assert line.href not in body
        assert sheet_slots(gang)["Favoured set"].href in body

    def test_dismissing_returns_to_the_clicked_page_and_a_retry_writes_no_second_row(
        self, client, owner, gang, crew
    ):
        client.force_login(owner)
        line = sheet_slots(gang)["Sorrow: Archetype"]
        back = reverse("n26-edit-fighter", args=[crew["leader"].pk])
        response = client.post(
            dismiss_url(gang, line), {"request_key": str(uuid4()), "back": back}
        )
        assert response["Location"] == back

        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        assert gang.dismissed_offers.count() == 1

    def test_an_address_off_this_site_is_not_followed(self, client, owner, gang, crew):
        client.force_login(owner)
        line = sheet_slots(gang)["Sorrow: Archetype"]
        response = client.post(
            dismiss_url(gang, line),
            {"request_key": str(uuid4()), "back": "https://elsewhere.example/"},
        )
        assert response["Location"] == reverse("n26-gang", args=[gang.pk])

    def test_an_offer_holding_a_pick_is_refused(
        self, client, owner, gang, crew, affiliations
    ):
        """Reject a stale dismissal request when the offer already has a pick."""
        client.force_login(owner)
        line = sheet_slots(gang)["Affiliation"]
        client.post(
            line.href,
            {
                "request_key": str(uuid4()),
                "thing": f"library.affiliation:{affiliations['Mutant'].pk}",
            },
        )
        response = client.post(
            dismiss_url(gang, line), {"request_key": str(uuid4())}, follow=True
        )
        assert (
            "You cannot dismiss Affiliation. It has a pick. Take the pick back first."
            in response.content.decode()
        )
        assert dismissed_keys(gang) == set()

    def test_the_x_is_a_post(self, client, owner, gang, crew):
        client.force_login(owner)
        line = sheet_slots(gang)["Sorrow: Archetype"]
        assert client.get(dismiss_url(gang, line)).status_code == 405
        assert dismissed_keys(gang) == set()


class TestDismissalAddressesThatShouldNotResolve:
    def test_an_offer_that_no_longer_exists(self, client, owner, gang, crew):
        client.force_login(owner)
        line = sheet_slots(gang)["Sorrow: Archetype"]
        url = dismiss_url(gang, line).replace(line.key, "nobody:nothing:none")
        response = client.post(url, {"request_key": str(uuid4())})
        assert response.status_code == 302
        assert not DismissedOffer.objects.filter(gang=gang).exists()

    def test_somebody_elses_gang(self, client, gang, crew, django_user_model):
        client.force_login(django_user_model.objects.create_user("reader"))
        line = sheet_slots(gang)["Sorrow: Archetype"]
        assert (
            client.post(
                dismiss_url(gang, line), {"request_key": str(uuid4())}
            ).status_code
            == 404
        )
        assert (
            client.post(
                restore_url(gang, line), {"request_key": str(uuid4())}
            ).status_code
            == 404
        )


class TestShowingDismissedOffers:
    """Restore choices from the model's or gang's Edit page."""

    def test_the_empty_tab_is_linked_from_every_gang_edit_screen(
        self, client, owner, gang
    ):
        client.force_login(owner)
        at = reverse("n26-edit-gang", args=[gang.pk])
        for url in (
            at,
            f"{at}?tab=notes",
            reverse("n26-gang-trade-points", args=[gang.pk]),
        ):
            response = client.get(url)
            assert response.status_code == 200
            assert dismissed_tab(gang) in response.content.decode()
        page = island_props(client.get(dismissed_tab(gang)).content, "gang-edit")
        assert page["tab"] == "dismissed" and page["choices"] == []
        assert [tab["href"] for tab in page["page"]["tabs"] if tab["current"]] == [
            dismissed_tab(gang)
        ]
        assert "name" not in page and "notes" not in page

    def test_restoring_the_last_gang_choice_returns_to_the_empty_tab(
        self, client, owner, gang, crew
    ):
        client.force_login(owner)
        line = sheet_slots(gang)["Affiliation"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        page = island_props(client.get(dismissed_tab(gang)).content, "gang-edit")
        (choice,) = page["choices"]
        assert choice["label"] == "Affiliation"
        assert choice["restoreHref"] == restore_url(gang, line)
        data = {
            "csrfmiddlewaretoken": page["csrfToken"],
            "back": dismissed_tab(gang),
            "request_key": choice["requestKey"],
        }
        assert data["csrfmiddlewaretoken"]
        assert client.get(choice["restoreHref"]).status_code == 405
        response = client.post(choice["restoreHref"], data, follow=True)
        assert response.redirect_chain == [(dismissed_tab(gang), 302)]
        assert island_props(response.content, "gang-edit")["choices"] == []
        assert not dismissed_keys(gang)
        assert line.href in sheet_body(client, gang)

    def test_restore_updates_the_live_gang_choices_once(
        self, client, owner, gang, crew, endpoint_result
    ):
        from unittest.mock import patch

        client.force_login(owner)
        line = sheet_slots(gang)["Affiliation"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        headers = {"Accept": "application/json"}
        page = client.get(dismissed_tab(gang), headers=headers).json()
        (choice,) = page["choices"]
        data = {
            "request_key": choice["requestKey"],
            "back": dismissed_tab(gang),
            "panel": "dismissed",
            "dismissal": choice["dismissal"],
        }
        with patch("n26.analytics.record") as analytics:
            for _ in range(2):
                result = endpoint_result(
                    client.post(choice["restoreHref"], data, headers=headers)
                )
                assert result["outcome"] == "completed"
                assert result["requestKey"] == choice["requestKey"]
                assert result["panel"]["choices"] == []
            analytics.assert_called_once()
        assert line.key not in dismissed_keys(gang)
        assert_reconciled(gang)

    def test_restore_is_bound_to_the_dismissal_the_owner_saw(
        self, client, owner, gang, crew
    ):
        client.force_login(owner)
        line = sheet_slots(gang)["Affiliation"]
        headers = {"Accept": "application/json"}

        def read():
            (choice,) = client.get(dismissed_tab(gang), headers=headers).json()[
                "choices"
            ]
            return {
                "request_key": choice["requestKey"],
                "back": dismissed_tab(gang),
                "panel": "dismissed",
                "dismissal": choice["dismissal"],
            }

        def restore(data):
            return client.post(restore_url(gang, line), data, headers=headers)

        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        original, old_tab = read(), read()
        assert original["dismissal"] == old_tab["dismissal"]
        assert restore(original).json()["panel"]["choices"] == []
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        fresh = read()
        assert fresh["dismissal"] != original["dismissal"]
        # A replay can acknowledge the first removal, never remove the second.
        (current,) = restore(original).json()["panel"]["choices"]
        assert current["dismissal"] == fresh["dismissal"]
        for _ in range(2):
            stale = restore(old_tab)
            assert stale.status_code == 409 and stale.json()["terminal"] is True
            assert stale.json()["requestKey"] == old_tab["request_key"]
        assert read()["dismissal"] == fresh["dismissal"]
        assert restore(fresh).json()["panel"]["choices"] == []
        assert line.key not in dismissed_keys(gang)
        assert_reconciled(gang)

    def test_the_dismissed_tab_is_owner_only(self, client, gang, django_user_model):
        assert client.get(dismissed_tab(gang)).status_code == 302
        client.force_login(django_user_model.objects.create_user("reader"))
        assert client.get(dismissed_tab(gang)).status_code == 404

    def test_resolved_and_missing_choices_are_not_listed(
        self, client, owner, gang, crew, affiliations
    ):
        client.force_login(owner)
        line = sheet_slots(gang)["Affiliation"]
        client.post(
            line.href,
            {
                "request_key": str(uuid4()),
                "thing": f"library.affiliation:{affiliations['Mutant'].pk}",
            },
        )
        for key in (line.key, "nobody:nothing:none"):
            DismissedOffer.objects.create(gang=gang, slot_key=key)
        response = client.get(dismissed_tab(gang))
        assert island_props(response.content, "gang-edit")["choices"] == []
        assert restore_url(gang, line) not in response.content.decode()

    def test_an_external_restore_return_address_falls_back_to_the_tab(
        self, client, owner, gang, crew
    ):
        client.force_login(owner)
        line = sheet_slots(gang)["Affiliation"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        response = client.post(
            restore_url(gang, line),
            {"request_key": str(uuid4()), "back": "https://elsewhere.example/"},
        )
        assert response["Location"] == dismissed_tab(gang)

    def test_an_empty_picklist_can_be_dismissed_and_restored(
        self, client, owner, gang, crew
    ):
        """Dismissal hides an unwanted prompt even when it offers no picks."""
        from n26.core.operations import operation
        from n26.library.authoring import create_picklist, create_slot, create_slot_type

        kind = create_slot_type("Empty choice")
        table = create_picklist("Empty list", kind)
        slot = create_slot("Empty choice", kind, table)
        with operation(gang, actor=owner) as op:
            op.assign(slot, miniature=crew["leader"])
        line = sheet_slots(gang)["Sorrow: Empty choice"]
        assert offer_for(line).is_empty
        client.force_login(owner)
        assert dismiss_url(gang, line) in edit_body(client, crew["leader"])
        assert (
            client.post(
                dismiss_url(gang, line), {"request_key": str(uuid4())}
            ).status_code
            == 302
        )
        assert line.key in dismissed_keys(gang)
        assert restore_url(gang, line) in edit_body(client, crew["leader"])
        client.post(restore_url(gang, line), {"request_key": str(uuid4())})
        assert line.key not in dismissed_keys(gang)
        assert dismiss_url(gang, line) in edit_body(client, crew["leader"])

    def test_options_saves_and_dialogs_keep_restore_available_on_edit(
        self, client, owner, gang, crew
    ):

        from n26.core.operations import operation
        from n26.library.authoring import create_wargear

        client.force_login(owner)
        miniature = crew["leader"]
        line = sheet_slots(gang)["Sorrow: Archetype"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        with operation(gang, actor=owner) as op:
            item = op.buy(miniature, thing=create_wargear("Knife"), paid=0)
        here = reverse("n26-fighter-options", args=[miniature.pk])
        response = client.get(f"{here}?dismissed=show")
        page = response.context["options_props"]
        sell = next(
            action["target"]
            for detail in page["card"]["details"]
            for part in detail["parts"]
            if part["kind"] == "gear"
            for item_line in part["lines"]
            for action in item_line["actions"]
            if f"sell={item.pk}" in action["target"]
        )
        dialog = client.get(sell)
        assert dialog.status_code == 200
        assert restore_url(gang, line) in dialog.content.decode()
        response = client.post(here, page["values"], follow=True)
        assert response.status_code == 200
        assert restore_url(gang, line) not in response.content.decode()
        assert restore_url(gang, line) in edit_body(client, miniature)
        assert line.key in dismissed_keys(gang)
        gang.refresh_from_db()
        assert_reconciled(gang)

    @pytest.mark.parametrize("roster_size", [2], indirect=True)
    def test_every_kind_of_model_choice_is_restored_only_from_the_edit_grid(
        self, client, owner, gang, crew, model_choices
    ):
        client.force_login(owner)
        for line in model_choices.values():
            client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        for query in ({}, {"dismissed": "show"}):
            page = edit_props(client, crew["leader"], **query)
            restores = {
                choice["key"]: choice["restoreHref"].split("?")[0]
                for choice in page["dismissed"]
            }
            shown = {choice["key"] for choice in card_choices(page["card"])}
            assert len(restores) == len(model_choices)
            for line in model_choices.values():
                assert restores[line.key] == restore_url(gang, line)
                assert line.key not in shown
                assert restore_url(gang, line) not in sheet_body(client, gang, **query)
            for route in ("n26-equip", "n26-fighter-options"):
                body = client.get(
                    reverse(route, args=[crew["leader"].pk]), query
                ).content.decode()
                assert "n26-dismissed-choices" not in body
                assert all(
                    restore_url(gang, line) not in body
                    for line in model_choices.values()
                )
        other_model = edit_body(client, crew["ganger"])
        assert all(
            restore_url(gang, line) not in other_model
            for line in model_choices.values()
        )

    def test_a_redrawn_dismissed_card_appears_and_clears_its_last_choice(
        self, client, owner, gang, crew
    ):
        from bs4 import BeautifulSoup

        from n26.core.operations import operation
        from n26.library.authoring import create_counter

        client.force_login(owner)
        line = sheet_slots(gang)["Sorrow: Archetype"]
        with operation(gang, actor=owner) as op:
            counter = op.assign(create_counter("Tally"), miniature=crew["leader"])
        here = reverse("n26-edit-fighter", args=[crew["leader"].pk])
        for state in ("empty", "dismissed", "restored"):
            if state == "dismissed":
                client.post(
                    dismiss_url(gang, line), {"request_key": str(uuid4()), "back": here}
                )
            elif state == "restored":
                client.post(
                    restore_url(gang, line), {"request_key": str(uuid4()), "back": here}
                )
            response = client.post(
                reverse("n26-tally", args=[counter.pk]),
                {"change": "1", "back": here},
                headers={"HX-Request": "true"},
            )
            box = BeautifulSoup(response.content, "html.parser").find(
                id="n26-dismissed-choices"
            )
            assert box["hx-swap-oob"] == "outerHTML"
            assert "contents" in box["class"]
            assert bool(box.find("form")) == (state == "dismissed")
            assert bool(box.find(recursive=False)) == (state == "dismissed")
            page = edit_props(client, crew["leader"])
            assert bool(page["dismissed"]) == (state == "dismissed")

    def test_the_sheet_never_shows_dismissed_choices_or_restore_controls(
        self, client, owner, gang, crew
    ):
        from bs4 import BeautifulSoup

        client.force_login(owner)
        assert "Dismissed choices" not in sheet_body(client, gang)
        slots = sheet_slots(gang)
        for label in ("Affiliation", "Sorrow: Archetype"):
            client.post(dismiss_url(gang, slots[label]), {"request_key": str(uuid4())})
        for query in ({}, {"dismissed": "show"}):
            body = sheet_body(client, gang, **query)
            page = BeautifulSoup(body, "html.parser")
            assert not any(
                "Dismissed choices" in term.get_text() for term in page.find_all("dt")
            )
            assert "?dismissed=show" not in body

            assert restore_url(gang, slots["Affiliation"]) not in body
            assert slots["Affiliation"].href not in body

    def test_the_dismissed_tab_lists_only_gang_choices(self, client, owner, gang, crew):
        client.force_login(owner)
        slots = sheet_slots(gang)
        client.post(
            dismiss_url(gang, slots["Affiliation"]), {"request_key": str(uuid4())}
        )
        client.post(
            dismiss_url(gang, slots["Sorrow: Archetype"]), {"request_key": str(uuid4())}
        )
        body = client.get(dismissed_tab(gang)).content.decode()
        assert restore_url(gang, slots["Affiliation"]) in body
        assert restore_url(gang, slots["Sorrow: Archetype"]) not in body
        assert "Dismissed" in body
        # Listing a dismissal does not restore its picker link.
        assert slots["Affiliation"].href not in body
        assert dismiss_url(gang, slots["Affiliation"]) not in body

    def test_the_models_own_page_shows_and_restores(self, client, owner, gang, crew):
        from urllib.parse import parse_qs, urlsplit

        client.force_login(owner)
        line = sheet_slots(gang)["Sorrow: Archetype"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        page = edit_props(client, crew["leader"])
        [choice] = page["dismissed"]
        assert choice["label"] == "Archetype"
        assert not choice["href"]
        href = choice["restoreHref"]
        assert urlsplit(href).path == restore_url(gang, line)
        back = reverse("n26-edit-fighter", args=[crew["leader"].pk])
        request_key = parse_qs(urlsplit(href).query)["request_key"][0]
        response = client.post(
            href,
            {"back": back, "request_key": request_key},
            headers={"Accept": "application/json"},
        )
        assert response.json()["requestKey"] == request_key
        assert dismissed_keys(gang) == set()
        fresh = edit_props(client, crew["leader"])
        assert not fresh["dismissed"]
        assert any(choice["key"] == line.key for choice in card_choices(fresh["card"]))

    def test_restoring_without_a_return_address_keeps_the_tab_open(
        self, client, owner, gang, crew
    ):
        client.force_login(owner)
        slots = sheet_slots(gang)
        client.post(
            dismiss_url(gang, slots["Affiliation"]), {"request_key": str(uuid4())}
        )
        client.post(
            dismiss_url(gang, slots["Favoured set"]), {"request_key": str(uuid4())}
        )
        response = client.post(
            restore_url(gang, slots["Affiliation"]), {"request_key": str(uuid4())}
        )
        assert response["Location"] == dismissed_tab(gang)
        body = client.get(response["Location"]).content.decode()
        assert slots["Affiliation"].href not in body
        assert slots["Affiliation"].href in sheet_body(client, gang)
        assert restore_url(gang, slots["Favoured set"]) in body

    def test_dismissing_from_a_legacy_show_url_returns_to_the_clean_sheet(
        self, client, owner, gang, crew
    ):
        from bs4 import BeautifulSoup

        client.force_login(owner)
        slots = sheet_slots(gang)
        client.post(
            dismiss_url(gang, slots["Affiliation"]), {"request_key": str(uuid4())}
        )
        body = sheet_body(client, gang, dismissed="show")
        sheet = reverse("n26-gang", args=[gang.pk])
        form = BeautifulSoup(body, "html.parser").find(
            "form",
            action=lambda url: (
                url and url.split("?", 1)[0] == dismiss_url(gang, slots["Favoured set"])
            ),
        )
        data = {
            field["name"]: field.get("value", "") for field in form.find_all("input")
        }
        assert data["back"] == sheet + "#info"
        response = client.post(
            form["action"],
            data,
            follow=True,
        )
        assert response.redirect_chain == [(sheet + "#info", 302)]
        landed = response.content.decode()
        assert restore_url(gang, slots["Affiliation"]) not in landed
        assert restore_url(gang, slots["Favoured set"]) not in landed

    def test_a_pick_landing_on_a_dismissed_offer_takes_the_dismissal_off(
        self, client, owner, gang, crew, affiliations
    ):
        """Picking through an existing link clears the dismissal, so removing that pick
        leaves the offer visible.
        """
        client.force_login(owner)
        line = sheet_slots(gang)["Affiliation"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        client.post(
            line.href,
            {
                "request_key": str(uuid4()),
                "thing": f"library.affiliation:{affiliations['Mutant'].pk}",
            },
        )
        assert dismissed_keys(gang) == set()
        client.post(line.href, {"request_key": str(uuid4()), "thing": NONE_KEY})
        assert line.href in sheet_body(client, gang)

    def test_a_skill_ticked_on_the_models_page_takes_the_dismissal_off(
        self, client, owner, gang, crew, skills, archetypes
    ):
        """A skill selected through the model’s edit grid also answers a matching open
        offer and clears its dismissal.
        """
        from n26.core.views.skills import _key

        client.force_login(owner)
        slots = sheet_slots(gang)
        # Place Combat in Primary so Berserker can answer the starting-skill offer.
        client.post(
            slots["Sorrow: Archetype"].href,
            {
                "request_key": str(uuid4()),
                "thing": f"library.affiliation:{archetypes['Brawler'].pk}",
            },
        )
        line = slots["Sorrow: Primary skill"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        assert dismissed_keys(gang) == {line.key}
        response = client.post(
            reverse("n26-edit-fighter", args=[crew["leader"].pk]),
            {"act": "skills", "skills": [_key(skills["Berserker"])]},
        )
        assert response.status_code == 302
        assert _skills_of(gang, "Sorrow") == ["Berserker"]

        assert "Sorrow: Primary skill" not in sheet_slots(gang)
        assert dismissed_keys(gang) == set()

    def test_a_dead_models_own_page_only_hides_them(self, client, owner, gang, crew):
        """Dead-model pages omit dismissed choices and their restore controls."""
        from n26.core.operations import operation
        from n26.core.status import Status

        client.force_login(owner)
        slots = sheet_slots(gang)
        line = slots["Sorrow: Archetype"]
        still_open = slots["Sorrow: Primary skill"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        with operation(gang, actor=owner) as op:
            op.set_status(crew["leader"], Status.DEAD)
        edit_body(client, crew["leader"])
        for query in ({}, {"dismissed": "show"}):
            page = edit_body(client, crew["leader"], **query)
            assert line.href not in page
            assert restore_url(gang, line) not in page
            assert "Dismissed choices" not in page
            # Dead cards omit dismissal controls as well as restore controls.
            assert dismiss_url(gang, still_open) not in page

    def test_a_dead_models_dismissed_offers_only_go(self, client, owner, gang, crew):
        """Dead roster cards omit dismissal and restore controls even when dismissed=show
        is requested.
        """
        from n26.core.operations import operation
        from n26.core.status import Status

        client.force_login(owner)
        line = sheet_slots(gang)["Sorrow: Archetype"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        with operation(gang, actor=owner) as op:
            op.set_status(crew["leader"], Status.DEAD)
        # Consume the dismissal toast before checking the roster alone.
        sheet_body(client, gang)
        body = sheet_body(client, gang, dismissed="show")
        assert "Sorrow" in body
        assert line.href not in body
        assert restore_url(gang, line) not in body
        assert "Dismissed choices" not in body

    def test_the_redrawn_card_builds_its_control_from_this_site_only(
        self, rf, owner, gang, crew
    ):

        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.contrib.sessions.backends.db import SessionStore

        from n26.core.views.edit import render_card_update

        line = sheet_slots(gang)["Sorrow: Archetype"]
        DismissedOffer.objects.create(gang=gang, slot_key=line.key)
        request = rf.get(reverse("n26-edit-fighter", args=[crew["leader"].pk]))
        request.user = owner
        request.session = SessionStore()
        request._messages = FallbackStorage(request)
        body = render_card_update(
            request, crew["leader"], "https://elsewhere.example/?dismissed=show"
        ).content.decode()
        assert "elsewhere.example" not in body
        edit = reverse("n26-edit-fighter", args=[crew["leader"].pk])
        assert f'name="back" value="{edit}"' in body
        assert restore_url(gang, line) in body

    @pytest.mark.parametrize(
        "route", ("n26-edit-fighter", "n26-equip", "n26-fighter-options")
    )
    def test_a_tally_updates_only_the_edit_screens_dismissed_choices_card(
        self, client, owner, gang, crew, route
    ):
        from n26.core.operations import operation
        from n26.library.authoring import create_counter

        client.force_login(owner)
        miniature = crew["leader"]
        line = sheet_slots(gang)["Sorrow: Archetype"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        with operation(gang, actor=owner) as op:
            counter = op.assign(create_counter("Review tally"), miniature=miniature)
        here = reverse(route, args=[miniature.pk])
        shown = f"{here}?dismissed=show"
        page = client.get(shown)
        assert page.status_code == 200
        assert (restore_url(gang, line) in page.content.decode()) == (
            route == "n26-edit-fighter"
        )

        response = client.post(
            reverse("n26-tally", args=[counter.pk]),
            {"change": "1", "back": shown},
            headers={"HX-Request": "true"},
        )
        assert response.status_code == 200
        body = response.content.decode()
        assert (restore_url(gang, line) in body) == (route == "n26-edit-fighter")
        assert ('id="n26-dismissed-choices"' in body) == (route == "n26-edit-fighter")
        assert f'name="back" value="{shown}"' in body
        assert dismissed_keys(gang) == {line.key}

    @pytest.mark.parametrize("htmx", (False, True))
    def test_buying_and_selling_keep_dismissed_model_choices_off_the_card(
        self, client, owner, gang, crew, htmx
    ):
        from urllib.parse import parse_qs, urlsplit

        from bs4 import BeautifulSoup

        from n26.core.operations import operation
        from n26.library.authoring import create_wargear, create_weapon

        client.force_login(owner)
        miniature = crew["leader"]
        line = sheet_slots(gang)["Sorrow: Archetype"]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        knife = create_wargear("Knife", price=10)
        collection = create_collection("Equipment", entries=[knife])
        weapon = create_weapon("Autogun", price=5, profiles=[("", 0)])
        with operation(gang, actor=owner) as op:
            op.assign(collection, gang=gang)
            gun = op.buy(miniature, thing=weapon, paid=5)
        here = reverse("n26-equip", args=[miniature.pk])
        shown = f"{here}?list={collection.pk}&dismissed=show"
        from n26.tests.test_react_helpers import equip_props

        props = equip_props(client.get(shown))
        action = props["action"]
        assert parse_qs(urlsplit(action).query)["dismissed"] == ["show"]

        headers = {"HX-Request": "true"} if htmx else {}
        response = client.post(
            action,
            {"request_key": str(uuid4()), "thing": f"library.wargear:{knife.pk}"},
            headers=headers,
        )
        if not htmx:
            assert response.url == shown
            response = client.get(response.url)
        assert response.status_code == 200
        assert restore_url(gang, line) not in response.content.decode()

        bought = Assignment.objects.get(miniature=miniature, wargear=knife)
        dialog = equip_props(client.get(f"{shown}&sell={bought.pk}"))["dialog"]
        assert dialog["action"] == reverse("n26-sell", args=[bought.pk])
        assert dialog["dismissed"] == "show"
        data = {"list": str(collection.pk), "dismissed": dialog["dismissed"]}
        response = client.post(dialog["action"], data, headers=headers)
        if not htmx:
            assert response.url == shown
            response = client.get(response.url)
        else:
            assert response["HX-Replace-Url"] == shown
        assert response.status_code == 200
        assert restore_url(gang, line) not in response.content.decode()
        if htmx:
            page = BeautifulSoup(response.content, "html.parser")
            accessory_form = page.find(
                "form", action=reverse("n26-accessorise", args=[gun.pk])
            )
            assert (
                accessory_form.find("input", attrs={"name": "dismissed"})["value"]
                == "show"
            )
        else:
            weapons = equip_props(response)["model"]["card"]["weapons"]
            target = next(
                weapon["accessorise"]["target"]
                for weapon in weapons
                if weapon["name"] == "Autogun"
            )
            assert parse_qs(urlsplit(target).query)["dismissed"] == ["show"]
        assert dismissed_keys(gang) == {line.key}
        assert_reconciled(gang)

    @pytest.mark.parametrize("screen", ("edit", "gang"))
    def test_equipment_dialogs_keep_dismissed_choices_on_their_edit_pages(
        self, client, owner, gang, crew, screen
    ):
        from urllib.parse import parse_qs, urlsplit

        from bs4 import BeautifulSoup

        from n26.core.operations import operation
        from n26.library.authoring import create_wargear

        client.force_login(owner)
        miniature = crew["leader"]
        line = sheet_slots(gang)[
            "Sorrow: Archetype" if screen == "edit" else "Affiliation"
        ]
        client.post(dismiss_url(gang, line), {"request_key": str(uuid4())})
        knife = create_wargear("Knife", price=10)
        with operation(gang, actor=owner) as op:
            bought = op.buy(
                miniature if screen == "edit" else gang.stash, thing=knife, paid=10
            )
        here = (
            reverse("n26-edit-fighter", args=[miniature.pk])
            if screen == "edit"
            else reverse("n26-gang", args=[gang.pk])
        )
        shown = f"{here}?dismissed=show" if screen == "edit" else here
        page = BeautifulSoup(client.get(shown).content, "html.parser")
        # Stash action links are in React host props rather than server-rendered
        # anchors.
        hrefs = [link["href"] for link in page.find_all("a", href=True)] + [
            item["href"]
            for host in page.select('[data-react-name="action-menu"]')
            for item in json.loads(page.find(id=host["data-react-props"]).string)[
                "items"
            ]
        ]
        if screen == "edit":
            props = fighter_edit_props(client.get(shown))
            hrefs += [
                action["target"]
                for row in props["card"]["details"]
                for part in row["parts"]
                for item in part.get("lines", [])
                for action in item.get("actions", [])
            ]
        else:
            props = island_props(str(page), "gang-sheet")
            hrefs.extend(
                item["href"]
                for group in props["stash"]
                for line in group["lines"]
                if line["menu"]
                for item in line["menu"]["items"]
            )
        sell = next(
            href
            for href in hrefs
            if parse_qs(urlsplit(href).query).get("sell") == [str(bought.pk)]
        )
        assert parse_qs(urlsplit(sell).query).get("dismissed", []) == (
            ["show"] if screen == "edit" else []
        )

        for htmx in (False, True):
            headers = {"HX-Request": "true"} if htmx else {}
            response = client.get(sell, headers=headers)
            assert response.status_code == 200
            if not htmx:
                assert (restore_url(gang, line) in response.content.decode()) == (
                    screen == "edit"
                )
                if screen == "edit":
                    dialog = fighter_edit_props(response)["equipmentDialog"]
                    assert dialog["cancel_url"] == shown
                    assert dialog["dismissed"] == "show"
                    continue
            page = BeautifulSoup(response.content, "html.parser")
            form = page.find("form", action=reverse("n26-sell", args=[bought.pk]))
            assert form is not None
            data = {
                field["name"]: field.get("value", "")
                for field in form.find_all("input", type="hidden")
            }
            assert data.get("dismissed", "") == ("show" if screen == "edit" else "")
            assert not form.has_attr("hx-post")
        response = client.post(form["action"], data)
        assert response.status_code == 302
        assert response.url == shown
        assert (
            restore_url(gang, line) in client.get(response.url).content.decode()
        ) == (screen == "edit")
        if screen == "gang":
            assert (
                restore_url(gang, line)
                in client.get(dismissed_tab(gang)).content.decode()
            )
        assert dismissed_keys(gang) == {line.key}
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_a_row_left_behind_by_a_sold_carrier_can_still_be_taken_off(
        self, client, owner, gang, crew
    ):
        client.force_login(owner)
        DismissedOffer.objects.create(gang=gang, slot_key="nobody:nothing:none")
        response = client.post(
            reverse("n26-restore-offer", args=[gang.pk, "nobody:nothing:none"]),
            {"request_key": str(uuid4())},
        )
        assert response.status_code == 302
        assert dismissed_keys(gang) == set()

    def test_a_stranger_is_not_shown_them_however_they_ask(
        self, client, gang, crew, django_user_model
    ):
        line = sheet_slots(gang)["Affiliation"]
        DismissedOffer.objects.create(gang=gang, slot_key=line.key)
        client.force_login(django_user_model.objects.create_user("reader"))
        body = sheet_body(client, gang, dismissed="show")
        assert "Affiliation" not in body
        assert "Dismissed choices" not in body


class TestWhatItCosts:
    @pytest.mark.parametrize("roster_size", [2], indirect=True)
    def test_the_dismissed_tab_does_not_load_fighters_or_grow_with_the_roster(
        self, client, owner, gang, crew, profiles
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(owner)

        def queries():
            with CaptureQueriesContext(connection) as captured:
                response = client.get(dismissed_tab(gang))
            assert response.status_code == 200
            return [query["sql"] for query in captured]

        queries()
        before = queries()
        for name in ("Ash", "Kite"):
            hire_with_option(gang, profiles["leader"], name)
        for label, line in sheet_slots(gang).items():
            if label in {"Affiliation", "Favoured set", "Ash: Archetype"}:
                DismissedOffer.objects.create(gang=gang, slot_key=line.key)
        after = queries()
        assert len(after) == len(before)
        assert not any('FROM "n26_miniature"' in sql for sql in after)

    @pytest.mark.parametrize("roster_size", [2], indirect=True)
    def test_the_sheet_pays_one_query_however_many_are_dismissed(
        self, client, owner, gang, crew, profiles, django_assert_num_queries
    ):
        """Fetch gang dismissals once for the entire sheet, keeping query count constant as
        models and dismissals grow.
        """
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(owner)
        url = reverse("n26-gang", args=[gang.pk])

        def queries():
            with CaptureQueriesContext(connection) as captured:
                client.get(url)
            return len(captured)

        # Warm the session and process caches before comparing query counts.
        queries()
        before = queries()
        for name in ("Ash", "Kite"):
            hire_with_option(gang, profiles["leader"], name)
        slots = sheet_slots(gang)
        for label in ("Affiliation", "Ash: Archetype", "Kite: Primary skill"):
            DismissedOffer.objects.create(gang=gang, slot_key=slots[label].key)
        assert queries() == before

    @pytest.mark.parametrize("roster_size", [2], indirect=True)
    def test_the_filter_itself_costs_nothing(
        self, gang, crew, django_assert_num_queries
    ):
        from n26.core.render import hide_dismissed

        sheet = render_gang(gang)
        keys = {line.key for card in sheet.models for line in card.questions}
        with django_assert_num_queries(0):
            hidden = sum(
                hide_dismissed(keys, holder) for holder in (sheet, *sheet.models)
            )
        assert hidden == 2
        assert all(not card.questions for card in sheet.models)

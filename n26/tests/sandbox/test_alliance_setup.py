"""Release drafts can be reviewed in either order with Territory boons."""

from uuid import uuid4

import pytest
from django.apps import apps
from django.core.exceptions import ValidationError
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26 import flags
from n26.core import alliances, gang_actions
from n26.core.alliances import _fighters
from n26.core.campaigns import campaign_operation
from n26.core.group_hire import GroupLine, MemberChoice, resolve_members
from n26.core.hire_workflow import UnavailableHire
from n26.core.models import Campaign
from n26.core.reconcile import assert_reconciled
from n26.library import alliance_setup, asset_actions, standard_content
from n26.library import authoring as a
from n26.library.alliance_catalogue import (
    ALLIES,
    CORE_POWERS,
    GREIM,
    IMPERIAL,
    JUSTICAR,
    KOIRON,
    NAUTICA,
    PSI,
    TY,
)
from n26.library.alliance_slot import HOUSE
from n26.library.core_campaign import seed_core_campaign
from n26.library.gang_action_content import definition
from n26.library.models import (
    Action,
    AllianceOffer,
    AllianceTerms,
    FighterGroup,
    GangType,
    Pickable,
    Profile,
    Slot,
)
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import choose, found_campaign, found_gang, join_campaign

pytestmark = pytest.mark.django_db


@pytest.fixture
@library_setup
def library(default_pack):
    FeatureFlag.objects.create(slug=flags.ALLIANCES, availability=Availability.EVERYONE)
    standard_content._create_model_characteristics()
    standard_content._create_subtypes()
    standard_content._create_skills()
    standard_content._create_lasting_effect_tables()
    for name in sorted({ally.strong_with for ally in ALLIES}):
        a.create_gang_type(name)
    return default_pack


def equip(*allies):
    names = {
        item
        for ally in allies
        for fighter in ally.delegation
        for loadout in (fighter.kit, *fighter.sets)
        for item in loadout
    }
    for name in sorted(names):
        if name in {
            "Refractor field",
            "Cult icon",
            "Bio-booster",
            "Respirator",
            "Stimm-slug stash",
            "Medi skull",
            "Gun skull",
            "Slaved sensor skulls",
            "Hazard suit",
        }:
            a.create_wargear(name)
        else:
            a.create_weapon(name, profiles=[("Attack", 0)])


def terms(ally):
    return AllianceTerms.objects.get(pick__name=ally.name)


def choose_members(ally):
    """Use a different equipment option for each copy of the same fighter."""
    return [
        {
            "line": fighter["line"],
            "ordinal": fighter["ordinal"],
            "options": [
                group["options"][fighter["ordinal"] - 1]["key"]
                for group in fighter["groups"]
                if group["offersChoice"]
            ],
        }
        for fighter in ally["fighters"]
    ]


def test_foundations_reuse_the_imperial_house_and_its_free_selection(library, owner):
    seed_core_campaign(apps)
    asset_actions.create()
    slot = Slot.objects.get(name=asset_actions.ALLIANCE)
    house = Pickable.objects.get(name=HOUSE)
    a.revise(house, name="The Imperial House")
    campaign = found_campaign(
        "Sunrise", asset_actions._territory().campaign_type, owner=owner
    )
    gang = found_gang(
        "Watch",
        GangType.objects.get(name=IMPERIAL.strong_with),
        owner=owner,
        budget=500,
    )
    membership = join_campaign(gang, campaign)
    selection = choose(membership.type_carrier, house, slot=slot)
    entry = selection.ledger_entry
    equip(*ALLIES)
    result = alliance_setup.install()
    assert result.created == [ally.name for ally in ALLIES], result.review
    assert alliance_setup.check() == (len(ALLIES), len(ALLIES))
    assert asset_actions.check() == (3, 4)
    asset_actions.create()
    assert alliance_setup.install().preserved == result.created
    house.refresh_from_db()
    assert house.name == "The Imperial House"
    assert not Pickable.objects.filter(name=HOUSE).exists()
    assert (
        AllianceTerms.objects.get(pick=house)
        .rules.get(name="Imperial Appointment")
        .action.foundation_key
        == asset_actions.TITHE
    )
    selection.refresh_from_db()
    assert selection.pickable == house
    assert selection.ledger_entry == entry
    assert selection.ledger_entry.paid == 0
    assert not membership.agreements.exists()
    assert_reconciled(gang)


def test_foundations_do_not_guess_between_two_imperial_house_picks(library):
    seed_core_campaign(apps)
    asset_actions.create()
    house = Pickable.objects.get(name=HOUSE)
    a.create_pickable("The Imperial House", house.slot_type)
    assert asset_actions.check() == (2, 4)
    with pytest.raises(ValidationError, match="Imperial House"):
        asset_actions.create()
    with pytest.raises(ValidationError, match="Imperial House"):
        alliance_setup.install()
    assert not AllianceOffer.objects.exists()


def test_foundations_exclude_ambiguous_house_terms_from_progress(library):
    seed_core_campaign(apps)
    asset_actions.create()
    equip(IMPERIAL)
    alliance_setup.install(allies=(IMPERIAL,))
    assert alliance_setup.check() == (1, len(ALLIES))
    original = terms(IMPERIAL)
    duplicate = a.create_pickable("The Imperial House", original.pick.slot_type)
    a.create_alliance_terms(duplicate, original.tithe, group=original.group)
    assert alliance_setup.check() == (0, len(ALLIES))


def test_foundations_resume_three_drafts_with_six_existing_choices(
    library, owner, client
):
    seed_core_campaign(apps)
    asset_actions.create()
    equip(*ALLIES)
    slot = Slot.objects.get(name=asset_actions.ALLIANCE)
    a.revise(Pickable.objects.get(name=HOUSE), name="The Imperial House")
    plural = a.create_pickable("Justicar Courts", slot.slot_type)
    a.add_picklist_member(slot.picklist, plural)
    drafts = (PSI, IMPERIAL, JUSTICAR)
    members = {}
    for ally in ALLIES:
        if ally not in drafts:
            pick = a.create_pickable(ally.name, slot.slot_type)
            members[ally.name] = a.add_picklist_member(slot.picklist, pick)
    alliance_setup.install(allies=drafts)
    assert alliance_setup.check() == (3, 9)
    before = set(AllianceTerms.objects.values_list("pk", flat=True))
    owner.is_staff = True
    owner.save()
    client.force_login(owner)
    response = client.post(
        reverse("authoring-foundations"), {"create": alliance_setup.KEY}, follow=True
    )
    assert response.status_code == 200
    assert alliance_setup.check() == (9, 9)
    assert "Staged 6 alliances" in response.content.decode()
    assert before <= set(AllianceTerms.objects.values_list("pk", flat=True))
    house = AllianceTerms.objects.get(pick__name="The Imperial House")
    assert not house.reserves_pick
    for name, member in members.items():
        member.refresh_from_db()
        assert member.staged
        assert member.pickable.name == name
        draft = AllianceTerms.objects.get(pick=member.pickable)
        assert draft.staged and draft.reserves_pick
    assert set(
        slot.picklist.available_members().values_list("pickable__name", flat=True)
    ) == {"The Imperial House", "Justicar Courts"}
    assert alliance_setup.install().preserved == [ally.name for ally in ALLIES]


def test_incomplete_setup_does_not_withdraw_an_existing_choice(library):
    seed_core_campaign(apps)
    asset_actions.create()
    slot = Slot.objects.get(name=asset_actions.ALLIANCE)
    pick = a.create_pickable(NAUTICA.name, slot.slot_type)
    member = a.add_picklist_member(slot.picklist, pick)
    result = alliance_setup.install(allies=(NAUTICA,))
    assert "Needle pistol" in result.review[NAUTICA.name]
    member.refresh_from_db()
    assert not member.staged
    assert not pick.modifiers.exists()
    assert not AllianceTerms.objects.exists()


def test_existing_choices_in_use_or_with_effects_stay_untouched(library, owner):
    seed_core_campaign(apps)
    asset_actions.create()
    equip(KOIRON, NAUTICA)
    slot = Slot.objects.get(name=asset_actions.ALLIANCE)
    used = a.create_pickable(KOIRON.name, slot.slot_type)
    custom = a.create_pickable(NAUTICA.name, slot.slot_type)
    for pick in (used, custom):
        a.add_picklist_member(slot.picklist, pick)
    a.modifier("Custom rule", a.targets_gang_alone(), a.ef_adds(slot), attach_to=custom)
    campaign = found_campaign(
        "Sunrise", asset_actions._territory().campaign_type, owner=owner
    )
    gang = found_gang(
        "Watch", GangType.objects.get(name=KOIRON.strong_with), owner=owner, budget=500
    )
    membership = join_campaign(gang, campaign)
    selection = choose(membership.type_carrier, used, slot=slot)
    result = alliance_setup.install(allies=(KOIRON, NAUTICA))
    assert set(result.review) == {KOIRON.name, NAUTICA.name}
    assert not AllianceTerms.objects.exists()
    assert slot.picklist.available_members().count() == 3
    selection.refresh_from_db()
    assert selection.pickable == used
    assert not used.modifiers.exists()
    assert custom.modifiers.count() == 1
    assert_reconciled(gang)


@pytest.mark.parametrize("source", ["modifier", "default"])
def test_existing_grants_do_not_acquire_paid_benefits(library, source):
    seed_core_campaign(apps)
    asset_actions.create()
    equip(KOIRON)
    slot = Slot.objects.get(name=asset_actions.ALLIANCE)
    pick = a.create_pickable(KOIRON.name, slot.slot_type)
    member = a.add_picklist_member(slot.picklist, pick)
    gang_type = GangType.objects.get(name=KOIRON.strong_with)
    hidden = a.create_slot(
        "Granted alliance",
        slot.slot_type,
        slot.picklist,
        assigned_to="gang",
        hidden=True,
        allow_dismissal=False,
    )
    if source == "modifier":
        a.modifier(
            "Grant ally",
            a.targets_gang_alone(),
            a.ef_adds(hidden, with_pick=pick),
            attach_to=gang_type,
        )
    else:
        a.add_built_in(gang_type, hidden, default_pickable=pick)
    assert not pick.assignments.exists()
    result = alliance_setup.install(allies=(KOIRON,))
    assert KOIRON.name in result.review
    member.refresh_from_db()
    assert not member.staged
    assert not pick.modifiers.exists()
    assert not AllianceTerms.objects.exists()


def test_stale_membership_edit_cannot_offer_new_grants_for_free(library, owner):
    from n26.core.alliance_display import ordinary_picklist_members
    from n26.core.operations import Refusal

    seed_core_campaign(apps)
    asset_actions.create()
    equip(KOIRON)
    slot = Slot.objects.get(name=asset_actions.ALLIANCE)
    pick = a.create_pickable(KOIRON.name, slot.slot_type)
    member = a.add_picklist_member(slot.picklist, pick)
    campaign = found_campaign(
        "Sunrise", asset_actions._territory().campaign_type, owner=owner
    )
    gang = found_gang(
        "Watch", GangType.objects.get(name=KOIRON.strong_with), owner=owner, budget=500
    )
    anchor = join_campaign(gang, campaign).type_carrier
    assert alliance_setup.install(allies=(KOIRON,)).created == [KOIRON.name]
    # The editor read the member before setup and saves the whole row afterwards.
    a.revise(member, position=42)
    with pytest.raises(Refusal, match="alliance"):
        choose(anchor, pick, slot=slot)
    assert (
        not ordinary_picklist_members([slot.picklist_id], include_staged=True)
        .filter(pickable=pick)
        .exists()
    )
    assert_reconciled(gang)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("first", ["setup", "selection", "edit", "restore"])
def test_setup_serializes_with_free_selections_and_staff_edits(library, owner, first):
    from concurrent.futures import ThreadPoolExecutor
    from queue import Queue
    from time import monotonic, sleep

    from django.db import close_old_connections, connection, transaction

    from n26.core.operations import Refusal

    seed_core_campaign(apps)
    asset_actions.create()
    equip(KOIRON)
    slot = Slot.objects.get(name=asset_actions.ALLIANCE)
    pick = a.create_pickable(KOIRON.name, slot.slot_type)
    a.add_picklist_member(slot.picklist, pick)
    archived = None
    if first == "restore":
        other = a.create_picklist("Other allies", slot.slot_type)
        archived = a.add_picklist_member(other, pick, archived=True)
        assert KOIRON.name in alliance_setup.install(allies=(KOIRON,)).review
    campaign = found_campaign(
        "Sunrise", asset_actions._territory().campaign_type, owner=owner
    )
    gang = found_gang(
        "Watch", GangType.objects.get(name=KOIRON.strong_with), owner=owner, budget=500
    )
    anchor = join_campaign(gang, campaign).type_carrier
    worker_pid = Queue()

    def install():
        return alliance_setup.install(allies=(KOIRON,))

    def select_free():
        return choose(anchor, pick, slot=slot)

    def second():
        close_old_connections()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                worker_pid.put(cursor.fetchone()[0])
            return select_free() if first == "setup" else install()
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            if first == "setup":
                assert install().created == [KOIRON.name]
            elif first == "edit":
                a.revise(pick, rating_contribution=25)
            elif archived is not None:
                a.revise(archived, archived=False)
            else:
                select_free()
            pending = pool.submit(second)
            pid = worker_pid.get(timeout=10)
            deadline = monotonic() + 10
            while not pending.done() and monotonic() < deadline:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_backend_pid() = ANY(pg_blocking_pids(%s))", [pid]
                    )
                    if cursor.fetchone()[0]:
                        break
                sleep(0.01)
            else:
                pytest.fail("The second writer did not wait for the first.")
        if first == "setup":
            with pytest.raises(Refusal, match="alliance"):
                pending.result(timeout=10)
            assert not pick.assignments.exists()
        else:
            assert KOIRON.name in pending.result(timeout=10).review
            assert not pick.modifiers.exists()
            assert not AllianceTerms.objects.exists()
    assert_reconciled(gang)


def test_all_drafts_reuse_boons_and_never_overwrite_staff_edits(library, owner):
    seed_core_campaign(apps)
    asset_actions.create()
    slot = Slot.objects.get(name=asset_actions.ALLIANCE)
    house = Pickable.objects.get(name=HOUSE)
    boon = Action.objects.get(foundation_key=asset_actions.TITHE)
    equip(*ALLIES)
    result = alliance_setup.install()
    assert result.created == [ally.name for ally in ALLIES], result.review
    assert not result.review
    offer = AllianceOffer.objects.get(slot=slot)
    assert offer.staged and terms(IMPERIAL).pick == house
    assert terms(IMPERIAL).rules.get(name="Imperial Appointment").action == boon
    assert terms(IMPERIAL).inputs.get().purpose == "appointment"
    assert all(row.staged for row in AllianceTerms.objects.all())
    assert list(
        slot.picklist.available_members().values_list("pickable", flat=True)
    ) == [house.pk]
    assert (
        Profile.objects.filter(
            category__section__name="Allies", hireable=False, price=0
        ).count()
        == 20
    )
    assert (
        terms(KOIRON).group.lines.get(profile__name="Frateris Bodyguard").quantity == 2
    )
    assert terms(KOIRON).inputs.get().slot.picklist.available_members().count() == 2
    assert terms(TY).inputs.get(kind="slot").target == terms(TY).inputs.get(
        kind="fighter"
    )
    assert terms(PSI).inputs.get().purpose == "awakening"
    for ally in (PSI, TY):
        assert terms(ally).inputs.get(kind="fighter").profile_type.name == "Fighter"
    assert (
        tuple(power.name for power in terms(PSI).inputs.get().awakening_powers())
        == CORE_POWERS
    )
    assert alliance_setup.check() == (9, 9)

    levy = terms(NAUTICA).rules.get(name="Water Levies").action
    assert levy == terms(IMPERIAL).rules.get(name="Imperial Tax").action
    levy_definition = definition(levy)
    assert gang_actions.applies(
        levy_definition, result="won", participant_roles=[offer.delegate_role_id]
    )
    assert gang_actions.resolve(levy_definition, gross=6, faces=[3]).credits == -6
    pride = terms(GREIM).rules.get(name="Martial Pride")
    service = definition(pride.action)
    assert pride.timing == "before_post_cycle_actions"
    assert service["timing"] == "wrap_up"
    assert not gang_actions.applies(service, result="lost")
    assert gang_actions.applies(
        service, result="lost", participant_roles=[offer.delegate_role_id]
    )
    assert gang_actions.resolve(service).reminder
    assert (
        gang_actions.resolve(
            definition(terms(JUSTICAR).rules.get(name="Cut off the Head").action),
            faces=[1, 3],
        ).credits
        == 40
    )
    a.revise(terms(KOIRON), tithe=270)
    again = alliance_setup.install()
    assert again.preserved == result.created
    assert terms(KOIRON).tithe == 270
    assert Action.objects.filter(foundation_key="alliance-levy").count() == 1
    assert asset_actions.check() == (3, 4)

    gang = found_gang(
        "Test gang", GangType.objects.get(name="Delaque"), owner=owner, budget=400
    )
    for ally, size in ((PSI, 3), (TY, 2)):
        row = terms(ally)
        a.put_live(row.group)
        a.put_live(row)
        groups = _fighters(gang, row)[0]["groups"]
        powers = [g["options"] for g in groups if g["offersChoice"]]
        assert len(powers) == size
        assert len({g[0]["exclusivePickKeys"][0] for g in powers}) == size
        fighter = row.group.lines.first().profile
        bad = tuple(
            next(option["key"] for option in g if option["name"] == "Force Blast")
            for g in powers
        )
        with pytest.raises(UnavailableHire):
            resolve_members(
                [GroupLine("seer", fighter, 1)], [MemberChoice("seer", 1, bad)]
            )


def test_alliance_first_without_territories_and_missing_kit_is_repairable(
    library, owner
):
    equip(KOIRON)
    result = alliance_setup.install(allies=(KOIRON, NAUTICA))
    assert result.created == [KOIRON.name], result.review
    assert "Needle pistol" in result.review[NAUTICA.name]
    assert not FighterGroup.objects.filter(name=NAUTICA.group).exists()
    assert not Pickable.objects.filter(name=NAUTICA.name).exists()
    offer = AllianceOffer.objects.get()
    seed_core_campaign(apps)
    asset_actions.create()
    assert Slot.objects.get(name=asset_actions.ALLIANCE) == offer.slot
    equip(NAUTICA)
    result = alliance_setup.install(allies=(KOIRON, NAUTICA))
    assert result.created == [NAUTICA.name], result.review
    assert result.preserved == [KOIRON.name]
    row = terms(KOIRON)
    a.put_live(row.group)
    a.put_live(row)
    a.put_live(row.pick.listed_on.get())
    a.put_live(offer)
    gang = found_gang(
        "Parish", GangType.objects.get(name="Cawdor"), owner=owner, budget=500
    )
    campaign = found_campaign(
        "Sector", asset_actions._territory().campaign_type, owner=owner
    )
    join_campaign(gang, campaign)
    with campaign_operation(campaign, actor=owner) as op:
        op.set_status(Campaign.Status.IN_PROGRESS)
    gang.refresh_from_db()
    (ally,) = alliances.page(gang, owner)["allies"]
    assert ally["strong"] and ally["name"] == KOIRON.name
    question = row.inputs.get()
    relic = question.slot.picklist.available_members().first()
    choices = {str(question.pk): [str(relic.pickable_id)]}
    members = choose_members(ally)
    assert members[1]["options"] != members[2]["options"]
    quote = alliances.review(gang, owner, ally["key"], choices, members)
    assert quote["complete"]
    result = alliances.submit(
        gang,
        owner,
        request_key=uuid4(),
        intent="form_and_hire",
        ally=ally["key"],
        choices=choices,
        members=members,
        revision=quote["revision"],
    )
    gang.refresh_from_db()
    assert gang.credits == gang.rating == 250
    assert alliances.delegates(result.agreement).count() == 3
    (grant,) = gang_actions.grants(gang, "wrap_up")
    assert grant.action_id == str(row.rules.get(side="drawback").action_id)
    assert_reconciled(gang)


def test_foundations_stages_available_allies_and_reports_missing_kit(
    library, owner, client
):
    owner.is_staff = True
    owner.save()
    client.force_login(owner)
    equip(KOIRON)
    page = reverse("authoring-foundations")
    response = client.post(page, {"create": alliance_setup.KEY}, follow=True)
    assert response.status_code == 200
    assert terms(KOIRON).staged
    content = response.content.decode()
    assert "Staged 1 alliance" in content
    assert "Needle pistol" in content


def test_existing_slot_name_conflict_writes_nothing(library):
    a.create_slot_type(asset_actions.ALLIANCE)
    with pytest.raises(ValidationError, match="Review"):
        alliance_setup.install()
    assert not AllianceOffer.objects.exists()
    assert not Pickable.objects.filter(name=alliance_setup.ROLE).exists()


def test_justicar_court_hires_five_with_independent_bailiff_kits(library, owner):
    seed_core_campaign(apps)
    asset_actions.create()
    equip(JUSTICAR)
    result = alliance_setup.install(allies=[JUSTICAR])
    assert result.created == [JUSTICAR.name], result.review
    row = terms(JUSTICAR)
    assert row.rules.filter(
        name="Summary Judgement", timing="battle", action=None
    ).exists()
    group = row.group
    assert list(group.lines.values_list("profile__name", "quantity")) == [
        ("Magistrate", 1),
        ("Executioner", 1),
        ("Bailiff", 3),
    ]
    bailiffs = group.lines.get(profile__name="Bailiff")
    kits = {
        str(option.pk): str(option.default_set_id)
        for option in bailiffs.profile.options.all()
    }
    assert len(kits) == 3
    a.put_live(group)
    a.put_live(row)
    a.put_live(row.pick.listed_on.get())
    a.put_live(AllianceOffer.objects.get())

    again = alliance_setup.install(allies=[JUSTICAR])
    assert again.preserved == [JUSTICAR.name]
    assert not again.created and not again.review
    assert terms(JUSTICAR).group == group
    assert group.lines.count() == 3
    gang = found_gang(
        "Watch",
        GangType.objects.get(name=JUSTICAR.strong_with),
        owner=owner,
        budget=500,
    )
    campaign = found_campaign(
        "Precinct", asset_actions._territory().campaign_type, owner=owner
    )
    join_campaign(gang, campaign)
    with campaign_operation(campaign, actor=owner) as op:
        op.set_status(Campaign.Status.IN_PROGRESS)
    gang.refresh_from_db()
    (ally,) = alliances.page(gang, owner)["allies"]
    assert ally["name"] == JUSTICAR.name and ally["strong"]
    members = choose_members(ally)
    assert len(members) == 5
    selected = {
        member["ordinal"]: kits[member["options"][0]]
        for member in members
        if member["line"] == str(bailiffs.pk)
    }
    assert set(selected) == {1, 2, 3}
    assert len(set(selected.values())) == 3
    quote = alliances.review(gang, owner, ally["key"], {}, members)
    assert quote["complete"] and len(quote["profiles"]) == 5
    command = alliances.submit(
        gang,
        owner,
        request_key=uuid4(),
        intent="form_and_hire",
        ally=ally["key"],
        choices={},
        members=members,
        revision=quote["revision"],
    )
    gang.refresh_from_db()
    assert gang.credits == 300
    assert alliances.delegates(command.agreement).count() == 5
    hires = command.agreement.source.group_intake.members.filter(line=bailiffs)
    assert {
        hire.ordinal: hire.starting_kit["sets"][0]["id"] for hire in hires
    } == selected
    assert_reconciled(gang)


def test_damaged_awakening_pool_cannot_be_published(library):
    equip(PSI)
    alliance_setup.install(allies=[PSI])
    row = terms(PSI)
    a.put_live(row.group)
    choice = row.inputs.get()
    first, second, *_ = choice.power_picklist.available_members()
    a.revise(second, position=first.position)
    with pytest.raises(ValidationError, match="different positions"):
        a.put_live(row)
    a.revise(second, position=first.position + 1)
    a.revise(second.pickable, archived=True)
    with pytest.raises(ValidationError, match="six powers"):
        a.put_live(row)
    a.revise(second.pickable, archived=False)
    grant = first.pickable.modifiers.get()
    a.attach_modifiers_to(second.pickable, [grant])
    with pytest.raises(ValidationError, match="one different power"):
        a.put_live(row)
    row.refresh_from_db()
    assert row.staged

"""The campaign's offered pick controls a single payment and delegation."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from gyrinx.site.models import Availability, FeatureFlag
from n26 import flags
from n26.core import alliances
from n26.core.campaigns import campaign_operation
from n26.core.models import (
    AllianceAgreement,
    Assignment,
    Campaign,
    GroupIntake,
    LedgerEvent,
)
from n26.core.operations import Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.library import authoring as a
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import found_campaign, found_gang, join_campaign

pytestmark = pytest.mark.django_db


@library_setup
def build_alliance(
    owner,
    gang_type,
    person_type,
    campaign_type,
    *,
    prefix="Harbour",
    budget=500,
    arbitrator=None,
    group=True,
    strong=True,
):
    for flag in (
        flags.ALLIANCES,
        flags.HIRE_POLICIES,
        flags.FIGHTER_GROUPS,
        flags.GROUP_INTAKES,
        flags.DEPARTURES,
    ):
        FeatureFlag.objects.get_or_create(
            slug=flag, defaults={"availability": Availability.EVERYONE}
        )
    gang = found_gang(f"{prefix} watch", gang_type, owner=owner, budget=budget)
    campaign = found_campaign(
        f"{prefix} campaign", campaign_type, owner=arbitrator or owner
    )
    membership = join_campaign(gang, campaign)
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.set_status(Campaign.Status.IN_PROGRESS)

    role_type = a.create_slot_type(f"{prefix} role")
    role = a.create_pickable(f"{prefix} delegate", role_type)
    roles = a.create_picklist(f"{prefix} roles", role_type, members=[role])
    role_slot = a.create_slot(
        f"{prefix} role", role_type, roles, hidden=True, allow_dismissal=False
    )
    from n26.library.models import Slot
    from n26.library.standard_content import STANDARD_CONTENT

    STANDARD_CONTENT["lasting-effect-tables"].create()
    injury = Slot.objects.get(name="Delegation Lasting Injury")
    a.modifier(
        f"{prefix} casualties", a.targets_model(), a.ef_adds(injury), attach_to=role
    )
    a.hire_policy(
        role,
        prevent_departure=True,
        prevent_equipment_changes=True,
        prevent_xp=True,
        prevent_post_cycle_actions=True,
    )
    escort = profile = line = None
    weapons = []
    members = []
    if group:
        profile = a.create_profile(
            f"{prefix} guard", person_type, gang_type, price=100, hireable=False
        )
        stats = {"movement": 5, "weapon_skill": 4, "toughness": 3}
        fields = {
            stat.field_name
            for stat in profile.statline_type.stats.select_related("stat")
        }
        a.set_statline(
            profile, **{key: value for key, value in stats.items() if key in fields}
        )
        for name in ("rifle", "pistol"):
            weapon = a.create_weapon(f"{prefix} {name}", profiles=[("Attack", 0)])
            weapons.append(a.offer_option(profile, weapon.name, price=0, thing=weapon))
        escort = a.create_fighter_group(f"{prefix} escort")
        line = a.add_fighter_group_line(escort, profile, quantity=2)
        a.put_live(escort)
        members = [
            {"line": str(line.pk), "ordinal": i, "options": [str(option.pk)]}
            for i, option in enumerate(weapons, 1)
        ]
    kind = a.create_slot_type(f"{prefix} alliance")
    pick = a.create_pickable(f"{prefix} guild", kind)
    allies = a.create_picklist(f"{prefix} allies", kind, members=[pick])
    slot = a.create_slot(
        f"{prefix} alliance", kind, allies, assigned_to="gang", min_picks=0
    )
    terms = a.create_alliance_terms(
        pick, 250, group=escort, strong_with=[gang_type] if strong else []
    )
    relic_type = a.create_slot_type(f"{prefix} relic")
    relic = a.create_pickable(f"{prefix} medallion", relic_type)
    alternative = a.create_pickable(f"{prefix} lantern", relic_type)
    relics = a.create_picklist(
        f"{prefix} relics", relic_type, members=[relic, alternative]
    )
    relic_slot = a.create_slot(
        f"{prefix} relic", relic_type, relics, assigned_to="gang"
    )
    a.modifier(
        f"{prefix} relic", a.targets_gang(), a.ef_adds(relic_slot), attach_to=pick
    )
    question = a.add_alliance_input(terms, "Choose a relic", "slot", slot=relic_slot)
    a.add_alliance_rule(terms, "benefit", "Guild relic", "Keep the relic while allied.")
    a.add_alliance_rule(
        terms,
        "drawback",
        "Return the relic",
        "Give it back when the alliance ends.",
        timing="exit",
    )
    a.put_live(terms)
    offer = a.create_alliance_offer(slot, role_slot, role)
    a.put_live(offer)
    a.modifier(
        f"{prefix} charter", a.targets_gang(), a.ef_adds(slot), attach_to=campaign_type
    )
    anchor = membership.type_carrier
    gang.refresh_from_db()
    return SimpleNamespace(
        gang=gang,
        campaign=campaign,
        membership=membership,
        offer=offer,
        terms=terms,
        pick=pick,
        slot=slot,
        anchor=anchor,
        role=role,
        profile=profile,
        group=escort,
        line=line,
        weapons=weapons,
        question=question,
        relic=relic,
        alternative=alternative,
        choices={str(question.pk): [str(relic.pk)]},
        members=members,
    )


@library_setup
def build_awakening(deal, *, prefix="Harbour"):
    from n26.tests.sandbox.actions import hire

    profile = a.create_profile(
        f"{prefix} agent", deal.profile.profile_type, deal.gang.gang_type, price=100
    )
    member = hire(deal.gang, profile, "Anya", paid=0, actor=deal.gang.owner, rating=100)
    subtype = a.create_subtype(f"{prefix} Awakened")
    kind = a.create_slot_type(f"{prefix} discipline")
    picks = [
        a.create_pickable(
            f"{prefix} {name}",
            kind,
            effects=[
                (a.targets_model(), a.ef_adds(a.create_power(f"{prefix} {name}")))
            ],
        )
        for name in ("Lumen", "Sparks", "Echo", "Ghost", "Pulse", "Sonar")
    ]
    pool = a.create_picklist(f"{prefix} powers", kind, members=picks)
    question = a.add_alliance_input(
        deal.terms,
        "Awaken a fighter?",
        "fighter",
        position=1,
        required=False,
        subtype=subtype,
        exclude=True,
        purpose="awakening",
        power_picklist=pool,
    )
    deal.choices[str(question.pk)] = [str(member.pk)]
    deal.gang.refresh_from_db()
    member.refresh_from_db()
    return member


@pytest.fixture
def deal(owner, gang_type, person_type, campaign_type):
    return build_alliance(owner, gang_type, person_type, campaign_type)


def request_for(deal, intent):
    gang = deal.gang
    page = alliances.page(gang, gang.owner)
    (ally,) = page["allies"]
    choices = {} if page["active"] else deal.choices
    members = deal.members if intent in {"form_and_hire", "hire"} else []
    if intent == "break":
        revision = page["active"]["revision"]
    else:
        quote = alliances.review(gang, gang.owner, ally["key"], choices, members)
        assert quote["complete"]
        revision = quote["revision"]
    return dict(
        intent=intent,
        ally=ally["key"],
        choices=choices,
        members=members,
        revision=revision,
        request_key=uuid4(),
    )


def check(gang, credits, rating):
    gang.refresh_from_db()
    assert (gang.credits, gang.rating) == (credits, rating)
    assert_reconciled(gang)


def test_withdrawing_alliance_access_blocks_break_and_replay_under_lock(deal):
    gang = deal.gang
    initial = request_for(deal, "form")
    agreement = alliances.submit(gang, gang.owner, **initial).agreement
    terms = request_for(deal, "break")
    FeatureFlag.objects.filter(slug=flags.ALLIANCES).update(
        availability=Availability.OFF
    )
    for data in (terms, initial):
        with pytest.raises(Refusal, match="not available"):
            alliances.submit(gang, gang.owner, **data)
    agreement.refresh_from_db()
    assert not agreement.ended
    check(gang, 250, 250)


@pytest.mark.parametrize("now", [True, False])
def test_formation_and_exit(deal, now):
    gang = deal.gang
    data = request_for(deal, "form_and_hire" if now else "form")
    created = alliances.submit(gang, gang.owner, **data)
    assert created.agreement.snapshot["ally"]["strong"]
    check(gang, 250, 250)
    count = LedgerEvent.objects.filter(gang=gang).count()
    assert alliances.submit(gang, gang.owner, **data) == created
    assert LedgerEvent.objects.filter(gang=gang).count() == count
    with pytest.raises(Refusal):
        alliances.submit(gang, gang.owner, **(data | {"request_key": uuid4()}))
    assert Assignment.objects.filter(
        gang=gang, pickable=deal.relic, archived=False
    ).exists()
    if not now:
        assert not GroupIntake.objects.filter(gang=gang).exists()
        alliances.submit(gang, gang.owner, **request_for(deal, "hire"))
    check(gang, 250, 250)
    assert alliances.delegates(created.agreement).count() == 2
    assert not alliances.page(gang, gang.owner)["active"]["canRecruit"]
    with pytest.raises(Refusal), operation(gang, actor=gang.owner) as op:
        op.refund(created.agreement.source)
    check(gang, 250, 250)
    data = request_for(deal, "break")
    closed = alliances.submit(gang, gang.owner, **data)
    assert alliances.submit(gang, gang.owner, **data) == closed
    assert not Assignment.objects.filter(
        gang=gang, pickable=deal.relic, archived=False
    ).exists()
    check(gang, 0, 0)
    assert alliances.page(gang, gang.owner)["mode"] == "closed"
    assert not alliances.delegates(created.agreement).exists()


def test_hire_later_requires_a_live_restricted_role(deal, owner):
    from n26.library.models import HirePolicy

    alliances.submit(deal.gang, owner, **request_for(deal, "form"))
    HirePolicy.objects.filter(role=deal.role).update(prevent_xp=False)
    with pytest.raises(Refusal, match="role"):
        request_for(deal, "hire")
    check(deal.gang, 250, 250)


def test_archiving_the_offer_and_terms_returns_the_slot_to_ordinary_use(deal, owner):
    a.revise(deal.offer, archived=True)
    with (
        pytest.raises(Refusal, match="alliance"),
        operation(deal.gang, actor=owner) as op,
    ):
        op.choose(deal.anchor, deal.pick, slot=deal.slot)
    a.revise(deal.terms, archived=True)
    with operation(deal.gang, actor=owner) as op:
        op.choose(deal.anchor, deal.pick, slot=deal.slot)
    assert Assignment.objects.filter(
        chosen_for=deal.anchor, pickable=deal.pick
    ).exists()
    assert not AllianceAgreement.objects.exists()
    check(deal.gang, 500, 0)


def test_rejects_stale_and_generic_choices(deal, owner):
    gang = deal.gang
    with pytest.raises(Refusal), operation(gang, actor=owner) as op:
        op.choose(deal.anchor, deal.pick, slot=deal.slot)
    data = request_for(deal, "form")
    for change in [
        {"revision": "bad"},
        {"choices": {}},
        {"choices": {str(deal.question.pk): [str(deal.alternative.pk)]}},
    ]:
        with pytest.raises(Refusal):
            alliances.submit(gang, owner, **(data | change))
    check(gang, 500, 0)
    assert not AllianceAgreement.objects.exists()

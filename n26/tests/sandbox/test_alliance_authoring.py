"""Staff define alliance offers, dependencies and ordered content."""

import json

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.core.formation_inputs import FighterTargets, HoldingTargets
from n26.flags import ALLIANCES
from n26.library import authoring as a
from n26.library.models import AllianceOffer, AllianceTerms
from n26.tests.fixtures import library_setup
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(client, owner):
    owner.is_staff = True
    owner.save()
    client.force_login(owner)
    return client


@pytest.fixture
@library_setup
def ally(default_pack):
    kind = a.create_slot_type("Alliances")
    return a.create_pickable("River Guild", kind)


@pytest.fixture
def enabled():
    return FeatureFlag.objects.create(
        slug=ALLIANCES, availability=Availability.EVERYONE
    )


@pytest.fixture
def terms(enabled, ally):
    return a.create_alliance_terms(ally, 40)


def detail(terms):
    return reverse("authoring-detail", args=["alliance-terms", terms.pk])


def test_alliance_authoring_is_gated(author, ally):
    index = author.get("/n26/authoring/").content.decode()
    for kind in ("alliance-offer", "alliance-terms", "hire-policy", "fighter-group"):
        assert f"/n26/authoring/{kind}/" not in index
        assert author.get(f"/n26/authoring/{kind}/").status_code == 404
        assert author.get(f"/n26/authoring/{kind}/new/").status_code == 404
    with pytest.raises(ValidationError):
        a.create_alliance_terms(ally, 5)


def test_alliance_authoring_respects_the_flag_group(author, owner, terms, enabled):
    group = Group.objects.create(name="Alliance authors")
    enabled.availability = Availability.ALLOWLIST
    enabled.group = group
    enabled.save()
    builder = "/n26/authoring/action/new/?subject=gang"
    assert author.get("/n26/authoring/action/new/").status_code == 200
    assert author.get(builder).status_code == 404
    assert author.post(builder, {}).status_code == 404
    path = "/n26/authoring/alliance-terms/"
    assert path not in author.get("/n26/authoring/").content.decode()
    assert author.get(path).status_code == 404
    assert author.get(detail(terms)).status_code == 404
    assert author.post(detail(terms), {"act": "put_live"}).status_code == 404
    terms.refresh_from_db()
    assert terms.staged
    group.user_set.add(owner)
    assert author.get(builder).status_code == 200
    assert path in author.get("/n26/authoring/").content.decode()
    assert author.get(detail(terms)).status_code == 200


@pytest.mark.parametrize("availability", [Availability.OFF, Availability.ALLOWLIST])
def test_hidden_alliances_stay_out_of_shared_authoring_tools(
    author, terms, enabled, availability
):
    from n26.core.navigation import source_url

    enabled.availability = availability
    enabled.group = Group.objects.create(name="Alliance authors")
    enabled.save()
    staged = reverse("authoring-staged")
    delete = reverse("authoring-thing-delete", args=["alliance-terms", terms.pk])
    assert author.get(delete).status_code == 404
    assert author.post(delete).status_code == 404
    assert author.get(source_url("siblings", kind="alliance-terms")).status_code == 404
    assert str(terms.pk) not in author.get(staged).content.decode()
    assert author.get(reverse("authoring-index")).context["staged_count"] == 0
    assert (
        author.post(
            staged, {"act": "put_live", "model": "allianceterms", "pk": terms.pk}
        ).status_code
        == 404
    )
    visible = a.create_gang_type("Docks", staged=True)
    selection = json.dumps([f"gangtype:{visible.pk}", f"allianceterms:{terms.pk}"])
    assert (
        author.post(
            reverse("authoring-staged-put-live"), {"selection": selection}
        ).status_code
        == 400
    )
    visible.refresh_from_db()
    assert visible.staged
    assert author.post(reverse("authoring-staged-delete")).status_code == 302
    assert not type(visible).objects.filter(pk=visible.pk).exists()
    terms.refresh_from_db()
    assert terms.staged


def test_deleting_staged_content_preserves_the_hidden_alliances_dependencies(
    author, enabled, ally, make_profile
):
    escort = a.create_fighter_group("River escort")
    guard = make_profile("Guard", price=70)
    line = a.add_fighter_group_line(escort, guard)
    house = a.create_gang_type("River traders", staged=True)
    terms = a.create_alliance_terms(ally, 40, group=escort, strong_with=[house])
    listed = a.create_picklist("River allies", ally.slot_type)
    member = a.add_picklist_member(listed, ally, staged=True)
    slot = a.create_slot(
        "Choose an ally", ally.slot_type, listed, min_picks=0, assigned_to="gang"
    )
    roles = a.create_slot_type("Roles")
    role = a.create_pickable("Delegate", roles)
    choices = a.create_picklist("Recruit as", roles, members=[role])
    role_slot = a.create_slot(
        "Role", roles, choices, hidden=True, allow_dismissal=False
    )
    offer = a.create_alliance_offer(slot, role_slot, role)
    a.stage(guard)
    other = a.create_gang_type("Unrelated house", staged=True)
    enabled.availability = Availability.OFF
    enabled.save()
    path = reverse("authoring-staged-delete")
    props = island_props(author.get(path), "confirm-action")
    assert props["empty"] == ""
    assert props["submitLabel"]
    assert author.post(path).status_code == 302
    assert not type(other).objects.filter(pk=other.pk).exists()
    for retained in (guard, line, escort, terms, house, member, offer):
        retained.refresh_from_db()


def test_non_staff_cannot_edit_terms(client, owner, terms):
    client.force_login(owner)
    result = client.post(detail(terms), {"act": "put_live"})
    assert result.status_code == 302
    terms.refresh_from_db()
    assert terms.staged


def test_staff_set_tithe_and_multiple_strong_matches(author, enabled, ally):
    houses = [a.create_gang_type(name) for name in ("Harbour", "Docks")]
    markers = [a.create_pickable(name, ally.slot_type) for name in ("Blue", "Red")]
    path = "/n26/authoring/alliance-terms/"
    assert path in author.get("/n26/authoring/").content.decode()
    response = author.post(
        path + "new/",
        {
            "pick": str(ally.pk),
            "tithe": 55,
            "strong_with": [str(row.pk) for row in houses],
            "strong_markers": [str(row.pk) for row in markers],
        },
    )
    assert response.status_code == 302
    terms = AllianceTerms.objects.get(pick=ally)
    assert terms.staged and terms.tithe == 55
    assert set(terms.strong_with.all()) == set(houses)
    assert set(terms.strong_markers.all()) == set(markers)
    assert "River Guild" in author.get(path).content.decode()
    editor = author.get(detail(terms)).context["editor"]
    assert editor["staged"] and editor["section"] == "terms"
    fields = {field["key"]: field for field in editor["fields"]}
    assert set(fields["strong_with"]["selected"]) == {str(row.pk) for row in houses}
    assert (
        author.post(
            detail(terms),
            {
                "act": "save",
                "edit-tithe": 20,
                "edit-strong_with": str(houses[0].pk),
                "edit-pick": str(markers[0].pk),
            },
        ).status_code
        == 302
    )
    terms.refresh_from_db()
    assert terms.tithe == 20 and terms.pick == ally
    assert list(terms.strong_with.all()) == [houses[0]]
    assert not terms.strong_markers.exists()


def test_staff_can_replace_unavailable_strong_matches_on_live_terms(author, terms):
    old_house = a.create_gang_type("Harbour")
    house = a.create_gang_type("Docks")
    old_marker = a.create_pickable("Blue", terms.pick.slot_type)
    marker = a.create_pickable("Red", terms.pick.slot_type)
    a.set_alliance_strength(terms, strong_with=[old_house], strong_markers=[old_marker])
    a.put_live(terms)
    a.revise(old_house, archived=True)
    a.stage(old_marker)

    data = {
        "act": "save",
        "edit-tithe": 65,
        "edit-strong_with": str(house.pk),
        "edit-strong_markers": str(marker.pk),
    }
    refused = author.post(
        detail(terms), data | {"edit-strong_markers": str(old_marker.pk)}
    )
    assert refused.status_code == 200
    assert refused.context["editor"]["errors"]
    terms.refresh_from_db()
    assert terms.tithe == 40 and terms.strong_with.get() == old_house
    assert terms.strong_markers.get() == old_marker

    assert author.post(detail(terms), data).status_code == 302
    terms.refresh_from_db()
    assert terms.tithe == 65 and not terms.staged
    assert terms.strong_with.get() == house
    assert terms.strong_markers.get() == marker
    terms.check_complete()


def test_staff_release_offer_after_terms_and_hire_policy(author, terms):
    kind = terms.pick.slot_type
    listed = a.create_picklist("Available allies", kind, members=[terms.pick])
    slot = a.create_slot(
        "Choose an ally", kind, listed, min_picks=0, assigned_to="gang"
    )
    roles = a.create_slot_type("Roles")
    role = a.create_pickable("Delegate", roles)
    choices = a.create_picklist("Recruit as", roles, members=[role])
    role_slot = a.create_slot(
        "Role", roles, choices, hidden=True, allow_dismissal=False
    )
    assert (
        author.post(
            "/n26/authoring/alliance-offer/new/",
            {
                "slot": str(slot.pk),
                "role_slot": str(role_slot.pk),
                "delegate_role": str(role.pk),
            },
        ).status_code
        == 302
    )
    offer = AllianceOffer.objects.get(slot=slot)
    assert offer.staged
    with pytest.raises(ValidationError, match="restrictions"):
        a.put_live(offer)
    a.hire_policy(
        role,
        prevent_departure=True,
        prevent_xp=True,
        prevent_post_cycle_actions=True,
        prevent_equipment_changes=True,
    )
    with pytest.raises(ValidationError, match="live alliance"):
        a.put_live(offer)
    assert author.post(detail(terms), {"act": "put_live"}).status_code == 302
    path = reverse("authoring-detail", args=["alliance-offer", offer.pk])
    assert author.get(path).status_code == 200
    assert author.post(path, {"act": "put_live"}).status_code == 302
    offer.refresh_from_db()
    assert not offer.staged
    action = a.create_action("Inspect", "post_cycle")
    a.modifier(
        "May inspect", a.targets_every_model(), a.ef_adds(action), attach_to=terms.pick
    )
    a.add_alliance_rule(terms, "benefit", "Inspect", "Check a crate.", action=action)
    a.stage(offer)
    a.stage(action)
    with pytest.raises(ValidationError, match="unavailable"):
        a.put_live(offer)


def test_withdrawing_broken_terms_does_not_require_a_live_pick(terms):
    a.put_live(terms)
    a.revise(terms.pick, archived=True)
    a.stage(terms)
    terms.refresh_from_db()
    assert terms.staged
    with pytest.raises(ValidationError):
        a.put_live(terms)


def test_an_alliance_pick_cannot_grant_an_action_to_its_bearer(terms):
    action = a.create_action("Inspect", "post_cycle")
    a.modifier(
        "May inspect", a.targets_model(), a.ef_adds(action), attach_to=terms.pick
    )
    with pytest.raises(ValidationError, match="Grant this Action"):
        a.add_alliance_rule(
            terms, "benefit", "Inspect", "Check a crate.", action=action
        )


def test_publication_rechecks_that_an_asset_is_still_transferable(terms, campaign_type):
    asset = a.add_asset_type(campaign_type, "Holding", "pooled")
    a.add_alliance_input(terms, "Which site?", "holding", asset_type=asset)
    a.revise(asset, ownership="held-one-each")
    with pytest.raises(ValidationError, match="transferable"):
        a.put_live(terms)


def test_submission_releases_only_this_ally_after_terms_are_live(author, terms):
    kind = terms.pick.slot_type
    choices = a.create_picklist("River charters", kind)
    pending = a.add_picklist_member(choices, terms.pick, staged=True)
    another = a.add_picklist_member(
        choices, a.create_pickable("Other ally", kind), staged=True
    )
    where = detail(terms)
    release = {"act": "release_member", "member": str(pending.pk)}
    blocked = author.post(where, release)
    assert "Put the terms live" in blocked.content.decode()
    pending.refresh_from_db()
    assert pending.staged
    assert author.post(where, {"act": "put_live"}).status_code == 302
    (release_row,) = author.get(where).context["editor"]["publication"]["rows"]
    assert release_row["release"] == str(pending.pk)
    refused = author.post(where, release | {"member": str(another.pk)})
    assert "Choose a current entry" in refused.content.decode()
    another.refresh_from_db()
    assert another.staged
    assert author.post(where, release).status_code == 302
    pending.refresh_from_db()
    assert not pending.staged


def test_staff_reorder_rules_clear_timing_and_remove(author, terms):
    benefits = detail(terms) + "?section=benefits"
    drawbacks = detail(terms) + "?section=drawbacks"
    for path, name in [
        (benefits, "Bargain"),
        (benefits, "Passage"),
        (drawbacks, "Toll"),
    ]:
        assert (
            author.post(
                path,
                {
                    "act": "save",
                    "name": name,
                    "side": "drawback",
                    "position": 10,
                    "timing": "battle",
                    "summary": "Check your route.",
                },
            ).status_code
            == 302
        )
    passage = terms.rules.get(name="Passage")
    assert passage.side == "benefit" and passage.timing == "battle"
    assert terms.rules.get(name="Toll").side == "drawback"
    edit = f"&entry={passage.pk}"
    assert author.get(drawbacks + edit).status_code == 404
    assert (
        author.post(
            benefits + edit,
            {
                "act": "save",
                "edit-name": "Free passage",
                "edit-position": 2,
                "edit-summary": "Keep the route clear.",
                "edit-timing": "",
            },
        ).status_code
        == 302
    )
    first, second = author.get(benefits).context["editor"]["entries"]
    assert first["name"] == "Free passage" and not first["timing"]
    assert second["name"] == "Bargain" and second["timing"] == "Battle"
    assert author.post(benefits + edit, {"act": "remove"}).status_code == 302
    passage.refresh_from_db()
    assert passage.archived
    assert author.get(benefits + edit).status_code == 404


def test_only_an_existing_grant_can_supply_the_action(author, terms):
    action = a.create_action("Inspect deliveries", "post_cycle")
    with pytest.raises(ValidationError, match="Grant this Action"):
        a.add_alliance_rule(
            terms, "benefit", "Inspect", "Check a crate.", action=action
        )
    a.modifier(
        "Can inspect", a.targets_every_model(), a.ef_adds(action), attach_to=terms.pick
    )
    path = detail(terms) + "?section=benefits"
    assert (
        author.post(
            path,
            {
                "act": "save",
                "name": "Inspect",
                "summary": "Check a crate.",
                "action": str(action.pk),
            },
        ).status_code
        == 302
    )
    assert terms.rules.get().action == action
    choices = a.create_picklist("River charters", terms.pick.slot_type)
    a.add_picklist_member(choices, terms.pick, staged=True)
    a.stage(action)
    response = author.post(detail(terms), {"act": "put_live"})
    assert response.status_code == 200
    editor = response.context["editor"]
    assert editor["errors"]
    terms.refresh_from_db()
    assert terms.staged and editor["staged"]
    (entry,) = editor["publication"]["rows"]
    assert not entry["release"]


def test_staff_can_remove_a_rule_even_after_the_grant_is_withdrawn(terms):
    action = a.create_action("Inspect", "post_cycle")
    grant = a.modifier(
        "Inspection", a.targets_every_model(), a.ef_adds(action), attach_to=terms.pick
    )
    rule = a.add_alliance_rule(
        terms, "benefit", "Inspect", "Check a crate.", action=action
    )
    a.revise(grant, archived=True)
    with pytest.raises(ValidationError, match="Grant this Action"):
        a.put_live(terms)
    a.remove_alliance_part(rule)
    a.put_live(terms)
    assert not terms.staged


@pytest.mark.parametrize("remove", [True, False])
def test_staff_can_repair_live_rules_that_shared_a_withdrawn_grant(
    author, terms, remove
):
    action = a.create_action("Inspect", "post_cycle")
    grant = a.modifier(
        "Inspection", a.targets_every_model(), a.ef_adds(action), attach_to=terms.pick
    )
    first, second = [
        a.add_alliance_rule(terms, "benefit", name, "Check a crate.", action=action)
        for name in ("Inspect", "Audit")
    ]
    a.put_live(terms)
    a.revise(grant, archived=True)

    path = f"{detail(terms)}?section=benefits&entry={first.pk}"
    data = (
        {"act": "remove"}
        if remove
        else {
            "act": "save",
            "edit-name": first.name,
            "edit-summary": first.summary,
            "edit-position": first.position,
            "edit-action": "",
        }
    )
    assert author.post(path, data).status_code == 302
    first.refresh_from_db()
    assert first.archived == remove
    if not remove:
        assert first.action_id is None
    terms.refresh_from_db()
    assert not terms.staged
    with pytest.raises(ValidationError, match="Grant this Action"):
        terms.check_complete()
    a.remove_alliance_part(second)
    terms.check_complete()


def test_repairing_a_live_choice_still_checks_its_own_dependencies(terms):
    subtype = a.create_subtype("Awakened")
    first, second = [
        a.add_alliance_input(terms, prompt, "fighter", subtype=subtype)
        for prompt in ("Who leads?", "Who follows?")
    ]
    a.put_live(terms)
    a.stage(subtype)
    a.revise(first, subtype=None)
    with pytest.raises(ValidationError, match="unavailable"):
        a.revise(first, subtype=subtype)
    first.refresh_from_db()
    assert first.subtype_id is None
    with pytest.raises(ValidationError, match="unavailable"):
        terms.check_complete()
    a.remove_alliance_part(second)
    terms.check_complete()


def test_staff_bind_fighter_slot_and_holding_choices(author, terms):
    kind = a.create_slot_type("Powers")
    power = a.create_pickable("Whisper", kind)
    choices = a.create_picklist("Powers", kind, members=[power])
    slot = a.create_slot("Power", kind, choices)
    subtype = a.create_subtype("Awakened")
    powers = [a.create_power(f"Power {n}") for n in range(6)]
    pool = a.create_picklist(
        "Awakening",
        kind,
        members=[
            a.create_pickable(
                item.name, kind, effects=[(a.targets_model(), a.ef_adds(item))]
            )
            for item in powers
        ],
    )
    path = detail(terms) + "?section=formation"
    assert (
        author.post(
            path,
            {
                "act": "save",
                "prompt": "Choose a fighter",
                "kind": "fighter",
                "required": "on",
                "position": 1,
                "purpose": "awakening",
                "subtype": str(subtype.pk),
                "exclude": "on",
                "power_picklist": str(pool.pk),
            },
        ).status_code
        == 302
    )
    fighter = terms.inputs.get()
    assert fighter.required and fighter.purpose == "awakening"
    assert fighter.awakening_powers() == tuple(powers)
    assert str(pool) in author.get(path).content.decode()
    with pytest.raises(ValidationError, match="Grant this slot"):
        a.add_alliance_input(
            terms, "Which power?", "slot", position=2, target=fighter, slot=slot
        )
    a.modifier(
        "Offer a power", a.targets_every_model(), a.ef_adds(slot), attach_to=terms.pick
    )
    assert (
        author.post(
            path,
            {
                "act": "save",
                "prompt": "Choose a power",
                "kind": "slot",
                "slot": str(slot.pk),
                "target": str(fighter.pk),
                "position": 2,
            },
        ).status_code
        == 302
    )
    assert (
        author.post(
            path,
            {
                "act": "save",
                "prompt": "Choose a holding",
                "kind": "holding",
                "position": 3,
                "purpose": "appointment",
            },
        ).status_code
        == 302
    )
    recipient, choice, holding = terms.formation_inputs()
    assert isinstance(recipient.source, FighterTargets)
    assert choice.target_key == recipient.key == str(fighter.pk)
    assert choice.source == slot
    assert isinstance(holding.source, HoldingTargets) and not holding.required

    def options(url, field):
        fields = author.get(url).context["editor"]["fields"]
        return {
            item["value"]
            for row in fields
            if row["key"] == field
            for item in row["options"]
        }

    assert str(slot.pk) not in options(path, "slot")
    assert str(slot.pk) in options(f"{path}&entry={choice.key}", "slot")
    assert "appointment" not in options(path, "purpose")
    assert "appointment" in options(f"{path}&entry={holding.key}", "purpose")
    for field, kind, key in [
        ("slot", "slot", str(slot.pk)),
        ("purpose", "holding", "appointment"),
    ]:
        duplicate = author.post(
            path,
            {
                "act": "save",
                "prompt": "Again?",
                "kind": kind,
                "position": 4,
                field: key,
            },
        ).context["editor"]
        error = next(
            row["errors"] for row in duplicate["fields"] if row["key"] == field
        )
        assert "already in use" in error[0]
        assert not duplicate["errors"]
    assert terms.inputs.count() == 3
    with pytest.raises(ValidationError, match="dependent"):
        a.remove_alliance_part(fighter)
    assert author.post(detail(terms), {"act": "put_live"}).status_code == 302


def test_terms_pages_load_listed_actions_together(author, terms):
    path = detail(terms) + "?section=benefits"
    action = a.create_action("Inspect", "post_cycle")
    a.modifier(
        "Inspection", a.targets_every_model(), a.ef_adds(action), attach_to=terms.pick
    )

    def count():
        with CaptureQueriesContext(connection) as queries:
            assert author.get(path).status_code == 200
            terms.check_complete()
        return len(queries)

    a.add_alliance_rule(terms, "benefit", "Watch", "Inspect a crate.", action=action)
    count()
    baseline = count()
    for i in range(8):
        a.add_alliance_rule(
            terms, "benefit", f"Watch {i}", "Inspect the port.", action=action
        )
    assert count() == baseline

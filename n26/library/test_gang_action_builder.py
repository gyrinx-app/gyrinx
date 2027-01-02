"""Staff can use the same builder for gang and fighter actions."""

import json

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from n26.library import authoring as a
from n26.library.action_builder import (
    create_from_draft,
    grant_to_profiles,
    set_use_limit,
)
from n26.library.gang_action_content import builder_draft
from n26.library.models import (
    Action,
    GangActionOptions,
    GangChange,
    Outcome,
    RollForResult,
)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("gang_actions_enabled")]


def test_the_actions_list_only_links_to_an_available_gang_builder(
    admin_client, default_pack, gang_actions_enabled
):
    listing = reverse("authoring-leaf", args=["action"])
    create = reverse("authoring-create", args=["action"])
    link = f'href="{create}?subject=gang"'.encode()
    assert link in admin_client.get(listing).content
    gang_actions_enabled.delete()
    page = admin_client.get(listing)
    assert link not in page.content
    assert b"New gang action" not in page.content
    assert f'href="{create}"'.encode() in page.content


def test_rollout_blocks_both_staff_routes_and_the_writer(
    admin_client, default_pack, gang_actions_enabled
):
    gang_actions_enabled.delete()
    url = reverse("authoring-create", args=["action"])
    assert b"New gang action" not in admin_client.get(url).content
    assert admin_client.get(url + "?subject=gang").status_code == 404
    with pytest.raises(ValidationError, match="Gang actions are not available"):
        create_from_draft(draft())
    admin_client.post(url, {"draft": draft()})
    assert not GangActionOptions.objects.exists()
    assert not GangChange.objects.exists()


def draft(**changes):
    return json.dumps(
        {
            "subject": "gang",
            "name": "River toll",
            "timing": "rewards",
            "condition": "won",
            "change": "pay",
            "dice": "d3",
            "minimum": 1,
            "amount": 5,
            **changes,
        }
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"subject": "other"},
        {"timing": "post_cycle"},
        {"optional": "yes"},
        {"useMode": "paid"},
        {"prices": [10]},
        {"minimumXp": 8},
        {"cycleFighterLimit": 1},
        {"allowRepeatInCycle": True},
        {"requiresEndedCycle": True},
        {"additionalUse": True},
        {"outcomes": [{"operation": "record_action"}]},
        {"condition": "unknown"},
        {"participantRole": "missing"},
        {"target": "missing"},
        {"targetRole": "missing"},
        {"change": "recover", "amount": 0},
        {"change": "pay", "timing": "wrap_up"},
        {"change": "counter"},
        {"dice": "d8"},
        {"dice": "2d3", "minimum": 1},
        {"amount": 0},
        {"amount": True},
        {"minimum": 4},
    ],
)
def test_incompatible_settings_do_not_leave_partial_content(default_pack, changes):
    with pytest.raises(ValidationError):
        create_from_draft(draft(**changes))
    assert not Action.objects.exists()
    assert not Outcome.objects.exists()
    assert not RollForResult.objects.exists()
    assert not GangActionOptions.objects.exists()
    assert not GangChange.objects.exists()


def test_grants_match_the_action_subject_and_fighters_keep_the_default(default_pack):
    action = create_from_draft(draft())
    fighter = a.create_action("Repair", "post_cycle")
    assert fighter.subject == Action.Subject.FIGHTER
    assert a.ef_adds(fighter).accepts("model")
    assert not a.ef_adds(fighter).accepts("gang")
    assert a.ef_adds(action).accepts("gang")
    assert not a.ef_adds(action).accepts("model")
    with pytest.raises(ValidationError):
        a.modifier("Incompatible", a.targets_model(), a.ef_adds(action))
    with pytest.raises(ValidationError):
        a.ef_action_credit_bonus(action, 5)
    with pytest.raises(ValidationError):
        a.ef_action_limit_bonus(action, 2)
    with pytest.raises(ValidationError):
        a.create_action(
            "Different", "post_cycle", outcomes=[action.outcomes.get().outcome]
        )
    with pytest.raises(ValidationError):
        a.add_action_price_component(action, "credits", "gang", 5)
    with pytest.raises(ValidationError):
        a.add_action_outcome(action, action.outcomes.get().outcome)
    with pytest.raises(ValidationError):
        set_use_limit(action, "any")
    with pytest.raises(ValidationError):
        grant_to_profiles(action, [])
    with pytest.raises(IntegrityError), transaction.atomic():
        Action.objects.filter(pk=action.pk).update(timing="post_cycle")


def test_recomposing_a_fighter_grant_cannot_give_the_model_a_gang_action(default_pack):
    fighter = a.create_action("Repair", "post_cycle")
    modifier = a.modifier("Permit", a.targets_model(), a.ef_adds(fighter))
    gang = create_from_draft(draft())
    with pytest.raises(ValidationError, match="cannot apply"):
        a.recompose_modifier(modifier, "New permit", a.targets_model(), a.ef_adds(gang))
    modifier.refresh_from_db()
    assert modifier.name == "Permit"
    assert modifier.effect.action == fighter


@pytest.mark.parametrize("part", ["outcome", "table", "result", "change"])
def test_a_newer_linked_result_survives_a_stale_builder(
    admin_client, default_pack, part
):
    action = create_from_draft(draft())
    edit = reverse("authoring-detail", args=["action", action.pk]) + "?edit=builder"
    builder = admin_client.get(edit).context["builder"]
    outcome = action.outcomes.get().outcome
    table = outcome.roll_for_result
    result = table.results.get()
    if part == "outcome":
        a.revise(outcome, name="Updated outcome")
    elif part == "table":
        a.revise(table, dice="d6")
    elif part == "result":
        a.revise(result, name="Updated payment")
    else:
        a.revise(result.effects.changes.get().gang_change, amount=9)
    response = admin_client.post(
        edit,
        {"act": "gang-action", "draft": draft(amount=4), "version": builder["version"]},
    )
    assert response.status_code == 200
    assert "Another author" in response.context["error"]
    outcome.refresh_from_db()
    assert outcome.roll_for_result_id == table.pk
    assert GangActionOptions.objects.count() == 1


def test_only_picks_with_live_hire_policies_can_restrict_actions(
    admin_client, default_pack
):
    kind = a.create_slot_type("Duty")
    role = a.create_pickable("Escort", kind)
    power = a.create_pickable("Force Blast", kind)
    listed = a.create_picklist("Choices", kind, members=[role, power])
    a.create_slot("Duty", kind, listed, hidden=True, allow_dismissal=False)
    policy = a.hire_policy(role)
    url = reverse("authoring-create", args=["action"]) + "?subject=gang"
    assert admin_client.get(url).context["builder"]["roles"] == [
        {"value": str(role.pk), "label": "Escort"}
    ]
    for field in ("participantRole", "targetRole"):
        with pytest.raises(ValidationError, match="recruitment role"):
            create_from_draft(draft(**{field: str(power.pk)}))
    a.revise(policy, staged=True)
    assert admin_client.get(url).context["builder"]["roles"] == []


@pytest.mark.parametrize("withdrawn", ["pick", "slot", "picklist"])
def test_the_builder_keeps_an_existing_role_but_refuses_new_uses(
    admin_client, default_pack, withdrawn
):
    kind = a.create_slot_type("Role")
    role = a.create_pickable("Escort", kind)
    a.hire_policy(role)
    listed = a.create_picklist("Escort roles", kind, members=[role])
    slot = a.create_slot("Duty", kind, listed, hidden=True, allow_dismissal=False)
    action = create_from_draft(draft(participantRole=str(role.pk)))
    a.revise({"pick": role, "slot": slot, "picklist": listed}[withdrawn], archived=True)
    edit = reverse("authoring-detail", args=["action", action.pk]) + "?edit=builder"
    builder = admin_client.get(edit).context["builder"]
    assert {
        "value": str(role.pk),
        "label": "Escort",
        "onlyFor": "participantRole",
    } in builder["roles"]
    saved = admin_client.post(
        edit,
        {
            "act": "gang-action",
            "draft": draft(participantRole=str(role.pk), amount=3),
            "version": builder["version"],
        },
    )
    assert saved.status_code == 302
    action.refresh_from_db()
    assert action.gang_options.participant_role_id == role.pk
    with pytest.raises(ValidationError, match="recruitment role"):
        create_from_draft(draft(name="New toll", participantRole=str(role.pk)))


def test_replacing_the_options_releases_the_previous_role(admin_client, default_pack):
    kind = a.create_slot_type("Role")
    role = a.create_pickable("Escort", kind)
    a.hire_policy(role)
    listed = a.create_picklist("Escort roles", kind, members=[role])
    a.create_slot("Duty", kind, listed, hidden=True, allow_dismissal=False)
    action = create_from_draft(draft(participantRole=str(role.pk)))
    edit = reverse("authoring-detail", args=["action", action.pk]) + "?edit=builder"
    version = admin_client.get(edit).context["builder"]["version"]
    response = admin_client.post(
        edit, {"act": "gang-action", "draft": draft(), "version": version}
    )
    assert response.status_code == 302
    assert not GangActionOptions.objects.filter(participant_role=role).exists()
    assert GangActionOptions.objects.count() == 1


def test_a_concurrent_role_edit_cannot_use_the_replaced_options(
    admin_client, default_pack
):
    kind = a.create_slot_type("Role")
    role = a.create_pickable("Escort", kind)
    a.hire_policy(role)
    listed = a.create_picklist("Escort roles", kind, members=[role])
    a.create_slot("Duty", kind, listed, hidden=True, allow_dismissal=False)
    action = create_from_draft(draft(participantRole=str(role.pk)))
    edit = reverse("authoring-detail", args=["action", action.pk]) + "?edit=builder"
    version = admin_client.get(edit).context["builder"]["version"]
    competing = Action.objects.get(pk=action.pk)
    create_from_draft(draft(), editing=action, version=version)
    with pytest.raises(ValidationError, match="Another author"):
        create_from_draft(
            draft(participantRole=str(role.pk)), editing=competing, version=version
        )


def test_a_fighter_outcome_cannot_be_attached_to_a_gang_action(default_pack):
    options = a.gang_action_options("always", "gang")
    outcome = a.create_outcome("Note", a.record_action())
    with pytest.raises(ValidationError):
        a.create_action(
            "Memo", "wrap_up", subject="gang", gang_options=options, outcomes=[outcome]
        )
    assert not Action.objects.exists()


def test_a_saved_roll_table_round_trips_through_the_editor(default_pack):
    action = create_from_draft(
        draft(
            timing="before_post_cycle_actions",
            target="recovering",
            optional=True,
            condition="always",
            dice="d6",
            minimum=6,
            change="recover",
            amount=0,
        )
    )
    table = action.outcomes.get().outcome.roll_for_result
    assert list(table.results.order_by("created").values_list("bands", flat=True)) == [
        [{"low": None, "high": 5}],
        [{"low": 6, "high": None}],
    ]
    restored = builder_draft(action)
    assert restored["minimum"] == 6
    assert restored["change"] == "recover"
    assert restored["optional"]
    assert restored["target"] == "recovering"


def test_gang_action_detail_keeps_the_common_authoring_controls(
    admin_client, default_pack
):
    action = create_from_draft(draft())
    detail = reverse("authoring-detail", args=["action", action.pk])
    delete = reverse("authoring-thing-delete", args=["action", action.pk])
    from n26.tests.fixtures import island_props

    page = admin_client.get(detail)
    assert page.status_code == 200
    props = island_props(page.content, "authoring-detail-overview")
    assert props["overview"]["kind"] == "gang-action"
    assert props["overview"]["editUrl"] == "?edit=builder"
    assert delete.encode() in page.content
    assert props["overview"].get("grantUrl") is None
    assert b"edit-cycle_fighter_limit" not in page.content
    assert page.context["with_modifiers"]
    response = admin_client.post(
        detail,
        {
            "act": "edit",
            "edit-name": action.name,
            "edit-library_author_help": "Use this on a win.",
            "edit-timing": "recruitment",
        },
    )
    assert response.url == detail
    action.refresh_from_db()
    assert action.library_author_help == "Use this on a win."
    assert action.timing == Action.Timing.REWARDS
    modifier = a.modifier(
        "Give access", a.targets_gang_alone(), a.ef_adds(a.create_rule("Access"))
    )
    for act, attached in (("attach", True), ("detach", False)):
        response = admin_client.post(detail, {"act": act, "modifier": str(modifier.pk)})
        assert response.url == detail
        assert action.modifiers.filter(pk=modifier.pk).exists() is attached
    assert builder_draft(action)["amount"] == 5


def test_fighter_action_detail_keeps_the_fighter_grant(admin_client, default_pack):
    action = a.create_action("Repair", "post_cycle")
    detail = reverse("authoring-detail", args=["action", action.pk])
    from n26.tests.fixtures import island_props

    page = admin_client.get(detail)
    props = island_props(page.content, "authoring-detail-overview")
    assert props["overview"]["kind"] == "action"
    assert props["overview"]["grantUrl"] == reverse(
        "authoring-action-grant", args=[action.pk]
    )
    assert "cycle_fighter_limit" in page.context["edit_form"].fields


def test_a_staff_author_can_create_reopen_edit_and_copy_a_gang_action(
    admin_client,
    client,
    default_pack,
):
    url = reverse("authoring-create", args=["action"]) + "?subject=gang"
    assert client.get(url).status_code == 302
    page = admin_client.get(url)
    assert page.context["builder"]["subject"] == "gang"
    response = admin_client.post(url, {"draft": draft()})
    action = Action.objects.get(name="River toll")
    detail = reverse("authoring-detail", args=["action", action.pk])
    assert response.url == detail
    edit = detail + "?edit=builder"
    assert (
        client.post(edit, {"act": "gang-action", "draft": draft()}).status_code == 302
    )
    page = admin_client.get(edit)
    assert b'name="act" value="gang-action"' in page.content
    builder = page.context["builder"]
    assert builder["cancelUrl"] == detail
    assert builder["draft"]["amount"] == 5
    assert (
        admin_client.post(
            edit,
            {
                "act": "gang-action",
                "draft": draft(amount=4),
                "version": builder["version"],
            },
        ).url
        == detail
    )
    copy = admin_client.get(url + "&copy=" + str(action.pk))
    source = copy.context["builder"]["draft"]
    assert source["amount"] == 4
    source["name"] = "Another toll"
    assert admin_client.post(url, {"draft": json.dumps(source)}).status_code == 302
    assert Action.objects.filter(subject="gang").count() == 2
    assert (
        admin_client.get(
            reverse("authoring-action-grant", args=[action.pk])
        ).status_code
        == 404
    )

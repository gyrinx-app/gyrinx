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
    assert client.post(detail, {"draft": draft(amount=4)}).status_code == 302
    page = admin_client.get(detail)
    builder = page.context["builder"]
    assert builder["draft"]["amount"] == 5
    assert (
        admin_client.post(
            detail, {"draft": draft(amount=4), "version": builder["version"]}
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

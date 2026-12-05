"""Power families placed as skill sets use the same advancement flow."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.advancements import preview_advancement, skill_options
from n26.core.models import ActionRecord, Assignment, LedgerEvent
from n26.core.operations import Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.library import authoring as a
from n26.library.forms import generate_form
from n26.library.models import Power, Skill
from n26.library.specs import specs
from n26.tests.fixtures import library_setup
from n26.tests.sandbox import test_advancement_action_flows as skill_flows
from n26.tests.sandbox.test_action_client import post_action
from n26.tests.sandbox.test_advancement_action_flows import (
    _choose_result,
    _load_rolls,
    _post_roll,
    _start,
)

pytestmark = pytest.mark.django_db

advancement = skill_flows.advancement


@pytest.fixture
@library_setup
def wyrd(advancement, request):
    model_name, family_name = getattr(
        request, "param", ("Psi-Gheist", "Psychoteric Whispers")
    )
    profile = advancement.fighter.membership.profile
    a.revise(profile, name=model_name)
    collection = a.create_collection("Skills & Powers", contains=[Skill, Power])
    primary = a.section_of(collection, "Primary", 0)
    secondary = a.section_of(collection, "Secondary", 1)
    a.section_of(collection, "Other", 2, is_default=True)
    family = a.create_category("Powers", family_name)
    second_family = a.create_category("Powers", "Secondary powers")
    unrelated = a.create_category("Powers", "Unavailable powers")
    powers = {
        "owned": a.create_power("First power", category=family, position=1),
        "primary": a.create_power("Second power", category=family, position=2),
        "secondary": a.create_power("Third power", category=second_family, position=1),
        "unrelated": a.create_power(
            "Unavailable power", category=unrelated, position=1
        ),
    }
    placements = []
    for category, section in (
        (advancement.skills["primary"].category, primary),
        (advancement.skills["secondary"].category, secondary),
        (family, primary),
        (second_family, secondary),
    ):
        placements.append(
            a.modifier(
                f"{model_name}: {category} is {section}",
                a.targets_model(),
                a.ef_places(category, section),
                attach_to=profile,
            )
        )
    for key, result in advancement.results.items():
        offer = result.modifiers.get().effect
        a.revise(
            offer,
            from_section=primary
            if key in ("primary", "random")
            else secondary
            if key == "secondary"
            else None,
            power_access_collection=collection,
        )
    with operation(advancement.gang, actor=advancement.owner) as op:
        op.assign(powers["owned"], miniature=advancement.fighter)
    return SimpleNamespace(
        advancement=advancement,
        powers=powers,
        family=family,
        secondary=secondary,
        collection=collection,
        placements=placements,
    )


def _confirm(client, response):
    assert response.status_code == 302, response.content.decode()
    page = client.get(response.url)
    token = page.context["form"]["review"].value()
    completed = post_action(client, response.url, {"review": token})
    assert completed.status_code == 302
    return response.url, token


@pytest.mark.parametrize(
    ("random", "old_copy"), [(False, False), (False, True), (True, False)]
)
def test_a_power_only_advancement_uses_power_wording(
    client, monkeypatch, wyrd, random, old_copy
):
    data = wyrd.advancement
    result = data.results["random" if random else "primary"]
    a.revise(
        result.modifiers.get().effect,
        of_kind=ContentType.objects.get_for_model(Power),
        power_access_collection=None,
        label="Primary power",
    )
    _load_rolls(monkeypatch, 12, 1, 2)
    record = _start(client, data)
    _post_roll(client, data, record)
    choice_url = _choose_result(client, data, record, result)
    page = client.get(choice_url)
    expected_title = "Roll for a power" if random else "Select a power"
    assert page.context["skill_title"] == expected_title
    facts = page.context["action_props"]["facts"]
    assert facts["skill_description"] == (
        "A D6 roll determines the power from your selected power family."
        if random
        else "Select one result across all groups."
    )
    assert facts["skill_confirmation"] == (
        f"Review this selection, then confirm it to add it to {data.fighter.name}."
    )
    displayed = client.get(page.context["action_props"]["displayHref"]).json()["props"]
    assert displayed["facts"]["skill_description"] == facts["skill_description"]
    assert displayed["facts"]["skill_confirmation"] == facts["skill_confirmation"]
    if random:
        assert (
            page.context["form"].fields["skill_set_id"].label == "Select a power family"
        )
        post_action(
            client,
            choice_url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": str(wyrd.family.pk),
            },
        )
        page = client.get(choice_url)
        assert "No available power was rolled." in page.content.decode()
        post_action(
            client,
            choice_url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": str(wyrd.family.pk),
            },
        )
        resolved = client.get(choice_url).context["action_props"]
        assert resolved["facts"]["skill_title"] == "Random power result"
        assert resolved["facts"]["skill_selected"] == str(wyrd.powers["primary"])
        assert resolved["facts"]["skill_selected_group"] == str(wyrd.family)
        assert resolved["facts"]["skillResultRoll"] == {
            "total": 2,
            "resultName": str(wyrd.powers["primary"]),
            "unavailableReason": None,
        }
        assert resolved["facts"]["submit_label"] == "Review result"
        assert len(resolved["facts"]["attempts"]) == 2
        assert (
            client.get(resolved["displayHref"]).json()["props"]["facts"]
            == resolved["facts"]
        )
        response = post_action(client, choice_url, {"continue": "1"})
    else:
        assert page.context["form"].fields["skill_id"].label == "Select a power"
        response = post_action(
            client, choice_url, {"skill_id": str(wyrd.powers["primary"].pk)}
        )
    if old_copy:
        record.refresh_from_db()
        target = record.review["target"]
        assert target["effect"] == "They can choose one Primary power."
        target["effect"] = (
            "It asks them to choose one Primary power — the card says Choose until they pick."
        )
        del target["effect_text_version"]
        ActionRecord.objects.filter(pk=record.pk).update(review=record.review)
    review = client.get(response.url).context["action_props"]["facts"]["reviewChoice"]
    assert review["roll"] == (2 if random else None)
    assert review["title"] == str(wyrd.powers["primary"])
    _confirm(client, response)
    done = reverse("n26-action-flow", args=[data.fighter.pk, record.pk, "done"])
    assert client.get(done).context["action_props"]["facts"]["reviewChoice"] == review
    record.refresh_from_db()
    assert record.skill_selection.selected_power == wyrd.powers["primary"]


@pytest.mark.parametrize("kind", [Skill, Power])
def test_a_recorded_random_result_keeps_its_group_after_becoming_known(
    client, monkeypatch, wyrd, kind
):
    data = wyrd.advancement
    selected = data.skills["primary"] if kind is Skill else wyrd.powers["primary"]
    create = a.create_skill if kind is Skill else a.create_power
    create("Another result", category=selected.category, position=3)
    _load_rolls(monkeypatch, 12, 2)
    record = _start(client, data)
    _post_roll(client, data, record)
    url = _choose_result(client, data, record, data.results["random"])
    page = client.get(url)
    assert (
        post_action(
            client,
            url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": str(selected.category_id),
            },
        ).status_code
        == 302
    )
    record.refresh_from_db()
    revision = record.revision
    with operation(data.gang, actor=data.owner) as op:
        op.assign(selected, miniature=data.fighter)
    props = client.get(url).context["action_props"]
    facts = props["facts"]
    assert facts["skill_resolved"] is True
    assert facts["skill_selected"] == str(selected)
    assert facts["skill_selected_group"] == str(selected.category)
    assert all(
        skill["key"] != str(selected.pk)
        for group in facts["skillGroups"]
        for skill in group["skills"]
    )
    assert client.get(props["displayHref"]).json()["props"]["facts"] == facts
    record.refresh_from_db()
    assert record.revision == revision


def test_a_stale_power_selection_uses_power_aware_wording(client, monkeypatch, wyrd):
    data = wyrd.advancement
    _load_rolls(monkeypatch, 12)
    record = _start(client, data)
    _post_roll(client, data, record)
    _choose_result(client, data, record, data.results["primary"])
    record.refresh_from_db()
    power = wyrd.powers["primary"]
    power.archive()
    with pytest.raises(Refusal, match="Choose an available skill or power"):
        preview_advancement(
            record,
            data.outcome.resolve_advancement,
            {"pickable_id": str(data.results["primary"].pk), "skill_id": str(power.pk)},
        )


def test_a_saved_roll_from_before_power_support_can_offer_powers(
    client, monkeypatch, wyrd
):
    data = wyrd.advancement
    _load_rolls(monkeypatch, 12)
    record = _start(client, data)
    _post_roll(client, data, record)
    record.refresh_from_db()
    # Accept saved roll snapshots without the optional power-access field.
    for member in record.terms["advancement_table"]["members"]:
        for modifier in member["modifiers"]:
            effect = modifier[3]
            if effect[0] == "library.offerschoice":
                effect[1] = [
                    field
                    for field in effect[1]
                    if field[0] != "power_access_collection_id"
                ]
    record.save(update_fields=["terms"])
    choice_url = _choose_result(client, data, record, data.results["primary"])
    assert str(wyrd.powers["primary"].pk) in client.get(choice_url).content.decode()
    _confirm(
        client,
        post_action(client, choice_url, {"skill_id": str(wyrd.powers["primary"].pk)}),
    )
    record.refresh_from_db()
    assert record.skill_selection.selected_power == wyrd.powers["primary"]


@pytest.mark.parametrize(
    ("result_key", "power_key"),
    [("primary", "primary"), ("secondary", "secondary"), ("any", "primary")],
)
def test_a_placed_power_can_replace_a_skill_and_correct_back_to_a_skill(
    client,
    monkeypatch,
    wyrd,
    result_key,
    power_key,
):
    data = wyrd.advancement
    _load_rolls(monkeypatch, 12)
    record = _start(client, data)
    _post_roll(client, data, record)
    choice_url = _choose_result(client, data, record, data.results[result_key])
    page = client.get(choice_url)
    offered_ids = {
        skill["key"]
        for group in page.context["skill_groups"]
        for skill in group["skills"]
    }
    assert str(wyrd.powers[power_key].pk) in offered_ids
    assert str(wyrd.powers["owned"].pk) not in offered_ids
    assert str(wyrd.powers["unrelated"].pk) not in offered_ids
    assert "Select a skill or power" in page.content.decode()
    review = post_action(
        client, choice_url, {"skill_id": str(wyrd.powers[power_key].pk)}
    )
    review_url, token = _confirm(client, review)
    assert post_action(client, review_url, {"review": token}).status_code == 302
    record.refresh_from_db()
    selection = record.skill_selection
    assert selection.selected_power == wyrd.powers[power_key]
    assert selection.selected_skill is None
    assert selection.skill_assignment.power == wyrd.powers[power_key]
    assert selection.skill_assignment.rating == 0
    assert record.terms["skill_kind"] == "power"
    assert record.state == ActionRecord.State.COMPLETED
    assert (
        Assignment.objects.filter(power=wyrd.powers[power_key], archived=False).count()
        == 1
    )
    history = client.get(reverse("n26-edit-fighter", args=[data.fighter.pk]))
    panel = next(
        panel
        for panel in history.context["action_history_panels"]
        if panel.action_id == str(data.action.pk)
    )
    assert str(wyrd.powers[power_key]) in panel.completed[0].detail
    assert str(wyrd.powers[power_key]) in history.content.decode()
    old_assignment = selection.skill_assignment
    old_payment = record.payment_id
    corrected_url = _choose_result(
        client, data, record, data.results["primary"], stage="correct"
    )
    correction = client.get(corrected_url).context["action_props"]["facts"]
    assert correction["skill_confirmation"] == (
        f"Review this selection, then confirm it to replace the earlier result for {data.fighter.name}."
    )
    _confirm(
        client,
        post_action(
            client, corrected_url, {"skill_id": str(data.skills["primary"].pk)}
        ),
    )
    record.refresh_from_db()
    old_assignment.refresh_from_db()
    assert old_assignment.archived
    assert record.skill_selection.selected_skill == data.skills["primary"]
    assert record.skill_selection.selected_power is None
    assert record.payment_id == old_payment
    assert (
        LedgerEvent.objects.filter(
            action_record=record, kind=LedgerEvent.Kind.ROLLED
        ).count()
        == 1
    )
    data.gang.refresh_from_db()
    assert_reconciled(data.gang)


@pytest.mark.parametrize("secondary", [False, True])
def test_random_powers_keep_their_roll_when_resumed_or_submitted_twice(
    client,
    monkeypatch,
    wyrd,
    secondary,
):
    data = wyrd.advancement
    result = data.results["random"]
    if secondary:
        a.revise(result.modifiers.get().effect, from_section=wyrd.secondary)
    category = wyrd.powers["secondary"].category if secondary else wyrd.family
    power = wyrd.powers["secondary" if secondary else "primary"]
    archived = a.create_power(
        "Superseded power", category=category, position=power.position, archived=True
    )
    archived.archive()
    _load_rolls(monkeypatch, 12, *([1] if secondary else [1, 2]))
    record = _start(client, data)
    _post_roll(client, data, record)
    choice_url = _choose_result(client, data, record, result)
    page = client.get(choice_url)
    payload = {
        "request_key": page.context["form"]["request_key"].value(),
        "skill_set_id": str(category.pk),
    }
    post_action(client, choice_url, payload)
    post_action(client, choice_url, payload)
    resumed = client.get(
        reverse("n26-action-flow", args=[data.fighter.pk, record.pk, "resume"]),
        follow=True,
    )
    if not secondary:
        assert "No available skill or power was rolled." in resumed.content.decode()
        post_action(
            client,
            choice_url,
            {
                "request_key": resumed.context["form"]["request_key"].value(),
                "skill_set_id": str(category.pk),
            },
        )
    record.refresh_from_db()
    assert record.skill_selection.selected_power == power
    assert record.skill_selection.random_attempts[-1]["skill_kind"] == "power"
    _confirm(client, post_action(client, choice_url, {"continue": "1"}))
    record.refresh_from_db()
    assert record.skill_selection.skill_assignment.power == power
    corrected_url = _choose_result(client, data, record, result, stage="correct")
    _confirm(client, post_action(client, corrected_url, {"continue": "1"}))
    assert Assignment.objects.filter(power=power, archived=False).count() == 1
    assert LedgerEvent.objects.filter(
        action_record=record, kind=LedgerEvent.Kind.ROLLED
    ).count() == (2 if secondary else 3)
    data.gang.refresh_from_db()
    assert_reconciled(data.gang)


def test_an_ordinary_model_cannot_gain_a_power_through_select_any(
    client, monkeypatch, wyrd
):
    data = wyrd.advancement
    profile = data.fighter.membership.profile
    profile.modifiers.remove(*wyrd.placements)
    _load_rolls(monkeypatch, 12)
    record = _start(client, data)
    _post_roll(client, data, record)
    choice_url = _choose_result(client, data, record, data.results["any"])
    page = client.get(choice_url)
    assert not any(
        skill["key"] == str(wyrd.powers["primary"].pk)
        for group in page.context["skill_groups"]
        for skill in group["skills"]
    )
    forged = post_action(
        client, choice_url, {"skill_id": str(wyrd.powers["primary"].pk)}
    )
    assert forged.status_code == 200
    assert "skill_id" in forged.context["form"].errors


def test_skill_only_offers_keep_powers_out_of_the_picker(client, monkeypatch, wyrd):
    data = wyrd.advancement
    a.revise(
        data.results["primary"].modifiers.get().effect, power_access_collection=None
    )
    _load_rolls(monkeypatch, 12)
    record = _start(client, data)
    _post_roll(client, data, record)
    choice_url = _choose_result(client, data, record, data.results["primary"])
    page = client.get(choice_url)
    offered_ids = {
        skill["key"]
        for group in page.context["skill_groups"]
        for skill in group["skills"]
    }
    assert str(data.skills["primary"].pk) in offered_ids
    assert str(wyrd.powers["primary"].pk) not in offered_ids


def test_more_powers_do_not_add_a_query_for_each_choice(client, monkeypatch, wyrd):
    data = wyrd.advancement
    _load_rolls(monkeypatch, 12)
    record = _start(client, data)
    _post_roll(client, data, record)
    choice_url = _choose_result(client, data, record, data.results["primary"])
    client.get(choice_url)
    with CaptureQueriesContext(connection) as small:
        assert client.get(choice_url).status_code == 200
    for index in range(12):
        a.create_power(f"Extra power {index}", category=wyrd.family)
    with CaptureQueriesContext(connection) as large:
        assert client.get(choice_url).status_code == 200
    assert len(large) == len(small)


def test_power_access_uses_the_resolved_grade_and_usability(
    client, monkeypatch, wyrd, make_profile
):
    data = wyrd.advancement
    a.modifier(
        "Secondary placement",
        a.targets_model(),
        a.ef_places(wyrd.family, wyrd.secondary),
        attach_to=data.fighter.membership.profile,
    )
    other_profile = make_profile("Other Wyrd")
    restricted = a.create_power(
        "Restricted power", category=wyrd.family, usable_by_profiles=[other_profile]
    )
    _load_rolls(monkeypatch, 12)
    record = _start(client, data)
    _post_roll(client, data, record)
    configured = data.outcome.resolve_advancement
    record.refresh_from_db()
    primary = skill_options(record, configured, data.results["primary"].pk)
    secondary = skill_options(record, configured, data.results["secondary"].pk)
    assert wyrd.powers["primary"] in primary[wyrd.family]
    assert wyrd.family not in secondary
    assert restricted not in primary[wyrd.family]


def _author_numbered_powers(family):
    form_class = generate_form(specs()["create_power"])
    powers = {}
    for number in range(1, 7):
        form = form_class(
            {
                "name": f"Authored result {number}",
                "category": str(family.pk),
                "position": number,
            }
        )
        assert form.is_valid(), form.errors
        powers[number] = form.compile()
    return powers


def test_the_authoring_form_persists_every_d6_position(default_pack):
    family = a.create_category("Powers", "Authored powers")
    _author_numbered_powers(family)
    assert list(
        Power.objects.filter(category=family)
        .order_by("position")
        .values_list("position", flat=True)
    ) == list(range(1, 7))


@pytest.mark.parametrize("rolled", [1, 6])
def test_an_authored_family_resolves_both_d6_endpoints_and_records_the_power(
    client, monkeypatch, wyrd, rolled
):
    data = wyrd.advancement
    a.revise(wyrd.powers["owned"], position=0)
    a.revise(wyrd.powers["primary"], position=0)
    powers = _author_numbered_powers(wyrd.family)
    _load_rolls(monkeypatch, 12, rolled)
    record = _start(client, data)
    _post_roll(client, data, record)
    url = _choose_result(client, data, record, data.results["random"])
    page = client.get(url)
    response = post_action(
        client,
        url,
        {
            "request_key": page.context["form"]["request_key"].value(),
            "skill_set_id": str(wyrd.family.pk),
        },
    )
    assert response.status_code == 302
    record.refresh_from_db()
    assert record.skill_selection.selected_power == powers[rolled]
    assert record.skill_selection.random_attempts[-1]["roll"] == rolled
    _confirm(client, post_action(client, url, {"continue": "1"}))
    record.refresh_from_db()
    assert record.skill_selection.skill_assignment.power == powers[rolled]
    history = client.get(reverse("n26-edit-fighter", args=[data.fighter.pk]))
    panel = next(
        panel
        for panel in history.context["action_history_panels"]
        if panel.action_id == str(data.action.pk)
    )
    assert powers[rolled].name in panel.completed[0].detail
    data.gang.refresh_from_db()
    assert_reconciled(data.gang)


@pytest.mark.parametrize("wyrd", [("Haunt", "Psyrender Wyrd Powers")], indirect=True)
def test_an_unnumbered_family_reports_the_missing_d6_result_without_granting_a_power(
    client, monkeypatch, wyrd
):
    data = wyrd.advancement
    a.revise(wyrd.powers["owned"], position=0)
    a.revise(wyrd.powers["primary"], position=0)
    _load_rolls(monkeypatch, 12, 3)
    record = _start(client, data)
    _post_roll(client, data, record)
    url = _choose_result(client, data, record, data.results["random"])
    page = client.get(url)
    response = post_action(
        client,
        url,
        {
            "request_key": page.context["form"]["request_key"].value(),
            "skill_set_id": str(wyrd.family.pk),
        },
    )
    assert response.status_code == 302
    record.refresh_from_db()
    assert record.skill_selection.selected_power is None
    assert record.skill_selection.random_attempts[-1]["unavailable_reason"] == (
        "No skill or power has D6 result 3 in Psyrender Wyrd Powers."
    )


@pytest.fixture
@library_setup
def short_family(wyrd):
    a.revise(wyrd.powers["owned"], position=0)
    a.revise(wyrd.powers["primary"], position=0)
    return {
        number: a.create_power(
            f"Short family result {number}", category=wyrd.family, position=number
        )
        for number in range(1, 4)
    }


def _random_power_flow(client, monkeypatch, wyrd, *rolls):
    data = wyrd.advancement
    _load_rolls(monkeypatch, 12, *rolls)
    record = _start(client, data)
    _post_roll(client, data, record)
    url = _choose_result(client, data, record, data.results["random"])
    return record, url


def test_review_keeps_the_recorded_die_after_a_result_leaves_the_picklist(
    client, monkeypatch, wyrd
):
    record, url = _random_power_flow(client, monkeypatch, wyrd, 2)
    roll = client.get(url).context["form"]
    assert (
        post_action(
            client,
            url,
            {
                "request_key": roll["request_key"].value(),
                "skill_set_id": str(wyrd.family.pk),
            },
        ).status_code
        == 302
    )
    review = post_action(client, url, {"continue": "1"})
    assert review.status_code == 302
    a.remove_picklist_member(
        record.outcome.operation.slot.picklist.members.get(
            pickable=wyrd.advancement.results["random"]
        )
    )

    page = client.get(review.url)
    assert page.status_code == 200
    choice = page.context["review_choice"]
    assert choice["title"] == str(wyrd.powers["primary"])
    assert choice["roll"] == 2
    response = post_action(
        client, review.url, {"review": page.context["form"]["review"].value()}
    )
    assert response.status_code == 200
    record.refresh_from_db()
    assert record.state == ActionRecord.State.STARTED


class TestShortPowerFamilies:
    """Short power tables keep D6 draws and skip empty faces automatically."""

    @pytest.mark.parametrize(
        "wyrd",
        [("Haunt", "Psyrender Wyrd Powers"), ("Haunt", "Bonecrusher Wyrd Powers")],
        indirect=True,
    )
    @pytest.mark.parametrize("landed", [1, 3])
    def test_one_request_rolls_past_empty_faces_and_keeps_every_die_when_resumed(
        self, client, monkeypatch, wyrd, short_family, landed
    ):
        data = wyrd.advancement
        record, url = _random_power_flow(client, monkeypatch, wyrd, 6, 4, landed)
        page = client.get(url)
        payload = {
            "request_key": page.context["form"]["request_key"].value(),
            "skill_set_id": str(wyrd.family.pk),
        }
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        attempts = record.skill_selection.random_attempts
        assert [attempt["roll"] for attempt in attempts] == [6, 4, landed]
        assert [attempt["is_available"] for attempt in attempts] == [False, False, True]
        assert record.skill_selection.selected_power == short_family[landed]
        assert list(
            LedgerEvent.objects.filter(pk__in=[row["event_id"] for row in attempts])
            .order_by("created", "id")
            .values_list("dice", "roll")
        ) == [("d6", 6), ("d6", 4), ("d6", landed)]
        with operation(data.gang, actor=data.owner) as op:
            replayed = op.record_skill_roll(
                record,
                data.outcome.resolve_advancement,
                payload["request_key"],
                pickable_id=data.results["random"].pk,
                skill_set_id=wyrd.family.pk,
            )
        assert replayed == attempts[-1]
        assert post_action(client, url, payload).status_code == 302
        resumed = client.get(
            reverse("n26-action-flow", args=[data.fighter.pk, record.pk, "resume"]),
            follow=True,
        )
        assert short_family[landed].name in resumed.content.decode()
        assert "No skill or power has D6 result 6" in resumed.content.decode()
        _confirm(client, post_action(client, url, {"continue": "1"}))
        record.refresh_from_db()
        assert record.skill_selection.skill_assignment.power == short_family[landed]
        assert len(record.skill_selection.random_attempts) == 3
        assert (
            LedgerEvent.objects.filter(
                action_record=record, kind=LedgerEvent.Kind.ROLLED
            ).count()
            == 4
        )
        data.gang.refresh_from_db()
        assert_reconciled(data.gang)

    def test_a_manual_empty_roll_is_saved_until_the_player_rolls_again(
        self, client, monkeypatch, wyrd, short_family
    ):
        record, url = _random_power_flow(client, monkeypatch, wyrd, 5, 2)
        payload = {
            "request_key": str(uuid4()),
            "skill_set_id": str(wyrd.family.pk),
            "rolled": "6",
            "roll_mode": "record",
        }
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        assert record.skill_selection.selected_power is None
        assert [row["roll"] for row in record.skill_selection.random_attempts] == [6]
        assert "No skill or power has D6 result 6" in client.get(url).content.decode()
        payload.pop("rolled")
        payload.update(request_key=str(uuid4()), roll_mode="roll")
        payload.pop("command_key", None)
        payload.pop("revision", None)
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        assert record.skill_selection.selected_power == short_family[2]
        assert [row["roll"] for row in record.skill_selection.random_attempts] == [
            6,
            5,
            2,
        ]

    def test_switching_to_a_short_family_carries_the_saved_die_before_a_new_roll(
        self, client, monkeypatch, wyrd, short_family
    ):
        data = wyrd.advancement
        record, url = _random_power_flow(client, monkeypatch, wyrd, 4, 3)
        payload = {
            "request_key": str(uuid4()),
            "skill_set_id": str(data.skills["primary"].category_id),
            "rolled": "6",
            "roll_mode": "record",
        }
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        first = record.skill_selection.random_attempts[-1]
        payload = {
            "request_key": str(uuid4()),
            "skill_set_id": str(wyrd.family.pk),
        }
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        carried = record.skill_selection.random_attempts[-1]
        assert carried["roll"] == 6
        assert carried["event_id"] == first["event_id"]
        assert record.skill_selection.selected_power is None
        payload["request_key"] = str(uuid4())
        payload.pop("command_key", None)
        payload.pop("revision", None)
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        assert record.skill_selection.selected_power == short_family[3]
        assert [row["roll"] for row in record.skill_selection.random_attempts] == [
            6,
            6,
            4,
            3,
        ]

    def test_a_gap_inside_the_numbered_family_stays_visible_as_missing_content(
        self, client, monkeypatch, wyrd, short_family
    ):
        a.revise(short_family[2], position=0)
        record, url = _random_power_flow(client, monkeypatch, wyrd, 2)
        assert (
            post_action(
                client,
                url,
                {"request_key": str(uuid4()), "skill_set_id": str(wyrd.family.pk)},
            ).status_code
            == 302
        )
        record.refresh_from_db()
        assert record.skill_selection.selected_power is None
        attempts = record.skill_selection.random_attempts
        assert len(attempts) == 1
        assert attempts[0]["unavailable_reason"] == (
            f"No skill or power has D6 result 2 in {wyrd.family.name}."
        )

    def test_an_owned_power_keeps_its_number_and_requires_the_normal_next_roll(
        self, client, monkeypatch, wyrd, short_family
    ):
        data = wyrd.advancement
        with operation(data.gang, actor=data.owner) as op:
            op.assign(short_family[1], miniature=data.fighter)
        record, url = _random_power_flow(client, monkeypatch, wyrd, 6, 1, 3)
        payload = {"request_key": str(uuid4()), "skill_set_id": str(wyrd.family.pk)}
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        assert record.skill_selection.selected_power is None
        assert [row["roll"] for row in record.skill_selection.random_attempts] == [6, 1]
        payload["request_key"] = str(uuid4())
        payload.pop("command_key", None)
        payload.pop("revision", None)
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        assert record.skill_selection.selected_power == short_family[3]

    def test_a_constant_empty_dice_source_saves_a_bounded_batch_then_can_continue(
        self, client, monkeypatch, wyrd, short_family
    ):
        record, url = _random_power_flow(client, monkeypatch, wyrd, *([6] * 100), 2)
        payload = {"request_key": str(uuid4()), "skill_set_id": str(wyrd.family.pk)}
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        assert record.skill_selection.selected_power is None
        assert len(record.skill_selection.random_attempts) == 100
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        assert len(record.skill_selection.random_attempts) == 100
        payload["request_key"] = str(uuid4())
        payload.pop("command_key", None)
        payload.pop("revision", None)
        assert post_action(client, url, payload).status_code == 302
        record.refresh_from_db()
        assert record.skill_selection.selected_power == short_family[2]

    @pytest.mark.parametrize("size", [1, 5])
    def test_other_short_families_use_their_full_numbered_table(
        self, client, monkeypatch, wyrd, short_family, size
    ):
        for number, power in short_family.items():
            if number > size:
                a.revise(power, position=0)
        for number in range(4, size + 1):
            short_family[number] = a.create_power(
                f"Extra numbered power {number}", category=wyrd.family, position=number
            )
        record, url = _random_power_flow(client, monkeypatch, wyrd, 6, size)
        assert (
            post_action(
                client,
                url,
                {"request_key": str(uuid4()), "skill_set_id": str(wyrd.family.pk)},
            ).status_code
            == 302
        )
        record.refresh_from_db()
        assert record.skill_selection.selected_power == short_family[size]
        assert [row["roll"] for row in record.skill_selection.random_attempts] == [
            6,
            size,
        ]

    def test_archived_and_staged_powers_do_not_extend_a_short_live_table(
        self, client, monkeypatch, wyrd, short_family
    ):
        a.create_power(
            "Archived result", category=wyrd.family, position=5, archived=True
        )
        a.create_power("Staged result", category=wyrd.family, position=6, staged=True)
        record, url = _random_power_flow(client, monkeypatch, wyrd, 6, 2)
        assert (
            post_action(
                client,
                url,
                {"request_key": str(uuid4()), "skill_set_id": str(wyrd.family.pk)},
            ).status_code
            == 302
        )
        record.refresh_from_db()
        assert record.skill_selection.selected_power == short_family[2]
        assert [row["roll"] for row in record.skill_selection.random_attempts] == [6, 2]

    def test_a_category_containing_skills_keeps_the_normal_single_d6_draw(
        self, client, monkeypatch, wyrd, short_family
    ):
        a.create_skill("Mixed result", category=wyrd.family, position=4)
        record, url = _random_power_flow(client, monkeypatch, wyrd, 6)
        assert (
            post_action(
                client,
                url,
                {"request_key": str(uuid4()), "skill_set_id": str(wyrd.family.pk)},
            ).status_code
            == 302
        )
        record.refresh_from_db()
        assert record.skill_selection.selected_power is None
        assert [row["roll"] for row in record.skill_selection.random_attempts] == [6]

    def test_more_unrollable_powers_do_not_add_queries_to_an_automatic_reroll(
        self, client, monkeypatch, wyrd, short_family
    ):
        data = wyrd.advancement
        with operation(data.gang, actor=data.owner) as op:
            op.assign(short_family[1], miniature=data.fighter)
        record, url = _random_power_flow(client, monkeypatch, wyrd, 6, 1, 6, 1, 6, 1)

        def post_roll():
            return post_action(
                client,
                url,
                {"request_key": str(uuid4()), "skill_set_id": str(wyrd.family.pk)},
            )

        assert post_roll().status_code == 302
        with CaptureQueriesContext(connection) as small:
            assert post_roll().status_code == 302
        for number in range(12):
            a.create_power(f"Unrollable extra {number}", category=wyrd.family)
        with CaptureQueriesContext(connection) as large:
            assert post_roll().status_code == 302
        assert len(large) == len(small)
        record.refresh_from_db()
        assert [row["roll"] for row in record.skill_selection.random_attempts] == [
            6,
            1,
            6,
            1,
            6,
            1,
        ]

"""Battle and action attribution preserves selected historical cycle identities."""

from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models.deletion import RestrictedError
from django.http import QueryDict

from gyrinx.site.models import Availability, FeatureFlag
from n26.core import cycles
from n26.core import schedule as s
from n26.core.battle_workflow import perform
from n26.core.campaigns import campaign_operation
from n26.core.cycle_context import CycleContext
from n26.core.cycle_data import ref_data, template_data
from n26.core.models import (
    Battle,
    BattleCommand,
    CampaignCycle,
    CampaignScheduleTemplate,
    LedgerEvent,
)
from n26.core.operations import Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.flags import CYCLE_TRACKING
from n26.library import authoring as a
from n26.tests.sandbox.actions import found_campaign, found_gang, hire, join_campaign

pytestmark = pytest.mark.django_db


@pytest.fixture
def table(campaign_type, gang_type, make_profile, counter_tracking):
    owner = User.objects.create_user("cycle-context-owner")
    flag = FeatureFlag.objects.create(
        slug=CYCLE_TRACKING, name="Campaign cycles", availability=Availability.EVERYONE
    )
    campaign = found_campaign("Ash Road", campaign_type, owner=owner)
    gang = found_gang("Ash Walkers", gang_type, owner=owner, budget=1000)
    join_campaign(gang, campaign)
    fighter = hire(gang, make_profile("Walker", price=100), "Ada")
    template = CampaignScheduleTemplate.objects.create(
        name=s.DEFAULT_TEMPLATE.name, definition=template_data(s.DEFAULT_TEMPLATE)
    )
    cycles.configure(
        campaign,
        actor=owner,
        template_id=template.pk,
        current_position=0,
        mode="repeating",
        request_key=uuid4(),
        calendar=s.CycleCalendar(date(2026, 11, 1)),
    )
    state = cycles.load(campaign)
    return SimpleNamespace(
        owner=owner,
        flag=flag,
        campaign=campaign,
        gang=gang,
        fighter=fighter,
        state=state,
        context=CycleContext(
            campaign_id=str(campaign.pk), cycle_id=state.current_cycle_id
        ),
    )


def record_battle(table, **kwargs):
    with campaign_operation(table.campaign, actor=table.owner) as act:
        return act.record_battle(
            date=date(2026, 11, 7),
            scenario="Street fight",
            gangs=[table.gang],
            **kwargs,
        )


def battle_data(**fields):
    data = QueryDict(mutable=True)
    data.update(
        {
            "request_key": str(uuid4()),
            "scenario": "Street fight",
            "date": "2026-11-07",
            **fields,
        }
    )
    return data


class TestBattleCycles:
    def test_default_recording_uses_the_current_cycle_and_closed_flags_keep_legacy_behaviour(
        self, table
    ):
        battle = record_battle(table)
        assert str(battle.cycle_id) == table.state.current_cycle_id
        table.flag.availability = Availability.OFF
        table.flag.save()
        assert record_battle(table).cycle_id is None
        with pytest.raises(Refusal, match="not available"):
            record_battle(table, cycle=s.SavedCycleRef(table.state.current_cycle_id))

    def test_projected_selection_saves_the_prefix_once_without_starting_it(self, table):
        selected = s.project(table.state)[3]
        first = record_battle(table, cycle=selected.ref)
        second = record_battle(table, cycle=selected.ref)
        assert first.cycle_id == second.cycle_id
        after = cycles.load(table.campaign)
        assert len(after.cycles) == 5
        assert after.current_cycle_id == table.state.current_cycle_id
        assert not table.campaign.cycle_transitions.exists()
        assert_reconciled(table.gang)

    def test_outer_rollback_removes_battle_and_projected_prefix_together(self, table):
        with pytest.raises(RuntimeError):
            with transaction.atomic():
                record_battle(table, cycle=s.project(table.state)[3].ref)
                raise RuntimeError("Rollback")
        assert not Battle.objects.exists()
        assert CampaignCycle.objects.count() == 1

    def test_foreign_cycle_selection_is_refused(self, table, campaign_type):
        other = found_campaign("Elsewhere", campaign_type, owner=table.owner)
        with campaign_operation(other, actor=table.owner) as act:
            with pytest.raises(Refusal, match="campaign"):
                act.record_battle(
                    date=date(2026, 11, 7),
                    scenario="Wrong cycle",
                    cycle=s.SavedCycleRef(table.state.current_cycle_id),
                )

    def test_new_workflow_retries_replay_before_a_battle_is_created_twice(self, table):
        data = battle_data()
        for _ in range(2):
            saved = perform(
                table.campaign,
                table.owner,
                type(table.gang).objects.filter(pk=table.gang.pk),
                data,
            )
            assert saved.battle is not None, saved.form.errors
        assert saved.replayed
        assert Battle.objects.count() == BattleCommand.objects.count() == 1
        data["scenario"] = "Different fight"
        refused = perform(
            table.campaign,
            table.owner,
            type(table.gang).objects.filter(pk=table.gang.pk),
            data,
        )
        assert not refused.battle and refused.form.non_field_errors()

    def test_linked_cycles_cannot_be_deleted(self, table):
        battle = record_battle(table)
        with pytest.raises(RestrictedError):
            battle.cycle.delete()


class TestActionCycles:
    def test_application_after_a_campaign_move_keeps_the_original_cycle_on_all_effects(
        self, table, campaign_type
    ):
        counter = a.create_counter("Marks")
        outcome = a.create_outcome(
            "Clear marks", a.apply_changes(a.counter_change(counter, "set", 0))
        )
        action = a.create_action(
            "Cycle maintenance",
            "post_cycle",
            outcomes=[outcome],
            use_price=[{"resource": "credits", "payer": "gang", "amount": 10}],
        )
        with operation(table.gang, actor=table.owner) as op:
            balance = op.assign(counter, miniature=table.fighter)
            op.tally(balance, 4)
            op.assign(action, miniature=table.fighter)
        with operation(
            table.gang, actor=table.owner, cycle_context=table.context
        ) as op:
            record = op.start_action(table.fighter, action, uuid4())
        # Saving and starting a later cycle does not alter the recorded selection.
        for _ in range(4):
            current = cycles.load(table.campaign)
            if current.status == "pre_campaign":
                cycles.start(
                    table.campaign,
                    actor=table.owner,
                    expected_current=current.current_cycle_id,
                    expected_revision=current.revision,
                    request_key=uuid4(),
                )
                current = cycles.load(table.campaign)
            cycles.advance(
                table.campaign,
                actor=table.owner,
                expected_current=current.current_cycle_id,
                expected_revision=current.revision,
                request_key=uuid4(),
            )
        assert cycles.load(table.campaign).current_phase.details.name == "Takeover"
        current = cycles.load(table.campaign)
        with pytest.raises(Refusal, match="recorded activity"):
            cycles.delete_phase(
                table.campaign,
                actor=table.owner,
                phase_id=table.state.current_phase.id,
                expected_revision=current.revision,
                request_key=uuid4(),
            )
        assert not table.context.resolve().archived
        assert cycles.load(table.campaign) == current
        with operation(table.gang, actor=table.owner) as op:
            op.leave_campaign()
        other = found_campaign("Another campaign", campaign_type, owner=table.owner)
        join_campaign(table.gang, other)
        with operation(table.gang, actor=table.owner) as op:
            record = op.review_action(record, outcome=outcome)
            record = op.complete_action(
                record, revision=record.revision, review=record.review, outcome=outcome
            )
            op.append_note(table.fighter, "Unrelated note", note="Unrelated note")
        events = LedgerEvent.objects.filter(action_record=record)
        assert events.count() >= 3
        assert set(events.values_list("cycle_id", flat=True)) == {record.cycle_id}
        assert set(events.values_list("campaign_id", flat=True)) == {table.campaign.pk}
        assert record.cycle.phase.name == "Occupation"
        unrelated = LedgerEvent.objects.filter(note="Unrelated note").get()
        assert unrelated.cycle_id is None and unrelated.campaign_id == other.pk
        assert_reconciled(table.gang)

    def test_flag_off_and_foreign_context_are_refused_before_action_writes(
        self, table, campaign_type
    ):
        table.flag.availability = Availability.OFF
        table.flag.save()
        with pytest.raises(Refusal, match="not available"):
            with operation(table.gang, actor=table.owner, cycle_context=table.context):
                pass
        table.flag.availability = Availability.EVERYONE
        table.flag.save()
        other = found_campaign("Other", campaign_type, owner=table.owner)
        foreign = CycleContext(str(other.pk), table.state.current_cycle_id)
        with pytest.raises(Refusal, match="campaign"):
            with operation(table.gang, actor=table.owner, cycle_context=foreign):
                pass


class TestBattleWorkflowAdapters:
    @pytest.mark.parametrize("native", [False, True])
    def test_archived_battle_confirms_committed_edit_but_refuses_fresh_edits(
        self, client, table, native
    ):
        from django.urls import reverse

        client.force_login(table.owner)
        battle = record_battle(table)
        url = reverse("n26-campaign-edit-battle", args=[table.campaign.pk, battle.pk])
        props = client.get(url).context["battle_editor"]
        data = {**props["values"], "scenario": "Committed before archiving"}
        target = props["action"] if native else props["commandHref"]
        assert client.post(target, data).status_code == (302 if native else 200)
        battle.refresh_from_db()
        with campaign_operation(table.campaign, actor=table.owner) as act:
            act.remove_battle(battle, revision=battle.revision)
        replay = client.post(target, data)
        reload = client.get(url)
        assert (replay.status_code, reload.status_code) == (302 if native else 200, 200)
        assert reload.context["battle_editor"]["archived"]
        count = BattleCommand.objects.count()
        fresh = client.post(
            target, {**data, "request_key": str(uuid4()), "scenario": "Must not save"}
        )
        assert fresh.status_code == (200 if native else 422)
        assert BattleCommand.objects.count() == count
        battle.refresh_from_db()
        assert battle.scenario == "Committed before archiving" and battle.archived
        client.force_login(User.objects.create_user("foreign-recovery-reader"))
        assert client.get(url).status_code == 404
        assert client.post(target, data).status_code == 404

    def test_retained_projection_uses_saved_provenance_without_saving_more_cycles(
        self, client, table
    ):
        import json

        from django.urls import reverse

        client.force_login(table.owner)
        selected = s.project(table.state)[3]
        saved = record_battle(table, cycle=selected.ref)
        count = CampaignCycle.objects.count()
        response = client.get(
            reverse("n26-battle-cycle-options", args=[table.campaign.pk]),
            {"selected": json.dumps(ref_data(selected.ref))},
        )
        choice = next(
            c
            for c in response.json()["choices"]
            if c["value"] == ref_data(selected.ref)
        )
        assert choice["name"] == saved.cycle.name
        assert "Saved" not in choice["label"]
        assert "already saved" in choice["hint"]
        assert CampaignCycle.objects.count() == count
        foreign = {
            "plan_id": str(table.campaign.pk),
            "index": selected.ref.position.index,
        }
        response = client.get(
            reverse("n26-battle-cycle-options", args=[table.campaign.pk]),
            {"selected": json.dumps(foreign)},
        )
        assert all(c["value"] != foreign for c in response.json()["choices"])

    @pytest.mark.parametrize("native", [False, True])
    def test_battle_forms_default_to_current_and_replay_future_selection_once(
        self, client, table, native
    ):
        import json

        from django.urls import reverse

        client.force_login(table.owner)
        page = client.get(reverse("n26-campaign-add-battle", args=[table.campaign.pk]))
        props = page.context["battle_editor"]
        assert json.loads(props["values"]["cycle"]) == {
            "cycle_id": table.state.current_cycle_id
        }
        assert props["cycles"]["choices"][0]["isCurrent"]
        selected = s.project(table.state)[3]
        data = {
            **props["values"],
            "date": "2026-11-07",
            "gangs": json.dumps([str(table.gang.pk)]),
            "cycle": json.dumps(ref_data(selected.ref)),
        }
        target = props["action"] if native else props["commandHref"]
        first, second = client.post(target, data), client.post(target, data)
        assert first.status_code == second.status_code == (302 if native else 200)
        battle = Battle.objects.get(campaign=table.campaign)
        assert battle.cycle.order == 5
        assert table.campaign.cycle_commands.count() == 1
        assert BattleCommand.objects.count() == 1
        assert (
            cycles.load(table.campaign).current_cycle_id == table.state.current_cycle_id
        )

    def test_closed_flag_hides_selection_and_refuses_direct_attribution_writes(
        self, client, table
    ):
        import json

        from django.urls import reverse

        client.force_login(table.owner)
        table.flag.availability = Availability.OFF
        table.flag.save()
        page = client.get(reverse("n26-campaign-add-battle", args=[table.campaign.pk]))
        props = page.context["battle_editor"]
        assert props["cycles"] is None and "cycle" not in props["values"]
        assert (
            client.get(
                reverse("n26-battle-cycle-options", args=[table.campaign.pk])
            ).status_code
            == 404
        )
        data = {
            **props["values"],
            "date": "2026-11-07",
            "cycle": json.dumps(
                ref_data(s.SavedCycleRef(table.state.current_cycle_id))
            ),
        }
        refused = client.post(props["commandHref"], data)
        assert refused.status_code == 422
        assert not Battle.objects.exists()
        data.pop("cycle")
        assert client.post(props["commandHref"], data).status_code == 200
        assert Battle.objects.get().cycle_id is None

    def test_stale_edit_preserves_the_draft_and_requires_review(self, client, table):
        from django.urls import reverse

        client.force_login(table.owner)
        battle = record_battle(table)
        page = client.get(
            reverse("n26-campaign-edit-battle", args=[table.campaign.pk, battle.pk])
        )
        props = page.context["battle_editor"]
        data = {**props["values"], "scenario": "Server name"}
        assert client.post(props["commandHref"], data).status_code == 200
        response = client.post(
            props["commandHref"],
            {**data, "request_key": str(uuid4()), "scenario": "Stale name"},
        )
        assert response.status_code == 409
        assert response.json()["current"]["scenario"] == "Server name"
        assert response.json()["code"] == "revision_conflict"
        battle.refresh_from_db()
        assert battle.scenario == "Server name"

    def test_closed_flag_edit_preserves_existing_cycle_and_removes_its_link(
        self, client, table
    ):
        from django.urls import reverse

        client.force_login(table.owner)
        battle = record_battle(table)
        original = battle.cycle_id
        table.flag.availability = Availability.OFF
        table.flag.save()
        page = client.get(
            reverse("n26-campaign-edit-battle", args=[table.campaign.pk, battle.pk])
        )
        props = page.context["battle_editor"]
        assert (
            client.post(
                props["commandHref"],
                {**props["values"], "scenario": "Edited with flag off"},
            ).status_code
            == 200
        )
        battle.refresh_from_db()
        assert battle.cycle_id == original
        detail = client.get(reverse("n26-battle", args=[table.campaign.pk, battle.pk]))
        assert detail.context["cycle_attribution"] is None
        table.flag.availability = Availability.EVERYONE
        table.flag.save()
        detail = client.get(reverse("n26-battle", args=[table.campaign.pk, battle.pk]))
        assert detail.context["cycle_attribution"]["name"] == "Cycle 1"


@pytest.mark.parametrize("reuse_key", [False, True])
def test_projected_action_selection_and_its_prefix_share_one_transaction(
    table, reuse_key
):
    action = a.create_action("Cycle preparation", "post_cycle")
    with operation(table.gang, actor=table.owner) as op:
        op.assign(action, miniature=table.fighter)
    selected, key = s.project(table.state)[3], uuid4()
    for _ in range(2):
        with cycles.action_operation(
            table.campaign, table.gang, actor=table.owner, target=selected.ref
        ) as op:
            record = op.start_action(table.fighter, action, key)
    assert record.cycle.order == 5
    assert record.action.records.count() == 1
    assert CampaignCycle.objects.count() == 5
    before = cycles.load(table.campaign)
    with pytest.raises(Refusal, match="another action use|different cycle"):
        with cycles.action_operation(
            table.campaign,
            table.gang,
            actor=table.owner,
            target=s.project(before)[0].ref,
        ) as op:
            op.start_action(table.fighter, action, key if reuse_key else uuid4())
    assert CampaignCycle.objects.count() == 5
    assert cycles.load(table.campaign) == before
    assert before.current_cycle_id == table.state.current_cycle_id
    assert_reconciled(table.gang)


@pytest.mark.parametrize("attributed", [False, True])
def test_selecting_a_different_cycle_cannot_update_a_draft_or_save_a_prefix(
    table, attributed
):
    outcome = a.create_outcome("Prepare", a.apply_changes())
    action = a.create_action("Cycle preparation", "post_cycle", outcomes=[outcome])
    with operation(table.gang, actor=table.owner) as op:
        op.assign(action, miniature=table.fighter)
    with operation(
        table.gang,
        actor=table.owner,
        cycle_context=table.context if attributed else None,
    ) as op:
        record = op.start_action(table.fighter, action, uuid4())
    before = cycles.load(table.campaign)
    revision, terms = record.revision, record.terms
    events = LedgerEvent.objects.count()
    with pytest.raises(Refusal, match="different cycle"):
        with cycles.action_operation(
            table.campaign,
            table.gang,
            actor=table.owner,
            target=s.project(before)[3].ref,
        ) as op:
            op.save_action_choices(record, outcome=outcome, terms={"choice": "new"})
    record.refresh_from_db()
    assert record.revision == revision and record.terms == terms
    assert cycles.load(table.campaign) == before
    assert LedgerEvent.objects.count() == events
    with operation(
        table.gang,
        actor=table.owner,
        cycle_context=table.context if attributed else None,
    ) as op:
        record = op.save_action_choices(
            record, outcome=outcome, terms={"choice": "original cycle"}
        )
    assert record.terms["choice"] == "original cycle"
    assert str(record.cycle_id or "") == (table.context.cycle_id if attributed else "")
    assert_reconciled(table.gang)


@pytest.mark.django_db(transaction=True)
def test_concurrent_battle_retries_commit_one_battle_and_one_projected_prefix(table):
    import json
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections, connections

    selected = s.project(table.state)[3]
    data = battle_data(cycle=json.dumps(ref_data(selected.ref)))
    barrier = Barrier(2)

    def submit():
        close_old_connections()
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SET lock_timeout = '5s'")
            barrier.wait(timeout=10)
            saved = perform(
                table.campaign,
                table.owner,
                type(table.gang).objects.filter(pk=table.gang.pk),
                data,
            )
            assert saved.battle is not None, saved.form.errors
            return saved.battle.pk, saved.replayed
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [
            future.result(timeout=20)
            for future in [pool.submit(submit), pool.submit(submit)]
        ]
    assert first[0] == second[0]
    assert {first[1], second[1]} == {False, True}
    assert Battle.objects.count() == BattleCommand.objects.count() == 1
    assert CampaignCycle.objects.count() == 5
    assert cycles.load(table.campaign).current_cycle_id == table.state.current_cycle_id


def test_cycle_choice_reads_remain_bounded_as_saved_history_grows(table):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from n26.core.cycle_selection import options

    with CaptureQueriesContext(connection) as initial:
        small = options(table.campaign)
    cycles.replace_plan(
        table.campaign,
        actor=table.owner,
        steps=table.state.plan.steps,
        mode="repeating",
        expected_revision=table.state.revision,
        request_key=uuid4(),
    )
    state = cycles.load(table.campaign)
    record_battle(table, cycle=s.project(state, limit=60)[-1].ref)
    with CaptureQueriesContext(connection) as expanded:
        large = options(table.campaign)
    assert len(initial) == len(expanded)
    assert len(small["choices"]) == 13
    assert len(large["choices"]) == 62
    assert large["next"] == 2
    selected = {"cycle_id": table.state.current_cycle_id}
    second = options(table.campaign, page=2, selected=selected)
    assert second["choices"][0]["value"] == selected
    assert len(second["choices"]) == 25
    assert {1, 2}.issubset({choice["order"] for choice in second["choices"]})
    fiftieth = table.campaign.cycles.get(order=50)
    boundary = options(table.campaign, selected={"cycle_id": str(fiftieth.pk)})
    assert {49, 50, 51}.issubset({choice["order"] for choice in boundary["choices"]})
    future = options(
        table.campaign, selected={"plan_id": str(state.plan.id), "index": 75}
    )
    target_order = state.plan.starts_after_order + 76
    assert {target_order - 1, target_order, target_order + 1}.issubset(
        {choice["order"] for choice in future["choices"]}
    )


def test_cycle_navigation_shows_recorded_dates_without_storage_status_labels(table):
    from n26.core.cycle_selection import options

    cycles.edit_cycle(
        table.campaign,
        actor=table.owner,
        target=s.SavedCycleRef(table.state.current_cycle_id),
        details=s.CycleDetails(
            table.state.current.details.phase_id,
            starts_on=date(2026, 11, 2),
            ends_on=date(2026, 11, 8),
        ),
        expected_revision=table.state.revision,
        request_key=uuid4(),
        shift_later=True,
    )
    data = options(table.campaign)
    current = next(choice for choice in data["choices"] if choice["isCurrent"])
    assert current["startsOn"] == "2026-11-02" and current["endsOn"] == "2026-11-08"
    assert data["currentValue"] == current["value"]
    assert all(
        word not in choice["label"]
        for choice in data["choices"]
        for word in ("Past", "Saved", "Projected")
    )


@pytest.mark.parametrize("value", ["false", "[]", "{}", "0"])
def test_malformed_optional_cycle_values_are_refused_instead_of_clearing_attribution(
    client, table, value
):
    from django.urls import reverse

    client.force_login(table.owner)
    page = client.get(reverse("n26-campaign-add-battle", args=[table.campaign.pk]))
    props = page.context["battle_editor"]
    response = client.post(
        props["commandHref"], {**props["values"], "date": "2026-11-07", "cycle": value}
    )
    assert response.status_code == 422
    assert "cycle" in response.json()["errors"]
    assert not Battle.objects.exists()


def test_uuid_contexts_are_canonical_for_exact_retries_and_legacy_resume(table):
    from n26.core.fields import to_ulid

    action = a.create_action("Cycle preparation", "post_cycle")
    with operation(table.gang, actor=table.owner) as op:
        op.assign(action, miniature=table.fighter)
    context = CycleContext(
        str(table.campaign.pk.to_uuid()), str(to_ulid(table.context.cycle_id).to_uuid())
    )
    key = uuid4()
    identities = []
    for _ in range(2):
        with operation(table.gang, actor=table.owner, cycle_context=context) as op:
            assert op.cycle_context == table.context
            record = op.start_action(table.fighter, action, key)
            identities.append(record.pk)
    with operation(table.gang, actor=table.owner) as op:
        assert op.start_action(table.fighter, action, key).pk == identities[0]
        assert op.start_action(table.fighter, action, uuid4()).pk == identities[0]
    assert len(set(identities)) == 1
    assert action.records.count() == 1
    assert_reconciled(table.gang)


def test_enabling_the_flag_after_a_lost_creation_response_replays_the_original_unattributed_battle(
    client, table
):
    from django.urls import reverse

    client.force_login(table.owner)
    table.flag.availability = Availability.OFF
    table.flag.save()
    props = client.get(
        reverse("n26-campaign-add-battle", args=[table.campaign.pk])
    ).context["battle_editor"]
    data = {**props["values"], "date": "2026-11-08"}
    assert "cycle" not in data
    assert client.post(props["commandHref"], data).status_code == 200
    table.flag.availability = Availability.EVERYONE
    table.flag.save()
    fresh = client.get(props["action"]).context["battle_editor"]
    assert "cycle" in fresh["values"]
    assert client.post(fresh["commandHref"], data).status_code == 200
    assert Battle.objects.count() == BattleCommand.objects.count() == 1
    assert Battle.objects.get().cycle_id is None


@pytest.mark.parametrize("native", [False, True])
def test_protected_cycle_deletion_keeps_an_open_battle_edit_valid(
    client, table, native
):
    from django.urls import reverse

    battle = record_battle(table)
    client.force_login(table.owner)
    page = client.get(
        reverse("n26-campaign-edit-battle", args=[table.campaign.pk, battle.pk])
    )
    editor = page.context["battle_editor"]
    state = cycles.load(table.campaign)
    with pytest.raises(Refusal, match="recorded activity"):
        cycles.delete_cycle(
            table.campaign,
            actor=table.owner,
            target=s.SavedCycleRef(state.current_cycle_id),
            no_current=True,
            expected_revision=state.revision,
            request_key=uuid4(),
        )
    assert cycles.load(table.campaign) == state
    response = client.post(
        editor["action"] if native else editor["commandHref"], editor["values"]
    )
    assert response.status_code == (302 if native else 200)
    battle.refresh_from_db()
    assert str(battle.cycle_id) == state.current_cycle_id


def test_deleted_cycles_are_absent_from_choices_and_live_neighbours_cross_gaps(table):
    from n26.core.cycle_selection import options

    selected = s.project(table.state)[0]
    battle = record_battle(table, cycle=selected.ref)
    state = cycles.load(table.campaign)
    cycles.plan_cycles(
        table.campaign,
        actor=table.owner,
        count=3,
        expected_revision=state.revision,
        request_key=uuid4(),
    )
    state = cycles.load(table.campaign)
    for cycle in state.cycles[2:5]:
        state = cycles.load(table.campaign)
        cycles.delete_cycle(
            table.campaign,
            actor=table.owner,
            target=s.SavedCycleRef(cycle.id),
            expected_revision=state.revision,
            request_key=uuid4(),
        )
    visible = options(table.campaign)
    assert [c["order"] for c in visible["choices"] if "cycle_id" in c["value"]] == [
        1,
        2,
    ]
    assert visible["adjacent"] == {"anchor": 1, "previous": None, "next": 2}
    state = cycles.load(table.campaign)
    assert (
        options(table.campaign, selected=ref_data(selected.ref))["adjacent"]["previous"]
        == 1
    )
    battle.refresh_from_db()
    assert str(battle.cycle_id) == state.cycles[1].id
    archived = next(c for c in state.cycles if c.archived)
    with pytest.raises(Refusal):
        record_battle(table, cycle=s.SavedCycleRef(archived.id))


@pytest.mark.parametrize("archived_gaps", [False, True])
def test_projected_cycle_neighbours_stay_in_the_projection_after_saved_gaps(
    table, archived_gaps
):
    from n26.core.cycle_selection import options

    state = table.state
    cycles.replace_plan(
        table.campaign,
        actor=table.owner,
        steps=state.plan.steps,
        mode="repeating",
        expected_revision=state.revision,
        request_key=uuid4(),
    )
    state = cycles.load(table.campaign)
    if archived_gaps:
        battle = record_battle(table, cycle=s.project(state)[0].ref)
        state = cycles.load(table.campaign)
        cycles.plan_cycles(
            table.campaign,
            actor=table.owner,
            count=3,
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        state = cycles.load(table.campaign)
        for cycle in state.cycles[2:5]:
            state = cycles.load(table.campaign)
            cycles.delete_cycle(
                table.campaign,
                actor=table.owner,
                target=s.SavedCycleRef(cycle.id),
                expected_revision=state.revision,
                request_key=uuid4(),
            )
        state = cycles.load(table.campaign)
        battle.refresh_from_db()
        assert str(battle.cycle_id) == state.cycles[1].id
    selected = s.project(state)[3]
    display = options(table.campaign, selected=ref_data(selected.ref))
    assert display["adjacent"] == {
        "anchor": selected.order,
        "previous": selected.order - 1,
        "next": selected.order + 1,
    }
    available = {choice["order"] for choice in display["choices"]}
    assert {selected.order - 1, selected.order, selected.order + 1} <= available
    assert not any(
        choice["value"] == {"cycle_id": c.id}
        for choice in display["choices"]
        for c in state.cycles
        if c.archived
    )


def test_legacy_saved_gaps_use_consecutive_selector_positions_without_writes(table):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from n26.core.cycle_display import build, dashboard_summary
    from n26.core.cycle_selection import options
    from n26.core.models import CampaignSchedule

    cycles.plan_cycles(
        table.campaign,
        actor=table.owner,
        count=2,
        expected_revision=table.state.revision,
        request_key=uuid4(),
    )
    state = cycles.load(table.campaign)
    CampaignCycle.objects.filter(pk=state.cycles[1].id).update(archived=True)
    legacy_dates = dict(
        CampaignSchedule.objects.get(campaign=table.campaign).date_settings
    )
    legacy_dates.pop("position_offset")
    CampaignSchedule.objects.filter(campaign=table.campaign).update(
        current_cycle_id=state.cycles[2].id, date_settings=legacy_dates
    )
    before = list(
        CampaignCycle.objects.filter(campaign=table.campaign).order_by("pk").values()
    )
    with CaptureQueriesContext(connection) as queries:
        shown = options(table.campaign)
    assert not any(
        q["sql"].lstrip().startswith(("INSERT", "UPDATE", "DELETE")) for q in queries
    )
    saved = [c for c in shown["choices"] if "cycle_id" in c["value"]]
    assert [(c["order"], c["name"], c["isCurrent"]) for c in saved] == [
        (1, "Cycle 1", False),
        (2, "Cycle 2", True),
    ]
    assert shown["current"] == "Cycle 2"
    assert build(table.campaign, table.owner).currentName == "Cycle 2"
    assert dashboard_summary(table.campaign, table.owner).name == "Cycle 2"
    assert shown["adjacent"] == {"anchor": 2, "previous": 1, "next": 3}
    first = next(c for c in shown["choices"] if c["order"] == 3)
    assert first["value"] == {"plan_id": state.plan.id, "index": 3}
    assert first["startsOn"] == "2026-11-22"
    later = options(table.campaign, selected=first["value"])
    assert later["adjacent"] == {"anchor": 3, "previous": 2, "next": 4}
    assert len({c["order"] for c in shown["choices"]}) == len(shown["choices"])
    assert (
        list(
            CampaignCycle.objects.filter(campaign=table.campaign)
            .order_by("pk")
            .values()
        )
        == before
    )


def test_battle_date_matches_saved_days_and_distant_projection_without_writes(
    table, client
):
    from django.urls import reverse

    client.force_login(table.owner)
    url = reverse("n26-battle-cycle-options", args=[table.campaign.pk])
    saved = CampaignCycle.objects.get(campaign=table.campaign)
    count = CampaignCycle.objects.filter(campaign=table.campaign).count()

    def matching(day):
        response = client.get(url, {"date": day})
        assert response.status_code == 200
        return response.json()["matchingValue"]

    assert matching("2026-11-01") == {"cycle_id": str(saved.pk)}
    assert matching("2026-11-07") == {"cycle_id": str(saved.pk)}
    future = s.project(table.state, limit=42)[-1]
    assert matching(future.ends_on.isoformat()) == ref_data(future.ref)
    assert matching("2026-10-31") is None
    assert matching("9999-12-31") is None
    assert CampaignCycle.objects.filter(campaign=table.campaign).count() == count

    CampaignCycle.objects.filter(pk=saved.pk).update(ends_on=date(2026, 11, 8))
    assert matching("2026-11-08") == ref_data(s.project(table.state)[0].ref)

    CampaignCycle.objects.filter(pk=saved.pk).update(ends_on=None)
    assert matching("2026-11-01") == {"cycle_id": str(saved.pk)}
    assert matching("2026-11-02") is None


def test_battle_date_at_end_of_calendar_stops_navigation_at_last_representable_cycle(
    table,
):
    from n26.core.cycle_data import calendar_data
    from n26.core.cycle_selection import options
    from n26.core.models import CampaignSchedule

    calendar = s.CycleCalendar(date(9990, 1, 1), unit="months")
    CampaignSchedule.objects.filter(campaign=table.campaign).update(
        date_settings=calendar_data(calendar)
    )
    choices = options(table.campaign, battle_date="9999-11-15")
    assert choices["matchingValue"] == {"plan_id": table.state.plan.id, "index": 118}
    assert choices["lastOrder"] == 119
    assert choices["adjacent"] == {"anchor": 119, "previous": 118, "next": None}
    assert choices["choices"][-1]["endsOn"] == "9999-11-30"

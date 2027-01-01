"""Campaign schedule commands preserve history and deliver committed transitions once."""

import importlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from threading import Barrier, Event, Lock, local
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.apps import apps
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connection, connections, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from gyrinx.site.models import Availability, FeatureFlag, Notification
from n26.core import cycles
from n26.core import schedule as s
from n26.core.campaigns import campaign_operation
from n26.core.cycle_data import template_data
from n26.core.models import (
    Assignment,
    Campaign,
    CampaignCycle,
    CampaignCycleCommand,
    CampaignCycleDelivery,
    CampaignCycleTransition,
    CampaignPhase,
    CampaignPlan,
    CampaignSchedule,
    CampaignScheduleTemplate,
    LedgerEvent,
)
from n26.core.operations import Refusal
from n26.core.reconcile import assert_reconciled
from n26.flags import CYCLE_TRACKING, POST_CYCLE_SEQUENCE
from n26.notifications import (
    deliver_cycle_transition,
    retry_pending_cycle_notifications,
)
from n26.tests.sandbox.actions import found_campaign, found_gang, join_campaign

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner():
    return User.objects.create_user("cycle-arbitrator")


@pytest.fixture
def campaign(owner, campaign_type):
    return found_campaign("Ash Road", campaign_type, owner=owner)


@pytest.fixture
def opened():
    return FeatureFlag.objects.create(
        slug=CYCLE_TRACKING, name="Campaign cycles", availability=Availability.EVERYONE
    )


@pytest.fixture
def post_cycle_flag():
    return FeatureFlag.objects.create(
        slug=POST_CYCLE_SEQUENCE,
        name="Post-cycle sequence",
        availability=Availability.EVERYONE,
    )


@pytest.fixture
def template():
    return CampaignScheduleTemplate.objects.create(
        name=s.DEFAULT_TEMPLATE.name,
        system_key=cycles.DEFAULT_TEMPLATE_KEY,
        definition=template_data(s.DEFAULT_TEMPLATE),
    )


@pytest.fixture
def configured(campaign, owner, template, opened):
    cycles.configure(
        campaign,
        actor=owner,
        template_id=template.pk,
        current_position=0,
        mode="repeating",
        request_key=uuid4(),
        calendar=s.CycleCalendar(date(2026, 11, 1)),
    )
    return cycles.load(campaign)


@pytest.fixture
def player(campaign, owner):
    player = User.objects.create_user("cycle-player")
    with campaign_operation(campaign, actor=owner) as act:
        act.invite(player)
    with campaign_operation(campaign, actor=player) as act:
        act.answer_invitation(player, True)
    return player


def start_campaign(campaign, owner):
    with campaign_operation(campaign, actor=owner) as act:
        act.set_status(Campaign.Status.IN_PROGRESS)
    return cycles.load(campaign)


def advance(campaign, owner, before, *, key=None):
    return cycles.advance(
        campaign,
        actor=owner,
        expected_current=before.current_cycle_id,
        expected_revision=before.revision,
        request_key=key or uuid4(),
    )


def concurrent(work):
    barrier = Barrier(2)

    def run():
        close_old_connections()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout = '5s'")
            barrier.wait(timeout=10)
            return work()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run) for _ in range(2)]
        return [future.result(timeout=20) for future in futures]


class TestSetupAndAccess:
    def test_only_authors_can_create_or_export_templates(
        self, owner, configured, campaign, opened
    ):
        count = CampaignScheduleTemplate.objects.count()
        with pytest.raises(Refusal, match="content authors"):
            cycles.create_template(
                actor=owner,
                name="Not authored",
                definition=template_data(s.DEFAULT_TEMPLATE),
            )
        with pytest.raises(Refusal, match="content authors"):
            cycles.save_template(
                campaign,
                actor=owner,
                name="Not authored",
                expected_revision=configured.revision,
                request_key=uuid4(),
            )
        assert CampaignScheduleTemplate.objects.count() == count

    def test_author_admin_keeps_templates_flagged_and_publishes_new_definitions(
        self, client, owner, opened
    ):
        import json

        from django.urls import reverse

        owner.is_staff = True
        owner.save(update_fields=["is_staff"])
        client.force_login(owner)
        url = reverse("admin:n26_campaignscheduletemplate_add")
        assert client.get(url).status_code == 200
        response = client.post(
            url,
            {
                "name": "Authored opening",
                "definition": json.dumps(template_data(s.DEFAULT_TEMPLATE)),
                "_save": "Save",
            },
        )
        assert response.status_code == 302
        authored = CampaignScheduleTemplate.objects.get(name="Authored opening")
        assert authored.owner is None
        assert (
            cycles.templates_for(User.objects.create_user("template-reader"))
            .filter(pk=authored.pk)
            .exists()
        )
        opened.availability = Availability.OFF
        opened.save()
        assert client.get(url).status_code == 403

    def test_custom_setup_without_a_definition_is_refused(
        self, campaign, owner, opened
    ):
        with pytest.raises(Refusal, match="custom schedule"):
            cycles.configure(
                campaign,
                actor=owner,
                template_id="",
                current_position=None,
                mode="fixed",
                request_key=uuid4(),
                calendar=s.CycleCalendar(date(2026, 11, 1)),
            )
        assert not CampaignSchedule.objects.filter(campaign=campaign).exists()

    def test_new_setup_can_save_cycles_without_planning_dates(
        self, campaign, owner, opened, template
    ):
        cycles.configure(
            campaign,
            actor=owner,
            template_id=template.pk,
            current_position=0,
            mode="fixed",
            request_key=uuid4(),
        )
        state = cycles.load(campaign)
        assert state.calendar is None
        assert state.current.details.starts_on is None
        assert state.current.details.ends_on is None

    def test_seeding_the_template_is_repeatable_and_does_not_opt_existing_campaigns_in(
        self, campaign
    ):
        before = (campaign.pk, campaign.name, campaign.status)
        migration = importlib.import_module(
            "n26.core.migrations.0084_campaign_cycles_and_plans"
        )
        migration.seed_schedule_template(apps, None)
        migration.seed_schedule_template(apps, None)
        template = CampaignScheduleTemplate.objects.get(
            system_key=cycles.DEFAULT_TEMPLATE_KEY
        )
        assert [step["count"] for step in template.definition["steps"]] == [3, 1, 3]
        assert not CampaignCycle.objects.exists()
        assert not CampaignSchedule.objects.exists()
        campaign.refresh_from_db()
        assert (campaign.pk, campaign.name, campaign.status) == before

    @pytest.mark.parametrize("occupation", ["Occupation Phase", "Ash Road"])
    def test_shortening_default_phase_names_preserves_campaign_copies_and_custom_names(
        self, campaign, owner, template, opened, occupation
    ):
        template.definition["phases"][0]["details"]["name"] = occupation
        template.definition["phases"][2]["details"]["name"] = "Takeover Phase"
        template.save(update_fields=["definition"])
        authored = CampaignScheduleTemplate.objects.create(
            name="Authored schedule", definition=template.definition
        )
        cycles.configure(
            campaign,
            actor=owner,
            template_id=template.pk,
            current_position=0,
            mode="fixed",
            request_key=uuid4(),
            calendar=s.CycleCalendar(date(2026, 11, 1)),
        )
        before = cycles.load(campaign)
        migration = importlib.import_module(
            "n26.core.migrations.0088_shorten_default_schedule_phase_names"
        )
        migration.shorten_phase_names(apps, None)
        migration.shorten_phase_names(apps, None)
        template.refresh_from_db()
        authored.refresh_from_db()
        assert [
            phase["details"]["name"] for phase in template.definition["phases"]
        ] == [
            "Occupation" if occupation == "Occupation Phase" else occupation,
            "Downtime",
            "Takeover",
        ]
        assert authored.definition["phases"][0]["details"]["name"] == occupation
        assert authored.definition["phases"][2]["details"]["name"] == "Takeover Phase"
        assert cycles.load(campaign) == before

    def test_foreign_template_and_malformed_template_ids_are_refused(
        self, campaign, owner, template, opened
    ):
        foreign_owner = User.objects.create_user("other-author", is_staff=True)
        foreign = cycles.create_template(
            actor=foreign_owner, name="Private", definition=template.definition
        )
        for identity in (foreign.pk, "not-an-id"):
            with pytest.raises(Refusal, match="your schedule templates"):
                cycles.configure(
                    campaign,
                    actor=owner,
                    template_id=identity,
                    current_position=0,
                    mode="fixed",
                    request_key=uuid4(),
                )
        assert not CampaignSchedule.objects.exists()

    def test_missing_flag_refuses_setup_without_writing(
        self, campaign, owner, template
    ):
        with pytest.raises(Refusal, match="not available"):
            cycles.configure(
                campaign,
                actor=owner,
                template_id=template.pk,
                current_position=0,
                mode="fixed",
                request_key=uuid4(),
            )
        assert not CampaignSchedule.objects.exists()
        assert not CampaignCycle.objects.exists()
        assert not CampaignCycleCommand.objects.exists()

    def test_initial_setup_copies_the_template_without_starting(
        self, campaign, owner, template, opened
    ):
        cycles.configure(
            campaign,
            actor=owner,
            template_id=template.pk,
            current_position=3,
            mode="fixed",
            request_key=uuid4(),
        )
        configured = cycles.load(campaign)
        assert len(configured.cycles) == 7
        assert configured.current == configured.cycles[3]
        assert configured.current_phase.details.name == "Downtime"
        assert s.project(configured) == ()
        assert configured.status == "pre_campaign"
        assert not CampaignCycleTransition.objects.exists()
        assert not CampaignCycleDelivery.objects.exists()
        assert len(configured.phases) == 3
        assert CampaignPlan.objects.count() == 1

    def test_an_accepted_player_can_select_but_cannot_manage(
        self, campaign, configured, player
    ):
        target = s.project(configured, limit=2)[-1]
        with pytest.raises(Refusal, match="Only the arbitrator"):
            cycles.edit_cycle(
                campaign,
                actor=player,
                target=target.ref,
                details=s.CycleDetails(target.phase_id),
                expected_revision=configured.revision,
                request_key=uuid4(),
            )
        with campaign_operation(campaign, actor=player) as act:
            selected = cycles.resolve_selection(act, target.ref)
        assert selected.order == 3
        assert CampaignCycle.objects.count() == 3
        assert cycles.load(campaign).current_cycle_id == configured.current_cycle_id
        assert not CampaignCycleTransition.objects.exists()

    def test_disabling_the_flag_preserves_data_and_existing_status_actions(
        self, campaign, owner, configured, opened
    ):
        opened.availability = Availability.OFF
        opened.save()
        with pytest.raises(Refusal, match="not available"):
            advance(campaign, owner, configured)
        with campaign_operation(campaign, actor=owner) as act:
            act.set_status(Campaign.Status.IN_PROGRESS)
        retained = cycles.load(campaign)
        assert retained.current_cycle_id == configured.current_cycle_id
        assert retained.status == "in_progress"
        assert not CampaignCycleTransition.objects.exists()
        opened.availability = Availability.EVERYONE
        opened.save()
        advance(campaign, owner, retained)
        assert cycles.load(campaign).current.order == 2

    def test_status_changes_while_disabled_invalidate_old_phase_reassignments(
        self, campaign, owner, configured, opened
    ):
        opened.availability = Availability.OFF
        opened.save()
        with campaign_operation(campaign, actor=owner) as act:
            act.set_status(Campaign.Status.IN_PROGRESS)
        retained = cycles.load(campaign)
        assert retained.revision == configured.revision + 1
        assert retained.current_cycle_id == configured.current_cycle_id
        opened.availability = Availability.EVERYONE
        opened.save()
        with pytest.raises(cycles.CycleConflict, match="schedule changed"):
            cycles.edit_cycle(
                campaign,
                actor=owner,
                target=s.SavedCycleRef(configured.current_cycle_id),
                details=s.CycleDetails(configured.phases[1].id),
                expected_revision=configured.revision,
                request_key=uuid4(),
            )
        after = cycles.load(campaign)
        assert after == retained
        assert not CampaignCycleTransition.objects.exists()
        assert not CampaignCycleDelivery.objects.exists()
        assert CampaignCycleCommand.objects.count() == 1


class TestMaterialisation:
    @pytest.mark.parametrize("identity", ["", "x" * 27])
    def test_invalid_step_identities_cannot_be_committed_as_a_replacement_plan(
        self, campaign, owner, configured, identity
    ):
        with pytest.raises(Refusal):
            cycles.replace_plan(
                campaign,
                actor=owner,
                steps=(s.PlanStep(identity, configured.current_phase.id, 1),),
                mode="fixed",
                expected_revision=configured.revision,
                request_key=uuid4(),
            )
        assert cycles.load(campaign) == configured
        assert CampaignPlan.objects.count() == 1

    def test_editing_cycle_six_saves_the_prefix_without_starting(
        self, campaign, owner, configured
    ):
        target = s.project(configured, limit=5)[-1]
        result = cycles.edit_cycle(
            campaign,
            actor=owner,
            target=target.ref,
            details=s.CycleDetails(target.phase_id, custom_name="The crossing"),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        after = cycles.load(campaign)
        assert len(after.cycles) == 6
        assert after.current_cycle_id == configured.current_cycle_id
        assert after.cycles[-1].id == result.cycle_id
        assert after.cycles[-1].name == "The crossing"
        assert after.next_position == 6
        assert not CampaignCycleTransition.objects.exists()

    def test_exact_replay_returns_the_receipt_before_checking_a_stale_revision(
        self, campaign, owner, configured
    ):
        target = s.project(configured, limit=3)[-1]
        arguments = dict(
            actor=owner,
            target=target.ref,
            details=s.CycleDetails(target.phase_id),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        first = cycles.edit_cycle(campaign, **arguments)
        replay = cycles.edit_cycle(campaign, **arguments)
        assert replay.replayed
        assert replay.cycle_id == first.cycle_id
        assert replay.revision == first.revision
        assert CampaignCycle.objects.count() == 4
        assert CampaignCycleCommand.objects.count() == 2
        with pytest.raises(cycles.CycleConflict, match="different change"):
            cycles.edit_cycle(
                campaign,
                **{**arguments, "details": s.CycleDetails(target.phase_id, "Other")},
            )

    def test_an_outer_rollback_removes_the_prefix_and_command_receipt(
        self, campaign, owner, configured
    ):
        target = s.project(configured, limit=5)[-1]
        with pytest.raises(RuntimeError, match="cancel"):
            with transaction.atomic():
                cycles.edit_cycle(
                    campaign,
                    actor=owner,
                    target=target.ref,
                    details=s.CycleDetails(target.phase_id),
                    expected_revision=configured.revision,
                    request_key=uuid4(),
                )
                raise RuntimeError("cancel")
        assert cycles.load(campaign) == configured
        assert CampaignCycleCommand.objects.count() == 1

    def test_date_edits_and_replacement_preserve_sources_and_the_saved_tail(
        self, campaign, owner, configured, template
    ):
        target = s.project(configured, limit=4)[-1]
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=target.ref,
            details=s.CycleDetails(target.phase_id),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        before = cycles.load(campaign)
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=s.SavedCycleRef(before.cycles[0].id),
            details=replace(
                before.cycles[0].details,
                starts_on=date(2020, 1, 1),
                ends_on=date(2020, 1, 7),
            ),
            expected_revision=before.revision,
            request_key=uuid4(),
        )
        dated = cycles.load(campaign)
        cycles.apply_template(
            campaign,
            actor=owner,
            template_id=template.pk,
            mode="repeating",
            expected_revision=dated.revision,
            request_key=uuid4(),
        )
        after = cycles.load(campaign)
        assert after.cycles == dated.cycles
        assert [c.source for c in after.cycles] == [c.source for c in before.cycles]
        assert after.current_cycle_id == configured.current_cycle_id
        assert after.next_position == 0
        assert s.project(after, limit=1)[0].order == 6
        assert CampaignPlan.objects.count() == 2


class TestAdvancement:
    def test_entering_a_reward_phase_only_pays_the_entry_award(
        self, campaign, owner, configured, player, gang_type, post_cycle_flag
    ):
        gang = found_gang("Ash choir", gang_type, owner=player, budget=1000)
        join_campaign(gang, campaign)
        downtime = configured.phases[1]
        cycles.edit_phase(
            campaign,
            actor=owner,
            phase_id=downtime.id,
            details=replace(
                downtime.details,
                rewards=s.RewardSettings(
                    win=s.Reward(s.CreditAmount(100), 10),
                    entry_credits=s.CreditAmount(1000),
                ),
            ),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        before = start_campaign(campaign, owner)
        held = list(Assignment.objects.filter(gang_root=gang).order_by("id").values())
        events = LedgerEvent.objects.filter(gang=gang).count()
        credits, rating = gang.credits, gang.rating
        for _ in range(3):
            advance(campaign, owner, before)
            before = cycles.load(campaign)
        gang.refresh_from_db()
        assert before.current_phase.details.name == "Downtime"
        assert (gang.credits, gang.rating) == (credits + 1000, rating)
        assert (
            list(Assignment.objects.filter(gang_root=gang).order_by("id").values())
            == held
        )
        assert LedgerEvent.objects.filter(gang=gang).count() == events + 1
        assert_reconciled(gang)

    def test_phase_entry_remains_claimable_without_post_cycle_flag(
        self, campaign, owner, configured, player, gang_type
    ):
        from n26.core.models import PhaseCreditReceipt
        from n26.core.phase_credits import offers, settle

        gang = found_gang("Ash choir", gang_type, owner=player, budget=1000)
        join_campaign(gang, campaign)
        phase = configured.phases[1]
        cycles.edit_phase(
            campaign,
            actor=owner,
            phase_id=phase.id,
            details=replace(
                phase.details,
                rewards=s.RewardSettings(entry_credits=s.CreditAmount(250)),
            ),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        start_campaign(campaign, owner)
        for _ in range(3):
            advance(campaign, owner, cycles.load(campaign))
        assert not PhaseCreditReceipt.objects.filter(gang=gang).exists()
        (award,) = offers(campaign, gang)
        settle(campaign, gang, player, award.entry, "collect")
        gang.refresh_from_db()
        assert gang.credits == 1250

    def test_saved_future_activation_does_not_consume_another_position(
        self, campaign, owner, configured
    ):
        target = s.project(configured, limit=2)[-1]
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=target.ref,
            details=s.CycleDetails(target.phase_id),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        before = start_campaign(campaign, owner)
        result = advance(campaign, owner, before)
        after = cycles.load(campaign)
        assert after.current.order == 2
        assert len(after.cycles) == len(before.cycles)
        assert after.next_position == before.next_position
        assert result.transition_id
        assert CampaignCycleTransition.objects.count() == 2

    def test_advancement_replay_and_stale_submissions_cannot_skip_a_cycle(
        self, campaign, owner, configured
    ):
        before = start_campaign(campaign, owner)
        key = uuid4()
        first = advance(campaign, owner, before, key=key)
        replay = advance(campaign, owner, before, key=key)
        assert replay.replayed
        assert replay.transition_id == first.transition_id
        with pytest.raises(cycles.CycleConflict, match="schedule changed"):
            advance(campaign, owner, before)
        assert cycles.load(campaign).current.order == 2
        assert CampaignCycleTransition.objects.count() == 2

    def test_finishing_retains_the_final_cycle_and_existing_campaign_status(
        self, campaign, owner, configured
    ):
        before = start_campaign(campaign, owner)
        cycles.replace_plan(
            campaign,
            actor=owner,
            steps=(),
            mode="fixed",
            expected_revision=before.revision,
            request_key=uuid4(),
        )
        before = cycles.load(campaign)
        cycles.finish(
            campaign,
            actor=owner,
            expected_current=before.current_cycle_id,
            expected_revision=before.revision,
            request_key=uuid4(),
        )
        campaign.refresh_from_db()
        assert campaign.status == Campaign.Status.POST_CAMPAIGN
        assert cycles.load(campaign).current == before.current
        assert (
            CampaignCycleTransition.objects.order_by("created").last().kind
            == "finished"
        )


class TestTransitionDelivery:
    def test_a_committed_transition_notifies_once_across_task_redelivery(
        self, campaign, owner, configured, player, task_queue
    ):
        with task_queue.capture():
            start_campaign(campaign, owner)
        assert CampaignCycleDelivery.objects.count() == 1
        assert Notification.objects.count() == 0
        task_queue.deliver_all()
        first = CampaignCycleDelivery.objects.get()
        assert first.notification_id
        assert first.delivered_at
        assert Notification.objects.get(pk=first.notification_id).owner == player
        task_queue.redeliver_last("deliver_cycle_transition")
        assert Notification.objects.count() == 1


@pytest.mark.django_db(transaction=True)
class TestConcurrentWriters:
    def test_a_snapshot_cannot_mix_its_header_with_a_concurrent_saved_prefix(
        self, campaign, owner, configured
    ):
        locked, writing = Event(), Event()
        marker = local()
        original = cycles._load_locked
        target = s.project(configured, limit=3)[-1].ref

        def read_locked(fresh):
            if getattr(marker, "reader", False):
                locked.set()
                assert writing.wait(timeout=10)
            return original(fresh)

        def read():
            close_old_connections()
            marker.reader = True
            try:
                return cycles.load(Campaign.objects.get(pk=campaign.pk))
            finally:
                connections.close_all()

        def write():
            close_old_connections()
            try:
                assert locked.wait(timeout=10)
                writing.set()
                with campaign_operation(
                    Campaign.objects.get(pk=campaign.pk),
                    actor=User.objects.get(pk=owner.pk),
                ) as act:
                    cycles.resolve_selection(act, target)
            finally:
                connections.close_all()

        with patch("n26.core.cycles._load_locked", side_effect=read_locked):
            with ThreadPoolExecutor(max_workers=2) as pool:
                reader = pool.submit(read)
                writer = pool.submit(write)
                before = reader.result(timeout=20)
                writer.result(timeout=20)
        assert len(before.cycles) == before.next_position == 1
        after = cycles.load(campaign)
        assert len(after.cycles) == after.next_position == 4

    def test_two_selections_materialise_the_same_prefix_once(
        self, campaign, owner, configured
    ):
        target = s.project(configured, limit=5)[-1].ref

        def select():
            fresh = Campaign.objects.get(pk=campaign.pk)
            actor = User.objects.get(pk=owner.pk)
            with campaign_operation(fresh, actor=actor) as act:
                return cycles.resolve_selection(act, target).pk

        first, second = concurrent(select)
        assert first == second
        assert CampaignCycle.objects.count() == 6
        assert cycles.load(campaign).current_cycle_id == configured.current_cycle_id
        assert not CampaignCycleTransition.objects.exists()

    def test_two_advancements_with_one_request_key_commit_one_transition(
        self, campaign, owner, configured
    ):
        before = start_campaign(campaign, owner)
        key = uuid4()

        def submit():
            return advance(
                Campaign.objects.get(pk=campaign.pk),
                User.objects.get(pk=owner.pk),
                before,
                key=key,
            )

        results = concurrent(submit)
        assert sum(result.replayed for result in results) == 1
        assert len({result.transition_id for result in results}) == 1
        assert cycles.load(campaign).current.order == 2
        assert CampaignCycleTransition.objects.count() == 2

    def test_two_different_advancements_from_one_baseline_cannot_skip_a_cycle(
        self, campaign, owner, configured
    ):
        before = start_campaign(campaign, owner)

        def submit():
            try:
                advance(
                    Campaign.objects.get(pk=campaign.pk),
                    User.objects.get(pk=owner.pk),
                    before,
                )
            except cycles.CycleConflict:
                return "conflict"
            return "saved"

        assert sorted(concurrent(submit)) == ["conflict", "saved"]
        assert cycles.load(campaign).current.order == 2
        assert CampaignCycle.objects.count() == 2


class TestSnapshotQueries:
    def test_more_saved_cycles_do_not_add_queries(self, campaign, owner, configured):
        with CaptureQueriesContext(connection) as small:
            cycles.load(campaign)
        target = s.project(configured, limit=6)[-1]
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=target.ref,
            details=s.CycleDetails(target.phase_id),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        with CaptureQueriesContext(connection) as large:
            cycles.load(campaign)
        assert len(large) == len(small)


class TestRetainedDelivery:
    def test_later_flag_changes_and_departure_do_not_retract_committed_delivery(
        self, campaign, owner, configured, player, opened, task_queue
    ):
        with task_queue.capture():
            start_campaign(campaign, owner)
        opened.availability = Availability.OFF
        opened.save()
        campaign.participants.filter(user=player).delete()
        task_queue.deliver_all()
        assert Notification.objects.count() == 1
        assert CampaignCycleDelivery.objects.get().notification_id

    def test_a_failure_after_notification_creation_rolls_back_both_records(
        self, campaign, owner, configured, player, task_queue
    ):
        with task_queue.capture():
            start_campaign(campaign, owner)
        delivery = CampaignCycleDelivery.objects.get()
        with patch.object(
            CampaignCycleDelivery, "save", side_effect=RuntimeError("crash")
        ):
            with pytest.raises(RuntimeError, match="crash"):
                deliver_cycle_transition.func(str(delivery.transition_id))
        assert Notification.objects.count() == 0
        delivery.refresh_from_db()
        assert delivery.notification_id is None
        deliver_cycle_transition.func(str(delivery.transition_id))
        assert Notification.objects.count() == 1

    def test_pending_delivery_recovers_when_publish_fails_after_commit(
        self, campaign, owner, configured, player, task_queue
    ):
        with patch("n26.notifications.deliver_cycle_transition") as task:
            task.enqueue.side_effect = RuntimeError("publish failed")
            with task_queue.capture():
                start_campaign(campaign, owner)
        assert (
            CampaignCycleDelivery.objects.filter(delivered_at__isnull=True).count() == 1
        )
        assert Notification.objects.count() == 0
        retry_pending_cycle_notifications.func()
        assert Notification.objects.count() == 1


def test_phase_correction_receipt_keeps_the_previous_cycle_number(
    campaign, owner, template, opened
):
    cycles.configure(
        campaign,
        actor=owner,
        template_id=template.pk,
        current_position=1,
        mode="fixed",
        number_cycles_by_phase=True,
        request_key=uuid4(),
    )
    before = start_campaign(campaign, owner)
    next_phase = next(
        p for p in before.phases if p.id != before.current.details.phase_id
    )
    cycles.edit_cycle(
        campaign,
        actor=owner,
        target=s.SavedCycleRef(before.current_cycle_id),
        details=replace(before.current.details, phase_id=next_phase.id),
        expected_revision=before.revision,
        request_key=uuid4(),
    )
    receipt = campaign.cycle_transitions.get(kind="phase_changed").receipt
    assert receipt["previous_cycle"] == "Cycle 1.2"
    assert receipt["current_cycle"] == "Cycle 2.1"


class TestCrossCampaignValidation:
    def test_a_phase_kept_only_by_transition_history_is_archived(
        self, campaign, owner, configured
    ):
        cycles.duplicate_phase(
            campaign,
            actor=owner,
            phase_id=configured.current_phase.id,
            name="Interlude",
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        copied = cycles.load(campaign)
        phase_id = copied.phases[-1].id
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=s.SavedCycleRef(copied.current_cycle_id),
            details=replace(copied.current.details, phase_id=phase_id),
            expected_revision=copied.revision,
            request_key=uuid4(),
        )
        before = start_campaign(campaign, owner)
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=s.SavedCycleRef(before.current_cycle_id),
            details=replace(
                before.current.details, phase_id=configured.current_phase.id
            ),
            expected_revision=before.revision,
            request_key=uuid4(),
        )
        after = cycles.load(campaign)
        transitions = list(
            CampaignCycleTransition.objects.values_list(
                "pk", "current_phase_id", "previous_phase_id"
            )
        )
        cycles.delete_phase(
            campaign,
            actor=owner,
            phase_id=phase_id,
            expected_revision=after.revision,
            request_key=uuid4(),
        )
        assert CampaignPhase.objects.get(pk=phase_id).archived
        assert (
            list(
                CampaignCycleTransition.objects.values_list(
                    "pk", "current_phase_id", "previous_phase_id"
                )
            )
            == transitions
        )

    def test_a_cycle_cannot_take_a_foreign_phase(
        self, campaign, owner, configured, campaign_type
    ):
        other = found_campaign("Other road", campaign_type, owner=owner)
        foreign = CampaignPhase.objects.create(campaign=other, name="Foreign")
        cycle = CampaignCycle.objects.get(pk=configured.current_cycle_id)
        cycle.phase = foreign
        with pytest.raises(ValidationError, match="phase from this campaign"):
            cycle.full_clean()
        assert cycles.load(campaign) == configured


class TestDatesFromProgression:
    @pytest.fixture
    def undated(self, campaign, owner, template, opened):
        cycles.configure(
            campaign,
            actor=owner,
            template_id=template.pk,
            current_position=0,
            mode="repeating",
            request_key=uuid4(),
        )
        return cycles.load(campaign)

    def test_start_advance_and_finish_fill_dates_and_replays_keep_them(
        self, campaign, owner, undated
    ):
        with patch(
            "n26.core.cycles.timezone.now",
            return_value=datetime(2026, 11, 1, 12, tzinfo=UTC),
        ):
            state = start_campaign(campaign, owner)
        assert state.current.details.starts_on == date(2026, 11, 1)
        assert state.current.details.ends_on is None
        key = uuid4()
        with patch(
            "n26.core.cycles.timezone.now",
            return_value=datetime(2026, 11, 8, 12, tzinfo=UTC),
        ):
            first = advance(campaign, owner, state, key=key)
        saved = cycles.load(campaign)
        assert saved.cycles[0].details.ends_on == date(2026, 11, 8)
        assert saved.current.details.starts_on == date(2026, 11, 8)
        assert advance(campaign, owner, state, key=key).replayed
        assert cycles.load(campaign) == saved
        assert campaign.cycle_transitions.filter(pk=first.transition_id).count() == 1
        with patch(
            "n26.core.cycles.timezone.now",
            return_value=datetime(2026, 11, 15, 12, tzinfo=UTC),
        ):
            cycles.finish(
                campaign,
                actor=owner,
                expected_current=saved.current_cycle_id,
                expected_revision=saved.revision,
                request_key=uuid4(),
            )
        assert cycles.load(campaign).current.details.ends_on == date(2026, 11, 15)

    def test_same_day_progression_keeps_the_schedule_editable(
        self, campaign, owner, undated
    ):
        with patch(
            "n26.core.cycles.timezone.now",
            return_value=datetime(2026, 11, 8, 12, tzinfo=UTC),
        ):
            state = start_campaign(campaign, owner)
            for _ in range(3):
                advance(campaign, owner, state)
                state = cycles.load(campaign)
        s.validate_cycle_dates(state.cycles)
        assert all(c.details.starts_on == date(2026, 11, 8) for c in state.cycles)
        assert all(c.details.ends_on == date(2026, 11, 8) for c in state.cycles[:-1])
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=s.SavedCycleRef(state.current.id),
            details=replace(
                state.current.details,
                custom_name="The siege",
                ends_on=date(2026, 11, 9),
            ),
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        assert cycles.load(campaign).current.details.custom_name == "The siege"

    def test_start_uses_the_local_day_and_finishing_via_campaign_status_fills_the_end(
        self, campaign, owner, undated
    ):
        with (
            timezone.override("Pacific/Auckland"),
            patch(
                "n26.core.cycles.timezone.now",
                return_value=datetime(2026, 11, 1, 23, 30, tzinfo=UTC),
            ),
        ):
            cycles.start(
                campaign,
                actor=owner,
                expected_current=undated.current_cycle_id,
                expected_revision=undated.revision,
                request_key=uuid4(),
            )
            with campaign_operation(campaign, actor=owner) as act:
                act.set_status(Campaign.Status.POST_CAMPAIGN)
        current = cycles.load(campaign).current
        assert current.details.starts_on == current.details.ends_on == date(2026, 11, 2)

    def test_existing_planned_dates_are_preserved(self, campaign, owner, configured):
        original = configured.current.details
        state = start_campaign(campaign, owner)
        advance(campaign, owner, state)
        assert cycles.load(campaign).cycles[0].details == original

    @pytest.mark.parametrize("day", [8, 16])
    def test_mixed_planned_and_blank_dates_keep_later_advances_possible(
        self, campaign, owner, configured, day
    ):
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=s.SavedCycleRef(configured.current.id),
            details=replace(
                configured.current.details,
                starts_on=None if day == 8 else configured.current.details.starts_on,
                ends_on=None,
            ),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        with patch(
            "n26.core.cycles.timezone.now",
            return_value=datetime(2026, 11, day, 12, tzinfo=UTC),
        ):
            before = start_campaign(campaign, owner)
            key = uuid4()
            advance(campaign, owner, before, key=key)
            state = cycles.load(campaign)
            assert advance(campaign, owner, before, key=key).replayed
            assert cycles.load(campaign) == state
            advance(campaign, owner, state)
        after = cycles.load(campaign)
        assert after.current.order == 3
        assert after.cycles[0].details.ends_on == (
            date(2026, 11, 8) if day == 8 else None
        )
        s.validate_cycle_dates(after.cycles)

    def test_configuring_a_running_campaign_dates_only_the_current_cycle(
        self, campaign, owner, template, opened
    ):
        with campaign_operation(campaign, actor=owner) as act:
            act.set_status(Campaign.Status.IN_PROGRESS)
        with patch(
            "n26.core.cycles.timezone.now",
            return_value=datetime(2026, 11, 8, 12, tzinfo=UTC),
        ):
            cycles.configure(
                campaign,
                actor=owner,
                template_id=template.pk,
                current_position=2,
                mode="fixed",
                request_key=uuid4(),
            )
        state = cycles.load(campaign)
        assert state.current.details.starts_on == date(2026, 11, 8)
        assert all(
            c.details.starts_on is None
            for c in state.cycles
            if c.id != state.current.id
        )
        assert all(c.details.ends_on is None for c in state.cycles)

    @pytest.mark.parametrize(
        "bound,value", [("starts_on", date(2099, 1, 1)), ("ends_on", date(2000, 1, 1))]
    )
    def test_incompatible_planned_bounds_do_not_block_progression(
        self, campaign, owner, undated, bound, value
    ):
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=s.SavedCycleRef(undated.current.id),
            details=replace(undated.current.details, **{bound: value}),
            expected_revision=undated.revision,
            request_key=uuid4(),
        )
        state = start_campaign(campaign, owner)
        advance(campaign, owner, state)
        original = cycles.load(campaign).cycles[0].details
        assert getattr(original, bound) == value
        assert (
            getattr(original, "ends_on" if bound == "starts_on" else "starts_on")
            is None
        )


class TestStoredCycleDates:
    def test_settings_preserve_saved_dates_and_materialisation_stores_future_ranges(
        self, campaign, owner, configured
    ):
        original = configured.cycles
        start = original[-1].details.ends_on + timedelta(days=8)
        cycles.replace_plan(
            campaign,
            actor=owner,
            steps=s.editable_steps(configured),
            mode="repeating",
            calendar=s.CycleCalendar(start, 2),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        state = cycles.load(campaign)
        assert state.cycles == original
        selected = s.project(state)[2]
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=selected.ref,
            details=s.CycleDetails(
                selected.phase_id,
                starts_on=selected.starts_on,
                ends_on=selected.ends_on,
            ),
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        saved = list(campaign.cycles.order_by("order"))
        assert all(cycle.starts_on and cycle.ends_on for cycle in saved)
        assert saved[-1].starts_on == selected.starts_on
        assert saved[-1].ends_on == selected.ends_on
        assert campaign.cycle_transitions.count() == 0

    def test_overlap_refusal_rolls_back_the_prefix_and_receipt(
        self, campaign, owner, configured
    ):
        target = s.project(configured)[2]
        original = configured.current.details
        count = campaign.cycle_commands.count()
        with pytest.raises(Refusal, match="overlap"):
            cycles.edit_cycle(
                campaign,
                actor=owner,
                target=target.ref,
                details=s.CycleDetails(
                    target.phase_id,
                    starts_on=original.starts_on,
                    ends_on=original.ends_on,
                ),
                expected_revision=configured.revision,
                request_key=uuid4(),
            )
        assert cycles.load(campaign) == configured
        assert campaign.cycle_commands.count() == count

    def test_unchanged_settings_preserve_monthly_anchor_and_revision(
        self, campaign, owner, configured
    ):
        first_start = configured.current.details.ends_on + timedelta(days=8)
        cycles.replace_plan(
            campaign,
            actor=owner,
            steps=s.editable_steps(configured),
            mode="repeating",
            calendar=s.CycleCalendar(first_start, unit="months"),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        before = cycles.load(campaign)
        cycles.replace_plan(
            campaign,
            actor=owner,
            steps=s.editable_steps(before),
            mode="repeating",
            calendar=s.CycleCalendar(s.project(before)[0].starts_on, unit="months"),
            expected_revision=before.revision,
            request_key=uuid4(),
        )
        assert cycles.load(campaign) == before


class TestIndependentlyOptionalCycleDates:
    @pytest.mark.parametrize(
        "start,end",
        [
            (None, None),
            (date(2026, 11, 1), None),
            (None, date(2026, 11, 7)),
            (date(2026, 11, 1), date(2026, 11, 7)),
        ],
    )
    def test_each_date_state_persists_and_exact_retries_keep_identity(
        self, campaign, owner, configured, start, end
    ):
        selected = configured.current
        args = dict(
            actor=owner,
            target=s.SavedCycleRef(selected.id),
            details=replace(selected.details, starts_on=start, ends_on=end),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        result = cycles.edit_cycle(campaign, **args)
        after = cycles.load(campaign)
        assert (after.current.details.starts_on, after.current.details.ends_on) == (
            start,
            end,
        )
        assert after.current.id == selected.id
        assert after.current.source == selected.source
        assert cycles.edit_cycle(campaign, **args).replayed
        assert cycles.load(campaign) == after
        assert result.transition_id is None
        assert campaign.cycle_transitions.count() == 0
        with pytest.raises(cycles.CycleKeyConflict):
            cycles.edit_cycle(
                campaign,
                **{**args, "details": replace(args["details"], custom_name="Changed")},
            )

    def test_manual_end_date_alignment_shifts_only_known_later_bounds_atomically(
        self, campaign, owner, configured
    ):
        cycles.replace_plan(
            campaign,
            actor=owner,
            steps=configured.plan.steps,
            mode="repeating",
            clear_calendar=True,
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        state = cycles.load(campaign)
        target = s.project(state)[1]
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=target.ref,
            details=s.CycleDetails(target.phase_id, ends_on=date(2026, 11, 20)),
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        state = cycles.load(campaign)
        second = state.cycles[1]
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=s.SavedCycleRef(second.id),
            details=replace(second.details, starts_on=date(2026, 11, 10)),
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        state = cycles.load(campaign)
        first = state.current
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=s.SavedCycleRef(first.id),
            details=replace(first.details, ends_on=None),
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        state = cycles.load(campaign)
        args = dict(
            actor=owner,
            target=s.SavedCycleRef(first.id),
            details=replace(state.current.details, ends_on=date(2026, 11, 12)),
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        count = campaign.cycle_commands.count()
        with pytest.raises(Refusal, match="overlap"):
            cycles.edit_cycle(campaign, **args)
        assert cycles.load(campaign) == state
        assert campaign.cycle_commands.count() == count
        cycles.edit_cycle(campaign, **args, shift_later=True)
        after = cycles.load(campaign)
        assert after.cycles[1].details.starts_on == date(2026, 11, 13)
        assert after.cycles[1].details.ends_on is None
        assert after.cycles[2].details.starts_on is None
        assert after.cycles[2].details.ends_on == date(2026, 11, 23)
        assert [(c.id, c.source) for c in after.cycles] == [
            (c.id, c.source) for c in state.cycles
        ]
        assert after.current.id == state.current.id
        assert after.calendar is None
        assert cycles.edit_cycle(campaign, **args, shift_later=True).replayed
        assert cycles.load(campaign) == after


@pytest.mark.django_db(transaction=True)
def test_concurrent_date_edits_cannot_commit_overlapping_ranges(
    campaign, owner, configured
):
    target = s.project(configured)[1]
    cycles.edit_cycle(
        campaign,
        actor=owner,
        target=target.ref,
        details=s.CycleDetails(
            target.phase_id, starts_on=target.starts_on, ends_on=target.ends_on
        ),
        expected_revision=configured.revision,
        request_key=uuid4(),
    )
    before = cycles.load(campaign)
    targets = iter(before.cycles[1:])
    selection = Lock()
    start = before.cycles[-1].details.ends_on + timedelta(days=8)

    def edit():
        with selection:
            selected = next(targets)
        try:
            cycles.edit_cycle(
                campaign,
                actor=owner,
                target=s.SavedCycleRef(selected.id),
                details=replace(
                    selected.details, starts_on=start, ends_on=start + timedelta(days=6)
                ),
                expected_revision=before.revision,
                request_key=uuid4(),
                shift_later=True,
            )
            return "saved"
        except cycles.CycleConflict:
            return "stale"

    assert sorted(concurrent(edit)) == ["saved", "stale"]
    s.validate_cycle_dates(cycles.load(campaign).cycles)


@pytest.mark.django_db(transaction=True)
def test_concurrent_workers_create_one_inbox_notification(
    campaign, owner, configured, player, task_queue
):
    start_campaign(campaign, owner)
    delivery = CampaignCycleDelivery.objects.get()
    baseline = Notification.objects.count()
    results = concurrent(
        lambda: deliver_cycle_transition.func(str(delivery.transition_id))
    )
    delivery.refresh_from_db()
    assert sum(results) == 1
    assert delivery.notification_id
    assert Notification.objects.count() == baseline + 1


class TestScheduleDeletion:
    def test_recorded_cycle_deletion_refuses_atomically_and_unused_deletion_replays(
        self, campaign, owner, configured
    ):
        from n26.core.cycle_context import CycleContext, lock_campaign
        from n26.core.models import Battle

        before = start_campaign(campaign, owner)
        selected = before.current
        with campaign_operation(campaign, actor=owner) as act:
            battle = act.record_battle(date=date(2026, 11, 4), scenario="Deletion QA")
            battle.result = Battle.Result.DRAW
            battle.save(update_fields=["result"])
        battle.refresh_from_db()
        revision = battle.revision
        transitions = list(CampaignCycleTransition.objects.values())
        commands = CampaignCycleCommand.objects.count()
        inputs = dict(
            actor=owner,
            target=s.SavedCycleRef(selected.id),
            no_current=True,
            expected_revision=before.revision,
            request_key=uuid4(),
        )
        for _ in range(2):
            with pytest.raises(Refusal, match="recorded activity"):
                cycles.delete_cycle(campaign, **inputs)
        battle.refresh_from_db()
        assert str(battle.cycle_id) == selected.id
        assert battle.result == Battle.Result.DRAW
        assert battle.revision == revision
        assert cycles.load(campaign) == before
        assert CampaignCycleCommand.objects.count() == commands
        assert list(CampaignCycleTransition.objects.values()) == transitions
        context = CycleContext(str(campaign.pk), selected.id)
        with transaction.atomic():
            assert str(lock_campaign(context, owner).pk) == selected.id

        future = s.project(before)[0]
        unused_inputs = dict(
            inputs, target=future.ref, no_current=False, request_key=uuid4()
        )
        first = cycles.delete_cycle(campaign, **unused_inputs)
        assert cycles.delete_cycle(campaign, **unused_inputs).replayed
        assert first.transition_id is None
        assert CampaignCycle.objects.get(
            source_plan_id=future.source.position.plan_id,
            source_position=future.source.position.index,
        ).archived
        with pytest.raises(cycles.CycleKeyConflict):
            cycles.delete_cycle(campaign, **dict(unused_inputs, no_current=True))
        battle.refresh_from_db()
        assert str(battle.cycle_id) == selected.id and battle.revision == revision
        assert list(CampaignCycleTransition.objects.values()) == transitions

    def test_global_phase_deletion_archives_saved_occurrences_and_filters_future_without_deliveries(
        self, campaign, owner, configured
    ):
        state = start_campaign(campaign, owner)
        target = s.project(state, limit=6)[-1]
        cycles.edit_cycle(
            campaign,
            actor=owner,
            target=target.ref,
            details=s.CycleDetails(target.phase_id),
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        state = cycles.load(campaign)
        before = (
            CampaignCycleTransition.objects.count(),
            CampaignCycleDelivery.objects.count(),
            LedgerEvent.objects.count(),
        )
        cycles.delete_phase(
            campaign,
            actor=owner,
            phase_id=state.phases[2].id,
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        after = cycles.load(campaign)
        assert [c.id for c in after.cycles if c.archived] == [
            c.id for c in state.cycles[4:]
        ]
        assert after.current == state.current
        assert after.cycles[:4] == state.cycles[:4]
        assert all(p.phase_id != state.phases[2].id for p in s.project(after))
        assert (
            CampaignCycleTransition.objects.count(),
            CampaignCycleDelivery.objects.count(),
            LedgerEvent.objects.count(),
        ) == before

    def test_stale_and_unauthorised_deletions_write_nothing(
        self, campaign, owner, configured
    ):
        other = User.objects.create_user("deletion-intruder")
        inputs = dict(
            target=s.SavedCycleRef(configured.current_cycle_id),
            no_current=True,
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        with pytest.raises(Refusal):
            cycles.delete_cycle(campaign, actor=other, **inputs)
        with pytest.raises(cycles.CycleConflict):
            cycles.delete_cycle(
                campaign,
                actor=owner,
                **{**inputs, "expected_revision": configured.revision + 1},
            )
        assert not CampaignCycle.objects.filter(archived=True).exists()
        assert cycles.load(campaign) == configured


def test_unchanged_schedule_save_keeps_deletion_continuation(
    campaign, owner, template, opened
):
    cycles.configure(
        campaign,
        actor=owner,
        template_id=template.pk,
        current_position=3,
        mode="repeating",
        request_key=uuid4(),
    )
    state = cycles.load(campaign)
    cycles.delete_phase(
        campaign,
        actor=owner,
        phase_id=state.current_phase.id,
        no_current=True,
        expected_revision=state.revision,
        request_key=uuid4(),
    )
    state = cycles.load(campaign)
    following = s.project(state)
    assert following[0].phase_id == state.phases[2].id
    result = cycles.replace_plan(
        campaign,
        actor=owner,
        steps=state.plan.steps,
        mode="repeating",
        expected_revision=state.revision,
        request_key=uuid4(),
    )
    assert result.revision == state.revision
    assert cycles.load(campaign) == state
    assert s.project(cycles.load(campaign)) == following


class TestPhaseCredits:
    @pytest.fixture
    def downtime(self, configured, campaign, owner):
        phase = configured.phases[1]
        cycles.edit_phase(
            campaign,
            actor=owner,
            phase_id=phase.id,
            details=replace(
                phase.details,
                rewards=s.RewardSettings(
                    entry_credits=s.CreditAmount(25, s.DiceAmount(2, 3, 10))
                ),
            ),
            expected_revision=configured.revision,
            request_key=uuid4(),
        )
        before = start_campaign(campaign, owner)
        for _ in range(3):
            advance(campaign, owner, before)
            before = cycles.load(campaign)
        return before

    def test_new_budget_precedes_automatic_phase_credits(
        self, post_cycle_flag, downtime, campaign, owner, player, gang_type
    ):
        from n26.core.models import PhaseCreditReceipt

        gang = found_gang("Ash choir", gang_type, owner=player)
        with campaign_operation(campaign, actor=owner) as op:
            op.set_budget(1000)
            op.add_gang(gang)
            op.add_gang(gang)
        gang.refresh_from_db()
        receipt = PhaseCreditReceipt.objects.get(gang=gang)
        assert receipt.method == "automatic"
        assert receipt.payment.credits_delta < 0
        assert gang.credits == 1000 - receipt.payment.credits_delta
        assert_reconciled(gang)

    def test_join_during_downtime_then_collect_afterwards_once(
        self, downtime, campaign, owner, player, gang_type, client, endpoint_result
    ):
        from django.urls import reverse

        from n26.core.models import PhaseCreditReceipt
        from n26.core.phase_credits import offers

        gang = found_gang("Ash choir", gang_type, owner=player, budget=1000)
        join_campaign(gang, campaign)
        advance(campaign, owner, downtime)
        (award,) = offers(campaign, gang)
        assert award.eligible
        url = reverse("n26-phase-credits", args=[campaign.pk, gang.pk])
        client.force_login(player)
        player_props = client.get(url).context["props"]
        assert player_props["awards"][0]["eligible"]
        data = {"entry": str(award.entry.pk), "method": "collect"}
        result = endpoint_result(client.post(url, data))
        assert (
            result["message"]
            == f"Collected {result['receipt']['amount']}¢ in phase credits."
        )
        assert result["entry"] == data["entry"]
        assert result["payments"] == []
        assert (
            result["receipt"]
            == client.get(url).context["props"]["awards"][0]["receipt"]
        )
        client.force_login(owner)
        assert (
            client.get(url).context["props"]["recoveryKey"]
            != player_props["recoveryKey"]
        )
        assert endpoint_result(client.post(url, data))["receipt"] == result["receipt"]
        receipt = PhaseCreditReceipt.objects.get()
        assert receipt.actor == player and sum(receipt.rolls) == 2
        amount = 25 + sum(n * i for i, n in enumerate(receipt.rolls, 1)) * 10
        gang.refresh_from_db()
        assert gang.credits == 1000 + amount
        assert receipt.payment.cycle_id == award.entry.current_cycle_id
        assert_reconciled(gang)

    def test_pending_grant_uses_current_timeline_and_paid_grant_keeps_history(
        self, downtime, campaign, owner, player, gang_type, client
    ):
        from django.urls import reverse

        advance(campaign, owner, downtime)
        gang = found_gang("Late gang", gang_type, owner=player, budget=1000)
        join_campaign(gang, campaign)
        url = reverse("n26-phase-credits", args=[campaign.pk, gang.pk])
        client.force_login(owner)

        def award():
            (row,) = client.get(url).context["props"]["awards"]
            return row

        row = award()
        assert not row["eligible"] and row["cycle"] == "Cycle 4"
        entry = campaign.cycle_transitions.get(pk=row["entry"])
        # Archived cycles leave gaps in the stored order.
        campaign.cycles.filter(order=2).update(archived=True)
        assert award()["cycle"] == "Cycle 3"
        CampaignSchedule.objects.filter(campaign=campaign).update(
            number_cycles_by_phase=True
        )
        assert award()["cycle"] == "Cycle 2.1"
        campaign.cycles.filter(pk=entry.current_cycle_id).update(
            custom_name="Market week"
        )
        assert award()["cycle"] == "Market week"
        assert (
            client.post(
                url, {"entry": row["entry"], "method": "grant", "note": "Late arrival"}
            ).status_code
            == 200
        )
        assert award()["cycle"] == entry.receipt["current_cycle"] == "Cycle 4"

    def test_legacy_grant_uses_live_cycle_when_block_is_available(
        self, downtime, campaign, owner, player, gang_type, client
    ):
        from django.urls import reverse

        gang = found_gang("Late gang", gang_type, owner=player, budget=1000)
        join_campaign(gang, campaign)
        campaign.cycle_transitions.filter(
            current_cycle_id=downtime.current_cycle_id
        ).update(phase_occurrence_id=None)
        CampaignSchedule.objects.filter(campaign=campaign).update(
            number_cycles_by_phase=True
        )
        client.force_login(owner)
        url = reverse("n26-phase-credits", args=[campaign.pk, gang.pk])
        (row,) = client.get(url).context["props"]["awards"]
        assert not row["eligible"] and row["cycle"] == "Cycle 2.1"
        campaign.cycles.filter(pk=downtime.current_cycle_id).update(
            phase_occurrence_id=None
        )
        (row,) = client.get(url).context["props"]["awards"]
        assert row["cycle"] == "Cycle 4"

    def test_late_join_requires_noted_grant_or_matching_manual_payment(
        self, downtime, campaign, owner, player, gang_type, client
    ):
        from django.urls import reverse

        from n26.core.models import PhaseCreditReceipt
        from n26.core.operations import operation
        from n26.core.phase_credits import offers

        advance(campaign, owner, downtime)
        for method in ["grant", "paid"]:
            gang = found_gang(method, gang_type, owner=player, budget=1000)
            join_campaign(gang, campaign)
            (award,) = offers(campaign, gang)
            assert not award.eligible
            url = reverse("n26-phase-credits", args=[campaign.pk, gang.pk])
            data = {"entry": str(award.entry.pk), "method": method}
            client.force_login(player)
            assert client.get(url).context["props"]["awards"] == []
            assert client.post(url, data).status_code == 422
            client.force_login(owner)
            assert client.post(url, data).status_code == 422
            data["note"] = "Agreed catch-up payment"
            if method == "paid":
                with operation(gang, actor=owner) as op:
                    payment = op.adjust_credits(65, "Downtime")
                data["payment"] = str(payment.pk)
            assert client.post(url, data).status_code == 200
            receipt = PhaseCreditReceipt.objects.get(gang=gang)
            assert receipt.method == method and receipt.note == data["note"]
            gang.refresh_from_db()
            if method == "paid":
                assert gang.credits == 1065 and receipt.payment == payment
            assert_reconciled(gang)

    def test_a_recorded_award_survives_cycle_archival(
        self, downtime, campaign, player, owner, gang_type
    ):
        from n26.core.cycle_context import CycleContext
        from n26.core.operations import operation
        from n26.core.phase_credits import offers, settle

        gang = found_gang("Ash Choir", gang_type, owner=player, budget=1000)
        join_campaign(gang, campaign)
        (award,) = offers(campaign, gang)
        advance(campaign, owner, downtime)
        cycle = award.entry.current_cycle
        cycle.archived = True
        cycle.save(update_fields=["archived"])
        with pytest.raises(Refusal, match="deleted"):
            with operation(
                gang, actor=player, cycle_context=CycleContext.from_cycle(cycle)
            ):
                pass
        receipt = settle(campaign, gang, player, award.entry, "collect")
        assert receipt.payment.cycle_id == cycle.pk
        assert settle(campaign, gang, player, award.entry, "collect") == receipt
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_destroying_a_gang_removes_the_phase_receipt_and_its_payment(
        self, downtime, campaign, player, gang_type
    ):
        from n26.core.deletion import destroy_gang
        from n26.core.models import PhaseCreditReceipt
        from n26.core.phase_credits import offers, settle

        gang = found_gang("Ash Choir", gang_type, owner=player, budget=1000)
        join_campaign(gang, campaign)
        (award,) = offers(campaign, gang)
        receipt = settle(campaign, gang, player, award.entry, "collect")
        destroy_gang(gang)
        assert not PhaseCreditReceipt.objects.filter(pk=receipt.pk).exists()
        assert not LedgerEvent.objects.filter(pk=receipt.payment_id).exists()

    @pytest.mark.parametrize("method", ["collect", "grant", "paid"])
    def test_destroying_a_campaign_preserves_its_gang_payment(
        self, downtime, campaign, owner, player, gang_type, method
    ):
        from n26.core.deletion import destroy_campaign
        from n26.core.models import PhaseCreditReceipt
        from n26.core.operations import operation
        from n26.core.phase_credits import offers, settle

        gang = found_gang("Ash Choir", gang_type, owner=player, budget=1000)
        join_campaign(gang, campaign)
        payment_id = ""
        if method == "paid":
            with operation(gang, actor=owner) as op:
                payment_id = str(op.adjust_credits(65, "Downtime").pk)
        (award,) = offers(campaign, gang)
        receipt = settle(
            campaign,
            gang,
            owner,
            award.entry,
            method,
            "Paid at the table",
            payment_id,
        )
        payment = receipt.payment
        destroy_campaign(campaign)
        assert not PhaseCreditReceipt.objects.filter(pk=receipt.pk).exists()
        payment.refresh_from_db()
        assert payment.campaign_id is None and payment.gang_id == gang.pk
        gang.refresh_from_db()
        assert payment.cycle_id is None
        assert gang.credits == 1000 - payment.credits_delta
        assert_reconciled(gang)

    @pytest.mark.django_db(transaction=True)
    def test_simultaneous_collections_share_the_roll_and_payment(
        self, downtime, campaign, owner, player, gang_type
    ):
        from n26.core.phase_credits import offers, settle

        gang = found_gang("Ash choir", gang_type, owner=player, budget=1000)
        join_campaign(gang, campaign)
        (award,) = offers(campaign, gang)

        def collect():
            local_gang = type(gang).objects.get(pk=gang.pk)
            return settle(campaign, local_gang, player, award.entry, "collect")

        a, b = concurrent(collect)
        assert a == b and a.payment_id == b.payment_id
        gang.refresh_from_db()
        assert_reconciled(gang)

    @pytest.mark.parametrize("tracking", [True, False])
    def test_gangs_joining_after_play_stops_need_a_grant(
        self, downtime, campaign, owner, player, gang_type, opened, tracking
    ):
        from n26.core.phase_credits import offers

        active = found_gang("Active gang", gang_type, owner=player, budget=1000)
        join_campaign(active, campaign)
        if not tracking:
            opened.delete()
        with campaign_operation(campaign, actor=owner) as act:
            act.set_status(
                Campaign.Status.PRE_CAMPAIGN
                if tracking
                else Campaign.Status.POST_CAMPAIGN
            )
        late = found_gang("Late gang", gang_type, owner=player, budget=1000)
        join_campaign(late, campaign)
        assert offers(campaign, active)[0].eligible
        assert not offers(campaign, late)[0].eligible

    def test_resuming_without_tracking_reopens_the_original_phase_award(
        self, downtime, campaign, owner, player, gang_type, opened
    ):
        from n26.core.phase_credits import offers, settle

        active = found_gang("Active gang", gang_type, owner=player, budget=1000)
        join_campaign(active, campaign)
        (award,) = offers(campaign, active)
        receipt = settle(campaign, active, player, award.entry, "collect")
        opened.delete()
        for status in [Campaign.Status.PRE_CAMPAIGN, Campaign.Status.IN_PROGRESS]:
            with campaign_operation(campaign, actor=owner) as act:
                act.set_status(status)
        late = found_gang("Late gang", gang_type, owner=player, budget=1000)
        join_campaign(late, campaign)
        FeatureFlag.objects.create(
            slug=CYCLE_TRACKING,
            name="Campaign cycles",
            availability=Availability.EVERYONE,
        )
        (reopened,) = offers(campaign, late)
        assert reopened.eligible and reopened.entry == award.entry
        assert settle(campaign, active, player, reopened.entry, "collect") == receipt
        assert (
            settle(campaign, late, player, reopened.entry, "collect").entry
            == award.entry
        )

    def test_recurring_downtimes_keep_distinct_awards_with_constant_read_queries(
        self, downtime, campaign, owner, player, gang_type
    ):
        from n26.core.phase_credits import offers, pending_cycle_names

        gang = found_gang("Ash choir", gang_type, owner=player, budget=1000)
        join_campaign(gang, campaign)
        with CaptureQueriesContext(connection) as first:
            (original,) = offers(campaign, gang)
        before = downtime
        for _ in range(7):
            advance(campaign, owner, before)
            before = cycles.load(campaign)
        with CaptureQueriesContext(connection) as repeated:
            earlier, later = offers(campaign, gang)
        assert earlier.entry == original.entry and later.entry != original.entry
        assert earlier.eligible and later.eligible
        assert len(first) == len(repeated)

        CampaignSchedule.objects.filter(campaign=campaign).update(
            number_cycles_by_phase=True
        )
        state = cycles.load(campaign)
        expected = {c.id: state.cycle_name(c) for c in state.cycles if not c.archived}
        for awards in [(earlier,), (earlier, later)]:
            ids = {award.entry.current_cycle_id for award in awards}
            fresh = Campaign.objects.get(pk=campaign.pk)
            with CaptureQueriesContext(connection) as queries:
                names = pending_cycle_names(fresh, ids)
            assert len(queries) == 2
            assert names == {pk: expected[str(pk)] for pk in ids}

    def test_campaign_table_shows_collection_receipts_and_arbitrator_grants(
        self, downtime, campaign, owner, player, gang_type
    ):
        from n26.core.phase_credits import offers, settle, table_actions

        active = found_gang("Ash Choir", gang_type, owner=player, budget=1000)
        join_campaign(active, campaign)
        ids = [str(active.pk)]
        with CaptureQueriesContext(connection) as one:
            assert (
                table_actions(campaign, ids, arbitrator=False)[ids[0]]
                == "Collect phase credits"
            )
        (award,) = offers(campaign, active)
        settle(campaign, active, player, award.entry, "collect")
        advance(campaign, owner, downtime)
        late = found_gang("Furnace Hounds", gang_type, owner=player, budget=1000)
        join_campaign(late, campaign)
        ids.append(str(late.pk))
        with CaptureQueriesContext(connection) as two:
            assert table_actions(campaign, ids, arbitrator=True) == {
                ids[0]: "View phase receipts",
                ids[1]: "Review phase credits",
            }
        assert len(one) == len(two)
        assert table_actions(campaign, ids, arbitrator=False) == {
            ids[0]: "View phase receipts"
        }
        active.refresh_from_db()
        assert_reconciled(active)

    def test_another_gang_payment_cannot_settle_an_award_and_feature_access_is_required(
        self, downtime, campaign, owner, player, gang_type, opened, client
    ):
        from django.urls import reverse

        from n26.core.models import PhaseCreditReceipt
        from n26.core.operations import operation
        from n26.core.phase_credits import offers

        gang = found_gang("Ash Choir", gang_type, owner=player, budget=1000)
        other = found_gang("Furnace Hounds", gang_type, owner=player, budget=1000)
        for member in [gang, other]:
            join_campaign(member, campaign)
        with operation(other, actor=owner) as op:
            payment = op.adjust_credits(55, "Downtime payment")
        (award,) = offers(campaign, gang)
        url = reverse("n26-phase-credits", args=[campaign.pk, gang.pk])
        client.force_login(owner)
        data = {
            "entry": str(award.entry.pk),
            "method": "paid",
            "payment": str(payment.pk),
            "note": "Paid earlier",
        }
        assert client.post(url, data).status_code == 422
        client.force_login(User.objects.create_user("other-player"))
        assert client.get(url).status_code == 404
        client.force_login(player)
        opened.delete()
        assert client.post(url, {**data, "method": "collect"}).status_code == 404
        assert not PhaseCreditReceipt.objects.exists()
        gang.refresh_from_db()
        assert gang.credits == 1000
        assert_reconciled(gang)


@pytest.mark.parametrize(
    ("number_by_phase", "custom_name", "expected"),
    [
        (False, "", "Cycle 5"),
        (True, "", "Cycle 3.1"),
        (True, "Last stand", "Last stand"),
    ],
)
def test_gang_sheet_cycle_name_matches_the_dashboard_after_an_archive(
    campaign,
    owner,
    template,
    opened,
    post_cycle_flag,
    number_by_phase,
    custom_name,
    expected,
):
    from n26.core.cycle_display import current_cycle_summary, dashboard_summary

    cycles.configure(
        campaign,
        actor=owner,
        template_id=template.pk,
        current_position=5,
        mode="fixed",
        number_cycles_by_phase=number_by_phase,
        request_key=uuid4(),
    )
    state = start_campaign(campaign, owner)
    # Leave a gap in stored order within the current phase.
    campaign.cycles.filter(order=5).update(archived=True)
    campaign.cycles.filter(pk=state.current_cycle_id).update(custom_name=custom_name)
    campaign.refresh_from_db()

    summary = current_cycle_summary(campaign.pk, owner)
    assert summary.name == dashboard_summary(campaign, owner).name == expected
    assert summary.phase == "Takeover"


def test_a_current_cycle_without_a_phase_block_still_names_itself(
    campaign, owner, template, opened, post_cycle_flag
):
    """A current cycle with no phase block still appears on the gang sheet."""
    from n26.core.cycle_display import current_cycle_summary

    cycles.configure(
        campaign,
        actor=owner,
        template_id=template.pk,
        current_position=5,
        mode="fixed",
        number_cycles_by_phase=True,
        request_key=uuid4(),
    )
    state = start_campaign(campaign, owner)
    campaign.cycles.filter(pk=state.current_cycle_id).update(phase_occurrence=None)

    summary = current_cycle_summary(campaign.pk, owner)

    assert summary.name == "Cycle 6"
    assert summary.phase == "Takeover"


def test_post_cycle_dashboard_collapses_only_multiple_visible_gangs(
    post_cycle_flag, configured, campaign, owner, player, gang_type, client
):
    from bs4 import BeautifulSoup
    from django.urls import reverse

    from n26.core.cycle_display import editor_url

    for name, leader in (("Ash Lanterns", player), ("Iron Choir", owner)):
        gang = found_gang(name, gang_type, owner=leader, budget=1000)
        join_campaign(gang, campaign)
    url = reverse("n26-campaign", args=[campaign.pk])

    def dashboard(user, path=url):
        client.force_login(user)
        page = client.get(path)
        assert page.status_code == 200
        return BeautifulSoup(page.content, "html.parser").select_one(
            "#campaign-cycle-summary #post-cycle"
        )

    start_campaign(campaign, owner)
    assert dashboard(owner) is None
    end = editor_url(campaign, "advance")
    editor = client.get(end, headers={"Accept": "application/json"}).json()["schedule"][
        "editor"
    ]
    response = client.post(end, editor["values"])
    assert response.status_code == 302
    assert response.url.endswith("#post-cycle")
    handoff = dashboard(owner, response.url)
    assert handoff is not None and handoff.find_parent("details").has_attr("open")

    overview = dashboard(owner)
    assert overview is not None
    disclosure = overview.find_parent("details")
    assert disclosure is not None and not disclosure.has_attr("open")
    assert "Show 2 gangs" in disclosure.summary.get_text(" ", strip=True)
    assert len(overview.select("tbody tr")) == 2

    own = dashboard(player, response.url)
    assert own is not None and own.find_parent("details") is None
    assert len(own.select("tbody tr")) == 1
    assert "Ash Lanterns" in own.get_text()
    assert "Iron Choir" not in own.get_text()


def test_post_cycle_handoff(
    endpoint_result,
    post_cycle_flag,
    configured,
    campaign,
    owner,
    player,
    gang_type,
    client,
    make_profile,
    counter_tracking,
):
    from bs4 import BeautifulSoup
    from django.urls import reverse

    from n26.core.action_stages import record_home
    from n26.core.deletion import destroy_campaign
    from n26.core.models import ActionRecord
    from n26.core.models.cycle import CycleIncomeReceipt, PhaseCreditReceipt

    phase = configured.phases[1]
    cycles.edit_phase(
        campaign,
        actor=owner,
        phase_id=phase.id,
        details=replace(
            phase.details, rewards=s.RewardSettings(entry_credits=s.CreditAmount(250))
        ),
        expected_revision=configured.revision,
        request_key=uuid4(),
    )
    gang = found_gang("Ash Lanterns", gang_type, owner=player, budget=1000)
    join_campaign(gang, campaign)
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.tests.sandbox.actions import hire

    fighter = hire(gang, make_profile("Hunter"), "Vesper")
    glitches = authoring.create_counter("Glitches")
    outcome = authoring.create_outcome(
        "Evolve suit",
        authoring.apply_changes(authoring.counter_change(glitches, "set", 0)),
    )
    offered = authoring.create_action(
        "Suit evolution", "post_cycle", outcomes=[outcome]
    )
    income = authoring.create_counter("Income")
    with operation(gang, actor=player) as op:
        op.assign(offered, miniature=fighter)
        op.tally(op.assign(glitches, miniature=fighter), 1)
        op.tally(op.assign(income, gang=gang), 5)
    client.force_login(player)
    gang_url = reverse("n26-gang", args=[gang.pk])
    assert client.get(gang_url).context["campaign_current_cycle"] is None
    state = start_campaign(campaign, owner)
    for _ in range(3):
        state = cycles.load(campaign)
        advance(campaign, owner, state)
    receipt = PhaseCreditReceipt.objects.get(gang=gang)
    assert receipt.method == "automatic"
    assert receipt.payment.credits_delta == -250
    gang_page = client.get(gang_url)
    gang_html = BeautifulSoup(gang_page.content, "html.parser")
    first = gang_html.select_one("#n26-campaign-state dl > div")
    assert first is not None
    assert first.dt.get_text(strip=True) == "Phase and cycle"
    assert first.dd.get_text(" ", strip=True) == "Downtime Cycle 4"
    current_cycle = cycles.load(campaign).current
    assert first.a["href"] == reverse(
        "n26-campaign-cycle", args=[campaign.pk, current_cycle.id]
    )
    post_cycle = gang_html.select_one("#n26-campaign-state #post-cycle")
    assert post_cycle is not None
    assert gang_html.select_one('a[href="#post-cycle"]') is None
    assert [label.get_text(strip=True) for label in post_cycle.select("dt")] == [
        "Cycle income",
        "Fighter actions",
        "Phase entry credits",
    ]
    assert "250¢ received" in post_cycle.get_text()
    late = found_gang("Sump Saints", gang_type, owner=player, budget=500)
    with campaign_operation(campaign, actor=owner) as act:
        act.add_gang(late)
        act.add_gang(late)
    late.refresh_from_db()
    assert late.credits == 750
    assert PhaseCreditReceipt.objects.filter(gang=late).count() == 1
    url = reverse("n26-post-cycle", args=[campaign.pk, gang.pk, state.current.id])
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    props = response.context["props"]
    assert props["arbitrator"]
    assert props["income"]["amount"] == 5
    assert sum(source["value"] for source in props["income"]["sources"]) == 5
    (row,) = props["fighters"]
    assert (row["name"], row["profile"]) == ("Vesper", "Hunter")
    (option,) = row["actions"]
    start = {
        "command": "start",
        "fighter": row["id"],
        "action": option["id"],
        "key": option["key"],
    }
    result = client.post(url, start)
    assert result.status_code == 200
    review = result.json()["href"]
    assert client.get(review).context["action_props"]["facts"]["stage"] == "review"
    assert client.post(url, start).json()["href"] == review
    older = client.get(props["history"][-1]["href"]).context["props"]
    assert older["otherDrafts"][0]["profile"] == "Hunter"
    assert older["otherDrafts"][0]["fighterId"] == row["id"]
    resume = older["otherDrafts"][0]["href"]
    assert client.get(resume).url == review
    assert not older["fighters"][0]["actions"]
    assert older["records"] == []
    record = ActionRecord.objects.get(fighter=fighter, action=offered)
    with operation(gang, actor=player) as op:
        record = op.review_action(record, outcome=outcome)
        record = op.complete_action(
            record, revision=record.revision, review=record.review, outcome=outcome
        )
    assert client.post(url, start).json()["href"] == resume
    assert (
        client.get(resume, follow=True).context["action_props"]["facts"]["stage"]
        == "done"
    )
    completed = client.get(url).context["props"]
    assert completed["records"][0]["profile"] == "Hunter"
    assert completed["records"][0]["actor"] == ""
    model_row = completed["fighters"][0]
    assert completed["records"][0]["fighterId"] == model_row["id"]
    assert completed["records"][0]["action"] == "Suit evolution"
    assert not model_row["actions"][0]["available"]
    assert [option["id"] for option in model_row["actions"]] == [str(offered.pk)]
    assert client.post(url, {**start, "key": str(uuid4())}).status_code == 200

    data = {"command": "income", "quote": props["quote"]}
    collected = endpoint_result(client.post(url, data))
    assert collected == {
        "href": url,
        "receipt": {"income": props["income"], "collector": str(owner)},
        "message": "Collected 5¢ in cycle income.",
    }
    client.force_login(player)
    assert client.post(url, data).json() == collected
    refreshed = client.get(url).context["props"]
    assert refreshed["paid"]
    assert refreshed["income"] == collected["receipt"]["income"]
    assert refreshed["collector"] == collected["receipt"]["collector"]
    assert CycleIncomeReceipt.objects.filter(gang=gang).count() == 1
    client.force_login(User.objects.create_user("outside-sequence"))
    assert client.get(url).status_code == 404
    gang.refresh_from_db()
    assert_reconciled(gang)

    post_cycle_flag.delete()
    client.force_login(player)
    assert client.get(gang_url).context["campaign_current_cycle"] is None
    assert client.get(url).status_code == 404
    assert client.post(url, data).status_code == 404
    assert (
        client.get(
            reverse("n26-phase-credits", args=[campaign.pk, gang.pk])
        ).status_code
        == 200
    )
    post_cycle_flag.availability = Availability.EVERYONE
    post_cycle_flag.save(force_insert=True)
    payment = CycleIncomeReceipt.objects.get(gang=gang).payment
    with operation(gang, actor=player) as op:
        op.leave_campaign()
    assert record_home(fighter, record, player) == reverse(
        "n26-edit-fighter", args=[fighter.pk]
    )
    destroy_campaign(campaign)
    payment.refresh_from_db()
    assert payment.cycle_id is None
    assert not CycleIncomeReceipt.objects.filter(gang=gang).exists()
    gang.refresh_from_db()
    assert_reconciled(gang)


def test_train_warns_on_repeats_and_undo_leaves_an_audited_result(
    post_cycle_flag,
    configured,
    campaign,
    owner,
    player,
    gang_type,
    client,
    make_profile,
    counter_tracking,
):
    from django.urls import reverse

    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.models import Action, Counter
    from n26.library.standard_content import STANDARD_CONTENT
    from n26.tests.sandbox.actions import hire

    foundation = STANDARD_CONTENT["train-action"]
    foundation.create()
    foundation.create()
    assert foundation.status() == "complete"
    xp = Counter.objects.in_default_pack().get(name="XP")
    train = Action.objects.in_default_pack().get(name="Train")
    assert train.requires_ended_cycle
    gang = found_gang("Ash Lanterns", gang_type, owner=player, budget=1000)
    join_campaign(gang, campaign)
    fighter = hire(gang, make_profile("Hunter"), "Vesper")
    with operation(gang, actor=player) as op:
        xp_assignment = op.assign(xp, miniature=fighter)
        op.tally(xp_assignment, 3)
    ended = start_campaign(campaign, owner)
    advance(campaign, owner, ended)
    cycle_id = ended.current_cycle_id
    url = reverse("n26-post-cycle", args=[campaign.pk, gang.pk, cycle_id])

    def xp_value():
        xp_assignment.refresh_from_db()
        return xp_assignment.counter_value.value

    def start_train():
        row = client.get(url).context["props"]["fighters"][0]
        (option,) = row["actions"]
        assert option["name"] == "Train"
        payload = {
            "command": "start",
            "fighter": row["id"],
            "action": option["id"],
            "key": option["key"],
        }
        response = client.post(url, payload)
        assert response.status_code == 200
        assert client.post(url, payload).json() == response.json()
        start_href = response.json()["href"]
        review = client.get(start_href).context["action_props"]
        assert review["facts"]["stage"] == "review"
        return review

    client.force_login(player)
    normal = start_train()
    assert normal["facts"]["submit_label"] == "Confirm"
    assert normal["facts"]["changes"][0]["after"] == 5
    assert xp_value() == 3
    saved = client.post(normal["commandHref"], normal["values"])
    assert saved.status_code == 200
    assert client.post(normal["commandHref"], normal["values"]).json()["replayed"]
    assert xp_value() == 5

    client.force_login(owner)
    repeat = start_train()
    assert repeat["facts"]["submit_label"] == "Continue anyway"
    assert (
        "Vesper has already taken a post-cycle action"
        in repeat["facts"]["post_cycle_warning"]
    )
    saved = client.post(repeat["commandHref"], repeat["values"])
    assert saved.status_code == 200
    assert xp_value() == 7
    sequence = client.get(url).context["props"]
    assert [row["action"] for row in sequence["records"]] == ["Train", "Train"]
    assert all(
        row["fighterId"] == sequence["fighters"][0]["id"] for row in sequence["records"]
    )
    assert not sequence["fighters"][0]["actions"][0]["available"]
    assert [row["outcome"] for row in sequence["records"]] == ["Gain 2 XP", "Gain 2 XP"]

    result = client.get(saved.json()["nextUrl"]).context["action_props"]
    undo = client.get(result["facts"]["undo_href"]).context["action_props"]
    assert undo["facts"]["undo_label"] == "Undo Train"
    assert undo["facts"]["changes"] == [
        {"kind": "counter", "name": "XP", "before": 7, "after": 5}
    ]
    with patch("n26.core.counter_tracking.is_active", return_value=False):
        refused = client.post(undo["commandHref"], undo["values"])
    assert refused.status_code == 422
    assert refused.json()["errors"]["__all__"] == [
        "You cannot undo this award while counter tracking is paused."
    ]
    assert xp_value() == 7
    assert not ActionRecord.objects.filter(
        action=train, fighter=fighter, state=ActionRecord.State.UNDONE
    ).exists()

    undone = client.post(undo["commandHref"], undo["values"])
    assert undone.status_code == 200
    with patch("n26.core.counter_tracking.is_active", return_value=False):
        assert client.post(undo["commandHref"], undo["values"]).json()["replayed"]
    assert xp_value() == 5
    sequence = client.get(url).context["props"]
    assert [
        row["action"] for row in sequence["records"] if row["state"] == "Completed"
    ] == ["Train"]
    assert [row["state"] for row in sequence["records"]] == ["Undone", "Completed"]
    record = ActionRecord.objects.get(action=train, state=ActionRecord.State.UNDONE)
    assert str(record.cycle_id) == cycle_id
    assert {
        str(event_cycle)
        for event_cycle in record.ledger_events.values_list("cycle_id", flat=True)
    } == {cycle_id}

    first_result = client.get(sequence["records"][1]["href"]).context["action_props"]
    undo = client.get(first_result["facts"]["undo_href"]).context["action_props"]
    assert client.post(undo["commandHref"], undo["values"]).status_code == 200
    assert xp_value() == 3
    stale = start_train()
    assert not stale["facts"]["post_cycle_warning"]

    from n26.core.post_cycle import action_warning

    glitch = authoring.create_counter("Glitch Count")
    outcome = authoring.create_outcome(
        "Clear glitches",
        authoring.apply_changes(authoring.counter_change(glitch, "set", 0)),
    )
    evolve = authoring.create_action(
        "Suit Evolution", "post_cycle", outcomes=[outcome], allow_repeat_in_cycle=True
    )
    with operation(gang, actor=player) as op:
        op.assign(evolve, miniature=fighter)
        op.tally(op.assign(glitch, miniature=fighter), 1)

    def start_evolution():
        row = client.get(url).context["props"]["fighters"][0]
        option = next(
            option for option in row["actions"] if option["id"] == str(evolve.pk)
        )
        started = client.post(
            url,
            {
                "command": "start",
                "fighter": row["id"],
                "action": option["id"],
                "key": option["key"],
            },
        )
        assert started.status_code == 200
        review = client.get(started.json()["href"], follow=True).context["action_props"]
        assert review["facts"]["stage"] == "review"
        assert not review["facts"]["outcome_href"]
        assert review["facts"]["steps"] == []
        return review

    evolution = start_evolution()
    assert evolution["facts"]["changes"][0]["before"] == 1
    assert evolution["facts"]["changes"][0]["after"] == 0
    assert client.post(evolution["commandHref"], evolution["values"]).status_code == 200
    start_evolution()
    assert not action_warning(
        ActionRecord.objects.get(action=evolve, state=ActionRecord.State.STARTED)
    )

    rejected = client.post(stale["commandHref"], stale["values"])
    assert rejected.status_code == 409
    fresh = client.get(rejected.json()["reviewUrl"]).context["action_props"]
    assert fresh["facts"]["submit_label"] == "Continue anyway"
    assert xp_value() == 3

    records = client.get(url).context["props"]["records"]
    assert any(row["state"] == "Completed" and row["href"] for row in records)
    with operation(gang, actor=player) as op:
        op.remove(fighter.membership)
    archived_records = client.get(url).context["props"]["records"]
    assert {row["id"] for row in archived_records} == {row["id"] for row in records}
    assert all(not row["href"] for row in archived_records)


@pytest.mark.parametrize("orlock", [False, True])
def test_work_territory_shares_the_gang_limit_and_records_the_credits(
    post_cycle_flag,
    configured,
    campaign,
    owner,
    player,
    gang_type,
    client,
    make_profile,
    counter_tracking,
    orlock,
):
    from django.test import Client
    from django.urls import reverse

    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.fighter_action_content import WORK_TERRITORY
    from n26.library.models import Action
    from n26.library.standard_content import STANDARD_CONTENT
    from n26.tests.sandbox.actions import hire

    if orlock:
        from n26.library.gang_supertypes import seed_gang_supertypes

        gang_type = authoring.create_gang_type("Orlock")
        seed_gang_supertypes()
        gang_type.refresh_from_db()
    gang = found_gang("Ash Lanterns", gang_type, owner=player, budget=1_000)
    join_campaign(gang, campaign)
    ganger = authoring.create_subtype("Ganger")
    worker = make_profile("Worker")
    authoring.add_built_in(worker, ganger)
    ambot = make_profile("Luther Pattern Excavation Automata ('Ambot')")
    tireless = authoring.create_skill("Tireless Worker")
    for role in ("Leader", "Prospect", "Champion"):
        authoring.create_subtype(role)
    make_profile("agitator")
    qualified = make_profile("Slopper", qualifier="House rule")
    foundation = STANDARD_CONTENT["territory-credit-actions"]
    foundation.create()
    assert foundation.status() == "incomplete"
    assert not qualified.modifiers.filter(
        adds_assignable__action__name="Grub’s Up"
    ).exists()
    make_profile("Slopper")
    foundation.create()
    foundation.create()
    assert foundation.status() == "complete"
    action = Action.objects.in_default_pack().get(name=WORK_TERRITORY)
    models = [hire(gang, worker, f"Worker {index}") for index in range(1, 6)]
    sixth = hire(gang, ambot, "Ambot")
    with operation(gang, actor=player) as op:
        op.assign(tireless, miniature=models[0])
    starting_balance = gang.recompute_credits()
    ended = start_campaign(campaign, owner)
    advance(campaign, owner, ended)
    cycle_id = ended.current_cycle_id
    sequence = reverse("n26-post-cycle", args=[campaign.pk, gang.pk, cycle_id])

    def review(model, browser=client):
        started = browser.post(
            sequence,
            {
                "command": "start",
                "fighter": model.pk,
                "action": action.pk,
                "key": str(uuid4()),
            },
        )
        assert started.status_code == 200, started.content
        return browser.get(started.json()["href"], follow=True).context["action_props"]

    def confirm(props, browser=client):
        return browser.post(props["commandHref"], props["values"])

    client.force_login(player)
    rows = client.get(sequence).context["props"]["fighters"]
    assert all(
        [option["name"] for option in row["actions"]] == [WORK_TERRITORY]
        for row in rows
    )
    first = review(models[0])
    assert first["facts"]["stage"] == "review"
    fighter_edit = client.get(reverse("n26-edit-fighter", args=[models[0].pk]))
    assert "Start Work Territory from an ended cycle" in fighter_edit.content.decode()
    assert [(line["label"], line["value"]) for line in first["facts"]["receipt"]] == [
        ("Work Territory", "+15¢"),
        ("Tireless Worker", "+10¢"),
        ("Total to stash", "+25¢"),
    ]
    assert first["facts"]["post_cycle_usage"].startswith(
        f"0 of {6 if orlock else 5} fighters have taken this action this cycle."
    )
    if orlock:
        assert "adds 1 to the limit." in first["facts"]["post_cycle_usage"]
    assert gang.recompute_credits() == starting_balance
    saved = confirm(first)
    assert saved.status_code == 200
    assert confirm(first).json()["replayed"]
    assert gang.recompute_credits() == starting_balance + 25

    for model in models[1:4]:
        assert confirm(review(model)).status_code == 200
    fifth = review(models[4])
    arbitrator = Client()
    arbitrator.force_login(owner)
    competing = review(sixth, arbitrator)
    assert competing["facts"]["submit_label"] == "Confirm"
    assert confirm(fifth).status_code == 200
    if not orlock:
        conflict = confirm(competing, arbitrator)
        assert conflict.status_code == 409
        assert gang.recompute_credits() == starting_balance + 85
        competing = arbitrator.get(conflict.json()["reviewUrl"]).context["action_props"]
        assert competing["facts"]["submit_label"] == "Record as an exception"
        assert "limit of 5 fighters" in competing["facts"]["post_cycle_warning"]

    paid = confirm(competing, arbitrator)
    assert paid.status_code == 200
    assert gang.recompute_credits() == starting_balance + 100
    paid_record = ActionRecord.objects.get(fighter=sixth, action=action)
    (credit,) = paid_record.ledger_events.filter(kind=LedgerEvent.Kind.INCOME)
    assert (credit.credits_delta, str(credit.cycle_id), credit.actor_id) == (
        -15,
        cycle_id,
        owner.pk,
    )
    receipt = arbitrator.get(paid.json()["nextUrl"]).context["action_props"]
    assert receipt["facts"]["receipt"] == [
        {"label": "Credits to stash", "value": "+15¢", "kind": "credits"}
    ]
    if not orlock:
        assert "limit of 5 fighters" in receipt["facts"]["post_cycle_warning"]
    undo = arbitrator.get(receipt["facts"]["undo_href"]).context["action_props"]
    assert confirm(undo, arbitrator).status_code == 200
    assert confirm(undo, arbitrator).json()["replayed"]
    assert gang.recompute_credits() == starting_balance + 85
    records = client.get(sequence).context["props"]["records"]
    assert any(
        row["state"] == "Undone" and row["outcome"] == "+15¢ to stash"
        for row in records
    )
    repeat = review(models[1])
    assert repeat["facts"]["submit_label"] == "Record as an exception"
    assert "pays the action’s credits again" in repeat["facts"]["post_cycle_warning"]
    assert "limit of" not in repeat["facts"]["post_cycle_warning"]
    assert confirm(repeat).status_code == 200
    assert gang.recompute_credits() == starting_balance + 100
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.parametrize(
    ("profile_name", "subtype_name", "action_name", "amount", "status"),
    [
        ("Hunter", "Spyrer", "Terrorise Territory", 10, "recovery"),
        ("Slopper", None, "Grub’s Up", 20, "critical"),
        ("Slopper", None, "Grub’s Up", 20, "captured"),
        ("Slopper", None, "Grub’s Up", 20, "ransomed"),
        ("Slopper", None, "Grub’s Up", 20, "dead"),
    ],
)
def test_territory_credit_actions_warn_about_status_and_allow_cancel(
    post_cycle_flag,
    configured,
    campaign,
    owner,
    player,
    gang_type,
    client,
    make_profile,
    counter_tracking,
    profile_name,
    subtype_name,
    action_name,
    amount,
    status,
):
    from django.urls import reverse

    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.core.status import Status
    from n26.library import authoring
    from n26.library.standard_content import STANDARD_CONTENT
    from n26.tests.sandbox.actions import hire

    gang = found_gang("Ash Lanterns", gang_type, owner=player, budget=1_000)
    join_campaign(gang, campaign)
    profile = make_profile(profile_name)
    if subtype_name:
        authoring.add_built_in(profile, authoring.create_subtype(subtype_name))
        authoring.add_built_in(profile, authoring.create_subtype("Ganger"))
    STANDARD_CONTENT["territory-credit-actions"].create()
    fighter = hire(gang, profile, profile_name)
    with operation(gang, actor=player) as op:
        op.set_status(fighter, Status(status))
    starting_balance = gang.recompute_credits()

    ended = start_campaign(campaign, owner)
    advance(campaign, owner, ended)
    sequence = reverse(
        "n26-post-cycle", args=[campaign.pk, gang.pk, ended.current_cycle_id]
    )
    client.force_login(player)

    def start():
        (row,) = client.get(sequence).context["props"]["fighters"]
        (option,) = row["actions"]
        assert option["name"] == action_name
        started = client.post(
            sequence,
            {
                "command": "start",
                "fighter": row["id"],
                "action": option["id"],
                "key": option["key"],
            },
        )
        assert started.status_code == 200
        return client.get(started.json()["href"], follow=True).context["action_props"]

    review = start()
    assert review["facts"]["submit_label"] == "Record as an exception"
    assert Status(status).label.lower() in review["facts"]["post_cycle_warning"]
    assert review["facts"]["receipt"][0]["value"] == f"+{amount}¢"
    assert review["facts"]["cancel_href"]
    assert review["postCycleHref"] == sequence
    cancel = {**review["values"], "target_step": "cancel"}
    cancelled = client.post(review["commandHref"], cancel)
    assert cancelled.json()["nextUrl"] == sequence
    assert client.post(review["commandHref"], cancel).json()["replayed"]
    assert (
        ActionRecord.objects.get(fighter=fighter).state == ActionRecord.State.CANCELLED
    )
    sequence_props = client.get(sequence).context["props"]
    assert sequence_props["records"] == []
    assert sequence_props["fighters"][0]["outOfAction"] == Status(status).label
    assert gang.recompute_credits() == starting_balance

    with operation(gang, actor=player) as op:
        op.set_status(fighter, Status.ACTIVE)
    review = start()
    assert review["facts"]["submit_label"] == "Confirm"
    assert client.post(review["commandHref"], review["values"]).status_code == 200
    assert gang.recompute_credits() == starting_balance + amount
    gang.refresh_from_db()
    assert_reconciled(gang)


def test_pack_action_survives_renames_and_undo_uses_the_recorded_payment(
    post_cycle_flag,
    configured,
    campaign,
    owner,
    player,
    gang_type,
    client,
    make_profile,
    counter_tracking,
):
    from django.urls import reverse

    from n26.core.operations import operation
    from n26.library import authoring
    from n26.tests.sandbox.actions import add_asset, assign_asset, hire

    pack = authoring.create_pack("Rail Yard")
    reward = authoring.give_gang_credits(12, pack=pack)
    outcome = authoring.create_outcome(
        "Return from shift", authoring.apply_changes(reward, pack=pack), pack=pack
    )
    action = authoring.create_action(
        "Salvage Run",
        "post_cycle",
        outcomes=[outcome],
        requires_ended_cycle=True,
        cycle_fighter_limit=1,
        pack=pack,
    )
    skill = authoring.create_skill("Salvager", pack=pack)
    authoring.modifier(
        "Skilled salvage",
        authoring.targets_model(),
        authoring.ef_action_credit_bonus(action, 3),
        attach_to=skill,
        pack=pack,
    )
    holding_type = authoring.add_asset_type(
        campaign.campaign_type, "Salvage yard", ownership="pooled"
    )
    yard = authoring.create_asset("Scrapyard", holding_type)
    authoring.modifier(
        "Extra hands",
        authoring.targets_gang_alone(),
        authoring.ef_action_limit_bonus(action, 1),
        attach_to=yard,
        pack=pack,
    )
    profile = make_profile("Dock worker")
    gang = found_gang("Rail Yard Crew", gang_type, owner=player, budget=1000)
    join_campaign(gang, campaign)
    for name in ("North yard", "South yard"):
        assign_asset(add_asset(campaign, yard, name), gang)
    fighter = hire(gang, profile, "Mara")
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
        op.assign(skill, miniature=fighter)
    ended = start_campaign(campaign, owner)
    advance(campaign, owner, ended)
    url = reverse("n26-post-cycle", args=[campaign.pk, gang.pk, ended.current_cycle_id])
    client.force_login(player)

    def review():
        response = client.post(
            url,
            {
                "command": "start",
                "fighter": fighter.pk,
                "action": action.pk,
                "key": str(uuid4()),
            },
        )
        assert response.status_code == 200, response.content
        return client.get(response.json()["href"], follow=True).context["action_props"]

    def confirm(page):
        response = client.post(page["commandHref"], page["values"])
        assert response.status_code == 200, response.content
        return response.json()["nextUrl"]

    balance = gang.recompute_credits()
    first = review()
    assert first["facts"]["post_cycle_usage"].startswith("0 of 3")
    for name in ("North yard", "South yard"):
        assert name in first["facts"]["post_cycle_usage"]
    original = confirm(first)
    assert gang.recompute_credits() == balance + 15
    authoring.revise(action, name="Dock Shift")
    authoring.revise(reward, amount=18)
    second = review()
    assert second["facts"]["receipt"][-1]["value"] == "+21¢"
    assert "already taken" in second["facts"]["post_cycle_warning"]
    assert second["facts"]["post_cycle_usage"].startswith("1 of 3")
    receipt = client.get(original).context["action_props"]
    assert receipt["title"] == "Salvage Run"
    assert receipt["facts"]["receipt"][-1]["value"] == "+15¢"
    undo = client.get(receipt["facts"]["undo_href"]).context["action_props"]
    assert undo["facts"]["undo_label"] == "Undo Salvage Run"
    confirm(undo)
    assert gang.recompute_credits() == balance
    records = client.get(url).context["props"]["records"]
    assert any(
        row["action"] == "Salvage Run" and row["state"] == "Undone" for row in records
    )
    authoring.revise(action, requires_ended_cycle=False, cycle_fighter_limit=None)
    post_cycle_flag.delete()
    assert client.get(original).status_code == 404
    assert client.post(second["commandHref"], second["values"]).status_code in {
        403,
        404,
    }
    assert gang.recompute_credits() == balance


def test_changing_action_entry_keeps_cycle_free_receipts_and_cancellation(
    client, owner, gang_type, make_profile, counter_tracking
):
    from n26.core.action_stages import flow_url
    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.tests.sandbox.actions import hire

    gang = found_gang("Yard workers", gang_type, owner=owner, budget=500)
    fighter = hire(gang, make_profile("Worker"), "Mara")
    outcome = authoring.create_outcome(
        "Finish shift", authoring.apply_changes(authoring.give_gang_credits(15))
    )
    action = authoring.create_action("Yard shift", "post_cycle", outcomes=[outcome])
    with operation(gang, actor=owner) as op:
        op.assign(action, miniature=fighter)
    client.force_login(owner)
    opening_balance = gang.recompute_credits()

    def start():
        with operation(gang, actor=owner) as op:
            record = op.start_action(fighter, action, uuid4())
            return op.save_action_choices(record, outcome=outcome, terms={})

    def page(record, step):
        return client.get(flow_url(fighter, record, step), follow=True).context[
            "action_props"
        ]

    def submit(props):
        return client.post(props["commandHref"], props["values"])

    completed = start()
    assert submit(page(completed, "review")).status_code == 200
    assert gang.recompute_credits() == opening_balance + 15
    draft = start()
    stale = page(draft, "review")
    # Records predating the entry-rule snapshot have only their cycle attribution.
    ActionRecord.objects.filter(pk__in=[completed.pk, draft.pk]).update(source={})
    authoring.revise(action, requires_ended_cycle=True)
    refusal = submit(stale)
    assert refusal.status_code == 422
    assert "ended cycle" in refusal.json()["errors"]["__all__"][0]
    held = page(draft, "resume")
    assert held["facts"]["stage"] == "on-hold"
    assert held["facts"]["cancel_href"]
    assert submit(page(draft, "cancel")).status_code == 200
    receipt = page(completed, "resume")
    assert receipt["facts"]["receipt"][0]["value"] == "+15¢"
    assert submit(page(completed, "undo")).status_code == 200
    assert gang.recompute_credits() == opening_balance
    with pytest.raises(Refusal, match="ended cycle"):
        start()


@pytest.fixture
def ended_sequence(
    configured,
    campaign,
    owner,
    player,
    gang_type,
    make_profile,
    client,
    post_cycle_flag,
    counter_tracking,
):
    from django.urls import reverse

    from n26.tests.sandbox.actions import hire

    gang = found_gang("Yard crew", gang_type, owner=player, budget=500)
    join_campaign(gang, campaign)
    fighter = hire(gang, make_profile("Worker"), "Rook")
    ended = start_campaign(campaign, owner)
    advance(campaign, owner, ended)
    sequence = reverse(
        "n26-post-cycle", args=[campaign.pk, gang.pk, ended.current_cycle_id]
    )
    client.force_login(player)

    def start(action, model=None):
        response = client.post(
            sequence,
            {
                "command": "start",
                "fighter": (model or fighter).pk,
                "action": action.pk,
                "key": str(uuid4()),
            },
        )
        assert response.status_code == 200, response.content
        first_page = client.get(response.json()["href"])
        assert first_page.status_code == 200
        return first_page.context["action_props"]

    return gang, fighter, start


@pytest.fixture
def develop_tactics(ended_sequence, player):
    from n26.core.operations import operation
    from n26.library.models import Subtype
    from n26.library.standard_content import STANDARD_CONTENT, develop_tactics_action

    gang, fighter, start = ended_sequence
    STANDARD_CONTENT["tactics-contribution"].create()
    STANDARD_CONTENT["gang-tactics-tables"].create()
    STANDARD_CONTENT["develop-tactics"].create()
    with operation(gang, actor=player) as op:
        op.assign(Subtype.objects.get(name="Leader"), miniature=fighter)
    return gang, fighter, develop_tactics_action(), start


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("manual", [False, True])
def test_develop_tactics_handoff_replay_and_card_management(
    develop_tactics, player, owner, client, manual
):
    from django.test import Client

    from n26.core.models import GangTactic
    from n26.core.operations import operation
    from n26.core.tactics import allowance

    gang, fighter, action, start = develop_tactics
    choose = start(action, fighter)
    tables = choose["facts"]["tacticTables"]
    assert len(tables) == 2
    table = next(row for row in tables if "Escher" in row["label"])
    with operation(gang, actor=player) as op:
        op.roll_tactics(table["value"], 2)
    assert allowance(gang).to_generate == 0
    selected = client.post(
        choose["commandHref"], {**choose["values"], "selection": table["value"]}
    )
    assert selected.status_code == 200, selected.content
    review = client.get(selected.json()["nextUrl"], follow=True).context["action_props"]
    assert "Escher" in review["facts"]["reviewChoice"]["title"]
    assert GangTactic.objects.count() == 2
    client.force_login(owner)
    review = client.get(selected.json()["nextUrl"], follow=True).context["action_props"]
    if manual:
        import json

        spec = review["facts"]["diceEntry"]
        duplicate = int(next(iter(spec["reroll"])))
        kept = int(next(iter(spec["results"])))
        for rows in ([[duplicate]], [[kept], [kept]]):
            bad = client.post(
                review["commandHref"],
                {**review["values"], "table_dice": json.dumps(rows)},
            )
            assert bad.status_code == 422
            assert GangTactic.objects.count() == 2
        review["values"]["table_dice"] = json.dumps([[duplicate], [kept]])

    def confirm():
        browser = Client()
        browser.cookies = client.cookies.copy()
        response = browser.post(review["commandHref"], review["values"])
        assert response.status_code == 200, response.content
        return response.json()["replayed"]

    assert sorted(concurrent(confirm)) == [False, True]
    response = client.post(review["commandHref"], review["values"])
    assert response.json()["replayed"]
    href = response.json()["nextUrl"]
    receipt = client.get(href, follow=True).context["action_props"]["facts"]
    earned = GangTactic.objects.get(action_record__isnull=False)
    assert earned.source == fighter
    (recorded,) = client.get(review["postCycleHref"]).context["props"]["records"]
    assert recorded["outcome"] == f"Generated {earned.pickable.name}"
    assert recorded["actor"] == str(owner)
    assert receipt["reviewChoice"]["title"] == earned.pickable.name
    roll = receipt["reviewChoice"]["rolls"][0]
    assert roll["total"] == earned.roll
    assert roll["faces"] == [earned.roll]
    if manual:
        assert earned.roll == kept
        assert (
            receipt["reviewChoice"]["rollContext"][0]["label"]
            == f"Rerolled {duplicate}"
        )
    collection = client.get(receipt["tactics_href"]).context["tactics_island"]
    assert not collection["yours"]
    assert collection["initialCard"] == str(earned.pk)
    assert next(card for card in collection["cards"] if card["developed"])["pk"] == str(
        earned.pk
    )
    client.force_login(player)
    assert client.get(receipt["tactics_href"]).context["tactics_island"]["yours"]
    assert allowance(gang).over_by == allowance(gang).to_generate == 0
    with operation(gang, actor=player) as op:
        replacement = op.reroll_tactic(earned, table["value"])
        assert replacement.action_record_id == earned.action_record_id
        op.discard_tactic(replacement, note="Discard")
    assert allowance(gang).to_generate == 0
    assert (
        client.get(href, follow=True).context["action_props"]["facts"]["reviewChoice"]
        == receipt["reviewChoice"]
    )


def test_developed_card_stays_with_gang_when_fighter_leaves(
    develop_tactics, player, client
):
    from n26.core.operations import operation
    from n26.core.tactics import allowance, held

    gang, fighter, action, start = develop_tactics
    choose = start(action, fighter)
    table = choose["facts"]["tacticTables"][0]
    selection = client.post(
        choose["commandHref"], {**choose["values"], "selection": table["value"]}
    )
    review = client.get(selection.json()["nextUrl"], follow=True).context[
        "action_props"
    ]
    confirmation = client.post(review["commandHref"], review["values"])
    receipt = client.get(confirmation.json()["nextUrl"], follow=True).context[
        "action_props"
    ]
    (earned,) = held(gang)
    roll = receipt["facts"]["reviewChoice"]["rolls"][0]
    assert roll["dice"] == "D66"
    assert roll["faces"] == list(divmod(roll["total"], 10))
    with operation(gang, actor=player) as op:
        op.remove(fighter.membership)

    assert [card.pk for card in held(gang)] == [earned.pk]
    assert allowance(gang).over_by == allowance(gang).to_generate == 0
    collection = client.get(receipt["facts"]["tactics_href"]).context["tactics_island"]
    assert collection["initialCard"] == str(earned.pk)


def test_develop_tactics_skips_only_usable_table_and_recovers_after_exhaustion(
    develop_tactics, player, client
):
    from random import Random

    from n26.core.models import ActionRecord, GangTactic
    from n26.core.operations import operation
    from n26.core.tactics import tables

    gang, fighter, action, start = develop_tactics
    first, second = tables(gang)
    with operation(gang, actor=player) as op:
        op.roll_bonus_tactics(first.key, len(first.members), rng=Random(4))
    review = start(action, fighter)
    assert review["facts"]["stage"] == "review"
    assert not review["facts"]["change_href"]
    assert review["facts"]["reviewChoice"]["title"] == second.name
    with operation(gang, actor=player) as op:
        op.roll_bonus_tactics(second.key, len(second.members), rng=Random(4))
    for _ in range(2):
        refusal = client.post(review["commandHref"], review["values"])
        assert refusal.status_code == 409
        assert refusal.json()["terminal"]
    choices = client.get(refusal.json()["reviewUrl"], follow=True).context[
        "action_props"
    ]
    assert all(row["full"] for row in choices["facts"]["tacticTables"])
    assert not choices["facts"]["submit_label"]
    assert not GangTactic.objects.filter(action_record__isnull=False).exists()
    assert ActionRecord.objects.get(action=action).state == ActionRecord.State.STARTED


def test_develop_tactics_retries_an_exhausted_table_choice(
    develop_tactics, player, client, monkeypatch
):
    from random import Random

    from n26.core.models import GangTactic, LedgerEvent
    from n26.core.operations import operation
    from n26.core.tactics import tables
    from n26.library.models.slots import Dice

    gang, fighter, action, start = develop_tactics
    choose = start(action, fighter)
    first, second = tables(gang)
    payload = {**choose["values"], "selection": first.key}
    with operation(gang, actor=player) as op:
        op.roll_bonus_tactics(first.key, len(first.members), rng=Random(4))

    for _ in range(2):
        refusal = client.post(choose["commandHref"], payload)
        assert refusal.status_code == 409
        assert refusal.json()["terminal"]
    assert not GangTactic.objects.filter(action_record__isnull=False).exists()
    review = client.get(refusal.json()["reviewUrl"], follow=True).context[
        "action_props"
    ]
    assert review["facts"]["reviewChoice"]["title"] == second.name
    held_roll, *other_rolls = Dice.rolls(second.dice)
    held_member = second.landing(held_roll)
    free_roll = next(
        roll
        for roll in other_rolls
        if second.landing(roll).pickable_id != held_member.pickable_id
    )
    # First draw the held tactic, then roll it 98 more times before landing
    # on a different tactic. The accepted result must fit in the ledger.
    rolls = iter([held_roll] * 99 + [free_roll])
    monkeypatch.setattr(Dice, "roll", lambda *args: next(rolls))
    with operation(gang, actor=player) as op:
        op.roll_bonus_tactics(second.key, 1)

    import json

    faces = list(Dice.faces(second.dice, held_roll))
    stale = client.post(
        review["commandHref"], {**review["values"], "table_dice": json.dumps([faces])}
    )
    assert stale.status_code == 422
    confirmation = client.post(review["commandHref"], review["values"])
    assert confirmation.status_code == 200, confirmation.content
    earned = GangTactic.objects.get(action_record__isnull=False)
    assert earned.picklist_id == second.picklist.pk
    assert earned.pickable_id == second.landing(free_roll).pickable_id
    assert earned.roll == free_roll
    event = LedgerEvent.objects.get(
        action_record=earned.action_record, kind=LedgerEvent.Kind.TACTIC_GAINED
    )
    assert event.roll == free_roll
    assert f"rolled {free_roll} after 98 rerolls" in event.note


def test_develop_tactics_rechecks_a_draft_when_only_one_table_remains(
    develop_tactics, player, client
):
    from random import Random

    from django.urls import reverse

    from n26.core.models import ActionRecord, GangTactic
    from n26.core.operations import operation
    from n26.core.tactics import tables

    gang, fighter, action, start = develop_tactics
    choose = start(action, fighter)
    first, second = tables(gang)
    selected = client.post(
        choose["commandHref"], {**choose["values"], "selection": first.key}
    )
    assert selected.status_code == 200
    with operation(gang, actor=player) as op:
        op.roll_bonus_tactics(first.key, len(first.members), rng=Random(4))
    record = ActionRecord.objects.get(action=action)
    review = client.get(
        reverse("n26-action-flow", args=[fighter.pk, record.pk, "resume"]), follow=True
    ).context["action_props"]
    assert review["facts"]["stage"] == "review"
    assert review["facts"]["reviewChoice"]["title"] == second.name
    assert not review["facts"]["change_href"]
    confirm = client.post(review["commandHref"], review["values"])
    assert confirm.status_code == 200, confirm.content
    assert str(GangTactic.objects.get(action_record=record).picklist_id) == second.key


def test_develop_tactics_setup_preserves_conflicting_outcome(db):
    from n26.library import authoring
    from n26.library.standard_content import DEVELOP_TACTICS_OUTCOME, STANDARD_CONTENT

    existing = authoring.create_outcome(
        DEVELOP_TACTICS_OUTCOME, authoring.apply_changes(authoring.give_gang_credits(5))
    )
    with pytest.raises(ValidationError, match="different operation"):
        STANDARD_CONTENT["develop-tactics"].create()
    existing.refresh_from_db()
    assert existing.apply_changes_id


def test_develop_tactics_respects_rank_and_cancellation(
    develop_tactics, player, make_profile, client
):
    from n26.core.access import actions_for
    from n26.core.models import GangTactic
    from n26.core.operations import operation
    from n26.library.models import Subtype
    from n26.tests.sandbox.actions import hire

    gang, leader, action, start = develop_tactics
    other = hire(gang, make_profile("Scout"), "Finch")
    assert action not in [option.action for option in actions_for(other)]
    with operation(gang, actor=player) as op:
        op.assign(Subtype.objects.get(name="Champion"), miniature=other)
        op.assign(Subtype.objects.get(name="Champion"), miniature=leader)
    assert [option.action for option in actions_for(leader)].count(action) == 1
    choose = start(action, other)
    cancel = client.get(choose["facts"]["cancel_href"]).context["action_props"]
    assert client.post(cancel["commandHref"], cancel["values"]).status_code == 200
    assert not start(action, other)["facts"]["post_cycle_warning"]
    assert not GangTactic.objects.filter(gang=gang).exists()


@pytest.fixture
def chop_shop(ended_sequence, vehicle_type, make_profile, player):
    from n26.core.operations import operation
    from n26.library.models import Action, Pickable, Slot
    from n26.library.standard_content import STANDARD_CONTENT
    from n26.tests.sandbox.actions import hire

    gang, fighter, start = ended_sequence
    setup = STANDARD_CONTENT["visit-chop-shop"]
    STANDARD_CONTENT["lasting-effect-tables"].create()
    setup.create()
    setup.create()
    assert setup.status() == "complete"
    vehicle = hire(
        gang, make_profile("Crawler", profile_type=vehicle_type), "Ash crawler"
    )
    damage = Pickable.objects.get(
        slot_type__name="Lasting Damage", name="Critical Damage"
    )
    other = (
        Pickable.objects.filter(slot_type=damage.slot_type)
        .exclude(name="Critical Damage")
        .first()
    )
    with operation(gang, actor=player) as op:
        anchor = op.assign(Slot.objects.get(name="Lasting Damage"), miniature=vehicle)
        critical = op.choose(anchor, damage)
        duplicate = op.choose(anchor, damage)
        remaining = op.choose(anchor, other)
        op.set_status(vehicle, "critical")
    action = Action.objects.get(name="Visit Chop Shop")
    return gang, vehicle, action, start, (critical, duplicate, remaining)


def test_chop_shop_lists_current_damage_on_this_vehicle_in_one_query(
    chop_shop, ended_sequence, player, django_assert_num_queries
):
    from n26.core.effect_removal import assignments, options
    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.library.models import Pickable

    gang, vehicle, action, _, rows = chop_shop
    _, other_model, _ = ended_sequence
    damage = rows[0].pickable.slot_type
    historical = Pickable.objects.create(
        name="Resolved damage", slot_type=damage, record_only=True
    )
    with operation(gang, actor=player) as op:
        op.choose(rows[0].chosen_for, historical)
        op.assign(rows[0].pickable, miniature=vehicle)
        other_anchor = op.assign(rows[0].chosen_for.slot, miniature=other_model)
        op.choose(other_anchor, rows[0].pickable)
    preview = ActionRecord(gang=gang, fighter=vehicle, action=action)
    configured = action.outcomes.get().outcome.operation
    with django_assert_num_queries(1):
        choices = options(list(assignments(preview, configured)))
    assert [row["key"] for row in choices] == [str(row.pk) for row in rows]


def test_authored_repair_with_one_effect_starts_at_review_from_model(
    chop_shop, player, client
):
    from django.urls import reverse

    from n26.core.models import ActionRecord
    from n26.core.operations import operation

    gang, vehicle, action, _, (critical, duplicate, other) = chop_shop
    action.requires_ended_cycle = False
    action.save(update_fields=["requires_ended_cycle"])
    with operation(gang, actor=player) as op:
        op.remove(duplicate)
        op.remove(other)
    before = gang.recompute_credits()
    response = client.get(
        reverse("n26-action-start", args=[vehicle.pk, action.pk]), follow=True
    )
    review = response.context["action_props"]
    assert review["facts"]["stage"] == "review"
    assert not ActionRecord.objects.filter(action=action).exists()
    confirmation = client.post(review["commandHref"], review["values"])
    assert confirmation.status_code == 200, confirmation.content
    assert gang.recompute_credits() == before - 50


def test_chop_shop_selects_instances_and_pays_once(chop_shop, player, owner, client):
    from n26.core.models import ActionRecord

    gang, vehicle, action, start, (critical, duplicate, remaining) = chop_shop
    before = gang.recompute_credits()
    choose = start(action, vehicle)
    choices = choose["facts"]["effectSelection"]["choices"]
    assert len(choices) == 3
    assert {row["label"] for row in choices if "Critical" in row["label"]} == {
        "Critical Damage (1 of 2)",
        "Critical Damage (2 of 2)",
    }
    select = client.post(
        choose["commandHref"],
        {**choose["values"], "selection": f"{critical.pk},{duplicate.pk}"},
    )
    assert select.status_code == 200, select.content
    review = client.get(select.json()["nextUrl"]).context["action_props"]
    assert review["facts"]["stage"] == "review"
    charge = review["facts"]["payments"][0][1]
    assert (charge["label"], charge["value"], charge["sub"]) == (
        "This action",
        "100¢",
        "2 × 50¢",
    )
    assert not review["facts"]["reviewChoice"]["meta"]
    assert gang.recompute_credits() == before
    client.force_login(owner)
    review = client.get(select.json()["nextUrl"]).context["action_props"]
    for _ in range(2):
        confirm = client.post(review["commandHref"], review["values"])
        assert confirm.status_code == 200, confirm.content
    receipt = client.get(confirm.json()["nextUrl"]).context["action_props"]
    assert receipt["facts"]["reviewChoice"]["title"] == "Effects removed"
    assert receipt["facts"]["payments"][0][1] == charge
    assert gang.recompute_credits() == before - 100
    vehicle.refresh_from_db()
    assert vehicle.status == "active"
    for row in (critical, duplicate, remaining):
        row.refresh_from_db()
    assert critical.archived and duplicate.archived and not remaining.archived
    assert ActionRecord.objects.filter(action=action, state="completed").count() == 1


def test_chop_shop_skips_single_selection_and_refuses_unaffordable_repair(
    chop_shop, player, client
):
    from n26.core.models import ActionRecord
    from n26.core.operations import operation

    gang, vehicle, action, start, (critical, duplicate, other) = chop_shop
    with operation(gang, actor=player) as op:
        op.remove(duplicate)
        op.remove(other)
        op.adjust_credits(20 - gang.recompute_credits(), "Stash spent")
    review = start(action, vehicle)
    assert review["facts"]["stage"] == "review"
    assert review["facts"]["reviewChoice"]["details"] == ["Critical Damage"]
    response = client.post(review["commandHref"], review["values"])
    assert response.status_code != 200
    assert gang.recompute_credits() == 20
    critical.refresh_from_db()
    vehicle.refresh_from_db()
    assert not critical.archived and vehicle.status == "critical"
    assert not ActionRecord.objects.filter(action=action, state="completed").exists()


def test_repair_quote_limits_the_combined_credit_price(chop_shop):
    from n26.core.action_records import _outcome_quote
    from n26.core.models import ActionRecord

    gang, vehicle, action, _, (first, second, _) = chop_shop
    outcome = action.outcomes.get().outcome
    record = ActionRecord(gang=gang, fighter=vehicle, action=action)
    action.use_price.create(resource="credits", payer="gang", amount=2_147_483_647 - 50)
    quote = _outcome_quote(record, outcome, {"effects": [str(first.pk)]})
    assert quote.lines[0].amount == 2_147_483_647
    with pytest.raises(Refusal, match="more credits than the stash can hold"):
        _outcome_quote(record, outcome, {"effects": [str(first.pk), str(second.pk)]})


def test_repair_keeps_the_meaning_of_held_critical_modifiers(chop_shop, player):
    from n26.core.effect_removal import target
    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.library.models import Pickable, Slot

    gang, vehicle, action, _, (first, second, _) = chop_shop
    configured = action.outcomes.get().outcome.operation
    preview = ActionRecord(gang=gang, fighter=vehicle)
    terms = {"effects": [str(first.pk), str(second.pk)]}
    modifier = first.pickable.modifiers.get(op_sets_status__status="critical")
    modifier.archived = True
    modifier.staged = True
    modifier.save(update_fields=["archived", "staged"])
    assert target(preview, configured, terms)["clear_critical"]
    slot = Slot.objects.get(name="Lasting Injury")
    other = Pickable.objects.create(name="Structural damage", slot_type=slot.slot_type)
    other.modifiers.add(modifier)
    with operation(gang, actor=player) as op:
        op.assign(other, miniature=vehicle)
    assert target(preview, configured, terms)["clear_critical"]
    with operation(gang, actor=player) as op:
        op.choose(op.assign(slot, miniature=vehicle), other)
    assert not target(preview, configured, terms)["clear_critical"]


def test_chop_shop_rejects_duplicate_stale_or_foreign_effects(
    chop_shop, player, client
):
    from django.urls import reverse

    from n26.core.models import ActionRecord
    from n26.core.operations import operation

    gang, vehicle, action, start, (critical, duplicate, remaining) = chop_shop
    start(action, vehicle)
    record = ActionRecord.objects.get(action=action)
    outcome = record.outcome
    before = gang.recompute_credits()
    for ids in ([], [str(critical.pk)] * 2, [str(vehicle.pk)]):
        with pytest.raises(Refusal), operation(gang, actor=player) as op:
            op.review_action(record, outcome=outcome, terms={"effects": ids})
    with operation(gang, actor=player) as op:
        record = op.review_action(
            record, outcome=outcome, terms={"effects": [str(critical.pk)]}
        )
        assert not record.review["target"]["clear_critical"]
    review_url = reverse("n26-action-flow", args=[vehicle.pk, record.pk, "review"])
    submitted = client.get(review_url).context["action_props"]
    with operation(gang, actor=player) as op:
        op.remove(critical)
    with pytest.raises(Refusal), operation(gang, actor=player) as op:
        op.complete_action(
            record, revision=record.revision, review=record.review, outcome=outcome
        )
    for _ in range(2):
        response = client.post(submitted["commandHref"], submitted["values"])
        assert response.status_code == 409
        conflict = response.json()
        assert conflict["code"] == "unavailable"
        assert conflict["terminal"]
    assert gang.recompute_credits() == before
    choose = client.get(conflict["reviewUrl"], follow=True).context["action_props"]
    assert choose["facts"]["stage"] == "choose"
    assert choose["values"]["selection"] == ""
    saved = client.post(
        choose["commandHref"], {**choose["values"], "selection": str(duplicate.pk)}
    )
    assert saved.status_code == 200, saved.content
    with operation(gang, actor=player) as op:
        op.cancel_action(record)
    assert gang.recompute_credits() == before
    assert not start(action, vehicle)["facts"]["post_cycle_warning"]


def test_pack_counter_award_only_shows_decisions_the_player_can_make(
    ended_sequence, player, client, homebrew
):
    from django.urls import reverse

    from n26.core.operations import operation
    from n26.library import authoring

    gang, fighter, start = ended_sequence
    marks = authoring.create_counter("Marks", pack=homebrew)

    def award(amount):
        return authoring.create_outcome(
            f"Gain {amount} marks",
            authoring.apply_changes(
                authoring.counter_change(marks, "add", amount, pack=homebrew),
                pack=homebrew,
            ),
            pack=homebrew,
        )

    action = authoring.create_action(
        "Intensive Training",
        "post_cycle",
        outcomes=[award(3)],
        requires_ended_cycle=True,
        pack=homebrew,
    )
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
        op.open_counter(op.assign(marks, miniature=fighter), 0)
    url = reverse("n26-action-start", args=[fighter.pk, action.pk])
    assert client.get(url).status_code == 404
    with (
        pytest.raises(Refusal, match="ended cycle"),
        operation(gang, actor=player) as op,
    ):
        op.start_action(fighter, action, uuid4())

    review = start(action)
    facts = review["facts"]
    assert facts["stage"] == "review" and facts["cancel_href"]
    assert not facts["steps"] and not facts["show_outcome"]
    assert not facts["change_href"] and not facts["back_href"]
    assert facts["changes"][0]["after"] == 3
    saved = client.post(review["commandHref"], review["values"])
    receipt = client.get(saved.json()["nextUrl"]).context["action_props"]
    assert not receipt["facts"]["steps"] and not receipt["facts"]["show_outcome"]

    authoring.add_action_outcome(action, award(1), pack=homebrew)
    choices = start(action)
    assert choices["facts"]["stage"] == "start"
    assert [step["label"] for step in choices["facts"]["steps"]] == [
        "Choice",
        "Review",
        "Completed",
    ]


@pytest.fixture
def counter_action(ended_sequence, player, homebrew):
    from n26.core.operations import operation
    from n26.library import authoring as a

    gang, fighter, start = ended_sequence
    marks = a.create_counter("Marks", pack=homebrew)
    change = a.counter_change(marks, "add", 3, pack=homebrew)
    outcome = a.create_outcome(
        "Gain three marks", a.apply_changes(change, pack=homebrew), pack=homebrew
    )
    action = a.create_action(
        "Field study",
        "post_cycle",
        outcomes=[outcome],
        requires_ended_cycle=True,
        pack=homebrew,
    )
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
        balance = op.assign(marks, miniature=fighter)
        op.open_counter(balance, 0)
    return action, outcome, change, balance


@pytest.mark.parametrize("ordinary_first", [False, True])
def test_repeat_use_is_for_the_same_action_only(
    ended_sequence, counter_action, player, client, homebrew, ordinary_first
):
    from n26.core.operations import operation
    from n26.library import authoring as a

    gang, fighter, start = ended_sequence
    ordinary = counter_action[0]
    salvage = a.create_outcome(
        "Bring back salvage",
        a.apply_changes(a.give_gang_credits(17, pack=homebrew), pack=homebrew),
        pack=homebrew,
    )
    shift = a.create_action(
        "Yard shift",
        "post_cycle",
        outcomes=[salvage],
        requires_ended_cycle=True,
        cycle_fighter_limit=1,
        allow_repeat_in_cycle=True,
        pack=homebrew,
    )
    with operation(gang, actor=player) as op:
        op.assign(shift, miniature=fighter)

    def complete(action, *, warning=False):
        review = start(action)
        facts = review["facts"]
        if warning:
            assert "already taken a post-cycle action" in facts["post_cycle_warning"]
            assert facts["submit_label"] == (
                "Record as an exception" if action == shift else "Continue anyway"
            )
        else:
            assert not facts["post_cycle_warning"]
        saved = client.post(review["commandHref"], review["values"])
        assert saved.status_code == 200, saved.content
        return facts

    balance = gang.recompute_credits()
    if ordinary_first:
        complete(ordinary)
        complete(shift, warning=True)
    else:
        complete(shift)
        a.revise(shift, name="Evening shift")
        repeat = complete(shift)
        assert repeat["post_cycle_usage"] == "Fighters this cycle: 1 of 1."
        assert gang.recompute_credits() == balance + 34
        complete(ordinary, warning=True)

    mixed = complete(shift, warning=True)
    assert "pays the action’s credits again" in mixed["post_cycle_warning"]
    assert "reached its limit" not in mixed["post_cycle_warning"]


@pytest.mark.parametrize("extra_first", [True, False])
def test_repeat_use_does_not_change_a_separate_additional_payout(
    ended_sequence, player, client, extra_first
):
    from n26.core.operations import operation
    from n26.library import authoring as a

    gang, fighter, start = ended_sequence
    basic = a.create_outcome("Collect", a.apply_changes(a.give_gang_credits(5)))
    extra = a.create_outcome("Bonus", a.apply_changes(a.give_gang_credits(7)))
    action = a.create_action(
        "Recovery run",
        "post_cycle",
        outcomes=[basic],
        requires_ended_cycle=True,
        allow_repeat_in_cycle=True,
    )
    a.add_action_outcome(action, extra, additional_use=True)
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)

    def review(outcome):
        choose = start(action)
        selected = client.post(
            choose["commandHref"], {**choose["values"], "outcome": str(outcome.pk)}
        )
        return client.get(selected.json()["nextUrl"], follow=True).context[
            "action_props"
        ]

    for outcome in ([extra, basic] if extra_first else [basic, extra]) + [basic]:
        page = review(outcome)
        assert not page["facts"]["post_cycle_warning"]
        assert client.post(page["commandHref"], page["values"]).status_code == 200
    warning = review(extra)["facts"]["post_cycle_warning"]
    assert "already used Bonus" in warning
    assert "pays the action’s credits again" in warning


def test_suit_name_alone_has_no_repeat_right(ended_sequence, player, client):
    from n26.core.operations import operation
    from n26.library import authoring as a

    gang, fighter, start = ended_sequence
    outcome = a.create_outcome("Repair", a.apply_changes(a.give_gang_credits(5)))
    suit = a.create_action("Suit Evolution", "post_cycle", outcomes=[outcome])
    with operation(gang, actor=player) as op:
        op.assign(suit, miniature=fighter)
    review = start(suit)
    assert client.post(review["commandHref"], review["values"]).status_code == 200
    repeat = start(suit)
    assert repeat["facts"]["submit_label"] == "Record as an exception"


def test_counter_undo_uses_the_completed_award_and_fresh_balance(
    ended_sequence, counter_action, player, owner, client
):
    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.library import authoring as a

    gang, fighter, start = ended_sequence
    action, outcome, change, balance = counter_action
    page = start(action)
    saved = client.post(page["commandHref"], page["values"])
    url = saved.json()["nextUrl"]
    a.revise(action, name="Debrief")
    a.revise(outcome, name="Gain nine marks")
    a.revise(change, amount=9)
    client.force_login(owner)
    done = client.get(url).context["action_props"]
    assert done["title"] == "Field study"
    assert done["facts"]["outcome"] == "Gain three marks"
    assert done["facts"]["undo_label"] == "Undo Field study"
    undo_url = done["facts"]["undo_href"]
    undo = client.get(undo_url).context["action_props"]
    assert undo["facts"]["changes"] == [
        {"kind": "counter", "name": "Marks", "before": 3, "after": 0}
    ]
    with operation(gang, actor=player) as op:
        op.tally(balance, 1)
    stale = client.post(undo["commandHref"], undo["values"])
    assert stale.status_code == 422
    assert "counter changed" in stale.json()["errors"]["__all__"][0]
    fresh = client.get(undo_url).context["action_props"]
    assert fresh["facts"]["changes"][0]["after"] == 1
    result = client.post(fresh["commandHref"], fresh["values"])
    assert result.status_code == 200, result.content
    assert result.json()["nextUrl"].endswith("?actions=recorded")
    assert client.post(fresh["commandHref"], fresh["values"]).json()["replayed"]
    balance.refresh_from_db()
    assert balance.counter_value.value == 1
    record = ActionRecord.objects.get(fighter=fighter)
    assert record.state == ActionRecord.State.UNDONE
    history = client.get(result.json()["nextUrl"]).context["props"]
    row = history["records"][0]
    assert (row["action"], row["outcome"], row["state"]) == (
        "Field study",
        "Gain three marks",
        "Undone",
    )
    assert row["fighterId"] == history["fighters"][0]["id"]
    assert history["fighters"][0]["actions"][0]["available"]


def test_counter_undo_rejects_extra_tallies_even_if_the_balance_matches(
    ended_sequence, counter_action, player, client
):
    from n26.core.action_records import counter_undo_snapshot
    from n26.core.models import ActionRecord
    from n26.core.operations import operation

    gang, fighter, start = ended_sequence
    action, _, _, balance = counter_action
    page = start(action)
    assert client.post(page["commandHref"], page["values"]).status_code == 200
    record = ActionRecord.objects.get(fighter=fighter)
    with operation(gang, actor=player) as op:
        op.tally(balance, 1, action_record=record)
        op.tally(balance, -1, action_record=record)
    with pytest.raises(Refusal, match="on its own"):
        counter_undo_snapshot(record)


def test_counter_undo_keeps_the_minimum_and_earned_rank(
    ended_sequence, counter_action, player, homebrew, client
):
    from n26.core.models import ActionAllowance
    from n26.core.operations import operation
    from n26.library import authoring as a

    gang, fighter, start = ended_sequence
    action, _, change, balance = counter_action
    ranks = a.create_rank_table(
        "Field ranks", change.counter, thresholds=[3], pack=homebrew
    )
    advancement = a.create_action(
        "Mastery",
        "post_cycle",
        allowance_rule=a.rank_allowance_rule(change.counter, pack=homebrew),
        pack=homebrew,
    )
    with operation(gang, actor=player) as op:
        op.assign(advancement, miniature=fighter)
        op.assign(ranks, miniature=fighter)
    review = start(action)
    saved = client.post(review["commandHref"], review["values"])
    receipt = client.get(saved.json()["nextUrl"]).context["action_props"]
    undo_url = receipt["facts"]["undo_href"]
    undo = client.get(undo_url).context["action_props"]
    assert undo["facts"]["undo_detail"] == "Mastery will be on hold until 3 Marks."
    with operation(gang, actor=player) as op:
        op.tally(balance, -1)
    refused = client.post(undo["commandHref"], undo["values"])
    assert refused.status_code == 422
    assert "enough Marks" in refused.json()["errors"]["__all__"][0]
    allowance = ActionAllowance.objects.get(fighter=fighter, action=advancement)
    with operation(gang, actor=player) as op:
        op.tally(balance, 1)
    with operation(gang, actor=player) as op:
        op.apply_allowance_by_hand(fighter, advancement, uuid4(), allowance=allowance)
    refused = client.post(undo["commandHref"], undo["values"])
    assert refused.status_code == 422
    assert "advancement earned" in refused.json()["errors"]["__all__"][0]
    balance.refresh_from_db()
    assert balance.counter_value.value == 3


@pytest.mark.parametrize("mode", ["set", "paid", "multiple"])
def test_counter_undo_ignores_non_awards_and_other_changes(
    ended_sequence, counter_action, mode, client, homebrew
):
    from n26.core.action_records import counter_undo_snapshot
    from n26.core.models import ActionRecord
    from n26.library import authoring as a

    _, fighter, start = ended_sequence
    action, outcome, change, _ = counter_action
    if mode == "set":
        a.revise(change, mode="set")
    elif mode == "paid":
        a.add_action_price_component(
            action, resource="credits", payer="gang", amount=5, pack=homebrew
        )
    else:
        a.add_apply_change(
            outcome.operation,
            a.counter_change(change.counter, "add", 1, pack=homebrew),
            pack=homebrew,
        )
    review = start(action)
    saved = client.post(review["commandHref"], review["values"])
    receipt = client.get(saved.json()["nextUrl"]).context["action_props"]
    assert not receipt["facts"]["undo_href"]
    with pytest.raises(Refusal, match="no counter award"):
        counter_undo_snapshot(ActionRecord.objects.get(fighter=fighter))


def test_train_cannot_undo_only_the_xp_from_a_mixed_reward(
    ended_sequence, player, client, campaign
):
    from n26.core.deletion import destroy_campaign
    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.models import Action, Counter
    from n26.library.standard_content import STANDARD_CONTENT

    gang, fighter, start = ended_sequence
    STANDARD_CONTENT["train-action"].create()
    train = Action.objects.in_default_pack().get(name="Train")
    authoring.add_apply_change(
        train.outcomes.get().outcome.operation, authoring.give_gang_credits(15)
    )
    with operation(gang, actor=player) as op:
        xp = op.assign(
            Counter.objects.in_default_pack().get(name="XP"), miniature=fighter
        )
        op.tally(xp, 3)
    balance = gang.recompute_credits()
    review = start(train)
    saved = client.post(review["commandHref"], review["values"])
    assert saved.status_code == 200, saved.content
    receipt = client.get(saved.json()["nextUrl"]).context["action_props"]
    assert not receipt["facts"]["undo_href"]
    record = ActionRecord.objects.get(fighter=fighter, action=train)
    with (
        pytest.raises(Refusal, match="cannot undo this action"),
        operation(gang, actor=player) as op,
    ):
        op.undo_action(record, expected={})
    record.refresh_from_db()
    xp.refresh_from_db()
    assert record.state == ActionRecord.State.COMPLETED
    assert xp.counter_value.value == 5
    assert gang.recompute_credits() == balance + 15

    stale = start(train)
    draft = ActionRecord.objects.get(fighter=fighter, state=ActionRecord.State.STARTED)
    assert draft.source["requires_ended_cycle"]
    # Older Train records saved the editable field even though Train always required a cycle.
    draft.source["requires_ended_cycle"] = False
    draft.save(update_fields=["source"])
    authoring.revise(train, requires_ended_cycle=False)
    _migrate_train_entry()
    draft.refresh_from_db()
    assert draft.source["requires_ended_cycle"] and draft.source["name"] == "Train"
    authoring.revise(train, name="Practice", requires_ended_cycle=False)
    destroy_campaign(campaign)
    assert client.post(stale["commandHref"], stale["values"]).status_code == 422
    assert gang.recompute_credits() == balance + 15


def _migrate_train_entry():
    from importlib import import_module
    from types import SimpleNamespace

    from gyrinx.historical_state import historical_state

    node = "0152_train_cycle_entry"
    migration = import_module(f"n26.library.migrations.{node}")
    migration.pin_cycle_entry(
        historical_state([("library", node)]).apps,
        SimpleNamespace(connection=connection),
    )


def test_train_entry_migration_preserves_other_packs_and_qualified_actions(homebrew):
    from n26.library import authoring

    normal = authoring.create_action("TRAIN", "post_cycle")
    other = authoring.create_action("Train", "post_cycle", pack=homebrew)
    qualified = authoring.create_action("Train", "post_cycle", qualifier="Alternative")
    _migrate_train_entry()
    _migrate_train_entry()
    for action in (normal, other, qualified):
        action.refresh_from_db()
    assert normal.requires_ended_cycle
    assert not other.requires_ended_cycle and not qualified.requires_ended_cycle


def test_deleted_campaign_preserves_owner_access_to_receipts_and_cancel(
    ended_sequence, campaign, owner, player, client, post_cycle_flag
):
    from n26.core.action_stages import flow_url
    from n26.core.deletion import destroy_campaign
    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.library import authoring

    gang, fighter, start = ended_sequence
    action = authoring.create_action(
        "Yard shift",
        "post_cycle",
        outcomes=[
            authoring.create_outcome(
                "Finish shift", authoring.apply_changes(authoring.give_gang_credits(15))
            )
        ],
        requires_ended_cycle=True,
    )
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
    balance = gang.recompute_credits()
    review = start(action)
    saved = client.post(review["commandHref"], review["values"])
    assert saved.status_code == 200
    receipt_url = saved.json()["nextUrl"]
    stale = start(action)
    draft = ActionRecord.objects.get(fighter=fighter, state=ActionRecord.State.STARTED)
    destroy_campaign(campaign)
    draft.refresh_from_db()
    assert draft.cycle_id is None
    client.force_login(owner)
    assert client.get(receipt_url).status_code == 404
    assert client.get(flow_url(fighter, draft, "cancel")).status_code == 404
    client.force_login(player)
    response = client.post(stale["commandHref"], stale["values"])
    assert response.status_code == 422
    assert gang.recompute_credits() == balance + 15
    held = client.get(flow_url(fighter, draft, "resume")).context["action_props"]
    assert held["facts"]["stage"] == "on-hold"
    cancel = client.get(held["facts"]["cancel_href"]).context["action_props"]
    assert client.post(cancel["commandHref"], cancel["values"]).status_code == 200
    draft.refresh_from_db()
    assert draft.state == ActionRecord.State.CANCELLED
    receipt = client.get(receipt_url, follow=True).context["action_props"]
    assert receipt["facts"]["receipt"][0]["value"] == "+15¢"
    undo = client.get(receipt["facts"]["undo_href"]).context["action_props"]
    assert client.post(undo["commandHref"], undo["values"]).status_code == 200
    assert gang.recompute_credits() == balance
    post_cycle_flag.delete()
    assert client.get(receipt_url).status_code == 404


def test_authored_visits_pool_points_and_retain_each_receipt(
    ended_sequence, player, client
):
    import json

    from n26.core.browse import TRADING_POST, browse
    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.core.trading import receipt_for
    from n26.library import authoring
    from n26.library.action_builder import create_from_draft
    from n26.tests.sandbox.actions import buy, refund

    gang, fighter, start = ended_sequence
    counter = authoring.create_counter("Visit allowance")
    with operation(gang, actor=player) as op:
        value = op.assign(counter, miniature=fighter)
        op.tally(value, 2)
    gear = authoring.create_wargear("Trade kit", price=5, trade_point_price=1)
    post = authoring.create_trading_post(contains=[type(gear)])
    line = next(
        row for row in browse(post, TRADING_POST).all_lines() if row.name == gear.name
    )
    undo_urls = []
    for name, change, amount in (
        (
            "Rank visit",
            {"kind": "trade_points_from_counter", "counter": str(counter.pk)},
            2,
        ),
        ("Extra visit", {"kind": "trade_points", "amount": "1"}, 1),
    ):
        action = create_from_draft(
            json.dumps(
                {
                    "name": name,
                    "timing": "post_cycle",
                    "requiresEndedCycle": True,
                    "useMode": "free",
                    "outcomes": [
                        {
                            "name": f"{name} contribution",
                            "operation": "changes",
                            "changes": [change],
                        }
                    ],
                }
            )
        )
        with operation(gang, actor=player) as op:
            op.assign(action, miniature=fighter)
        review = start(action)
        assert review["facts"]["receipt"][0]["value"] == f"+{amount} TP"
        confirm = client.post(review["commandHref"], review["values"])
        assert confirm.status_code == 200, confirm.content
        assert client.post(review["commandHref"], review["values"]).status_code == 200
        receipt = client.get(confirm.json()["nextUrl"]).context["action_props"]
        assert any(
            line["value"] == f"+{amount} TP" for line in receipt["facts"]["receipt"]
        )
        undo_urls.append(receipt["facts"]["undo_href"])
        if amount == 2:
            purchase = buy(fighter, line)
        record = ActionRecord.objects.get(action=action, fighter=fighter)
        event = record.ledger_events.get(kind=LedgerEvent.Kind.VISITED_TRADING_POST)
        gang.refresh_from_db()
        assert (event.trading_post_visit_id, event.cycle_id, event.actor_id) == (
            gang.open_visit.pk,
            record.cycle_id,
            player.pk,
        )
    receipt = receipt_for(gang)
    assert (receipt.available, receipt.spent, receipt.remaining) == (3, 1, 2)
    assert len(receipt.contributors) == 2
    # Removing the later contribution is safe. The first contribution backs the purchase.
    undo = client.get(undo_urls[1]).context["action_props"]
    assert client.post(undo["commandHref"], undo["values"]).status_code == 200
    blocked = client.get(undo_urls[0]).context["action_props"]
    assert blocked["facts"]["stage"] == "unavailable"
    refund(purchase)
    undo = client.get(undo_urls[0]).context["action_props"]
    assert client.post(undo["commandHref"], undo["values"]).status_code == 200
    gang.refresh_from_db()
    assert receipt_for(gang).available == 0
    assert not receipt_for(gang).contributors


def test_correcting_an_additional_action_keeps_its_original_cycle_allowance(
    ended_sequence, player, make_statline
):
    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.core.post_cycle import action_review
    from n26.library import authoring as a
    from n26.library.models import Slot, Stat
    from n26.tests.sandbox.actions import buy, changes_stat, targets_model

    gang, fighter, start = ended_sequence
    field = fighter.membership.profile.statline_type.stats.get(stat__short_name="M")
    make_statline(fighter.membership.profile, **{field.field_name: "5"})
    kind = a.create_slot_type("Rig upgrades")
    movement = Stat.objects.get(short_name="M")
    tier = a.create_pickable(
        "Servo", kind, effects=[(targets_model(), changes_stat(movement, "improve", 1))]
    )
    picks = a.create_picklist("Upgrades", kind)
    a.add_picklist_member(picks, tier, level=1)
    slot = a.create_slot(
        "Upgrade",
        kind,
        picks,
        min_picks=0,
        max_picks=1,
        mode=Slot.Mode.TIER_LADDER,
        assigned_to=Slot.WillBeAssignedTo.BEARER,
    )
    rig = a.create_wargear("Field rig", price=0)
    a.add_built_in(rig, slot)
    first, second = [buy(fighter, thing=rig, paid=0) for _ in range(2)]
    extra = a.create_outcome("Tune rig", a.augment_carried_item(kind))
    ordinary = a.create_outcome("Ordinary upgrade", a.augment_carried_item(kind))
    action = a.create_action(
        "Workshop", "post_cycle", outcomes=[ordinary], requires_ended_cycle=True
    )
    a.add_action_outcome(action, extra, additional_use=True)
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
    start(action)
    draft = ActionRecord.objects.get(fighter=fighter, action=action)
    terms = {"item_assignment": str(first.pk), "intended_pick": str(tier.pk)}
    with operation(gang, actor=player) as op:
        reviewed = op.review_action(draft, outcome=extra, terms=terms)
        completed = op.complete_action(
            reviewed, revision=reviewed.revision, review=reviewed.review, outcome=extra
        )

    start(action)
    next_use = ActionRecord.objects.get(
        fighter=fighter, action=action, state=ActionRecord.State.STARTED
    )

    def check_allowances():
        next_use.outcome = extra
        assert "already used Tune rig" in action_review(next_use).warning
        next_use.outcome = ordinary
        assert not action_review(next_use).warning

    check_allowances()
    terms = {**terms, "item_assignment": str(second.pk)}
    with operation(gang, actor=player) as op:
        correction = op.review_action_correction(completed, terms=terms)
    check_allowances()
    with operation(gang, actor=player) as op:
        op.correct_action(
            correction,
            revision=correction.revision,
            review=correction.review,
            terms=terms,
        )
    check_allowances()


def test_paid_visit_uses_the_counter_at_each_change_and_links_the_mixed_receipt(
    ended_sequence, player, client
):
    from n26.core.operations import operation
    from n26.library import authoring as a
    from n26.tests.sandbox.actions import modifier, targets_model

    gang, fighter, start = ended_sequence
    counter = a.create_counter("Contact rating")
    contact = a.create_subtype("Market contact")
    modifier(
        "Extra point",
        targets_model(),
        a.ef_contributes_to_counter(counter, 1),
        carried_by=contact,
    )
    contribute = a.contribute_trade_points(counter=counter)
    outcome = a.create_outcome(
        "Visit",
        a.apply_changes(
            contribute,
            a.counter_change(counter, "set", 1),
            a.contribute_trade_points(counter=counter),
        ),
    )
    action = a.create_action(
        "Market errands",
        "post_cycle",
        outcomes=[
            outcome,
            a.create_outcome(
                "Short visit",
                a.apply_changes(a.contribute_trade_points(counter=counter)),
            ),
        ],
        requires_ended_cycle=True,
        use_price=[
            {"resource": "counter", "payer": "fighter", "counter": counter, "amount": 2}
        ],
    )
    with operation(gang, actor=player) as op:
        op.assign(contact, miniature=fighter)
        op.assign(action, miniature=fighter)
        held = op.assign(counter, miniature=fighter)
        op.tally(held, 5)
    choice = start(action)
    assert {
        item["name"]: item["description"] for item in choice["facts"]["outcomes"]
    } == {
        "Visit": "Adds 6 TP. Uses this model’s ordinary action.",
        "Short visit": "Adds 4 TP. Uses this model’s ordinary action.",
    }
    selected = client.post(
        choice["commandHref"], {**choice["values"], "outcome": str(outcome.pk)}
    )
    assert selected.status_code == 200, selected.content
    review = client.get(selected.json()["nextUrl"], follow=True).context["action_props"]
    assert [
        line["value"]
        for line in review["facts"]["receipt"]
        if line["value"].endswith(" TP")
    ] == ["+4 TP", "+2 TP"]
    response = client.post(review["commandHref"], review["values"])
    assert response.status_code == 200, response.content
    done_url = response.json()["nextUrl"]
    facts = client.get(done_url).context["action_props"]["facts"]
    assert facts["visit_href"]
    assert not facts["undo_href"]
    gang.refresh_from_db()
    assert gang.open_visit.trade_points == 6
    with operation(gang, actor=player) as op:
        op.leave_trading_post()
    closed = client.get(done_url).context["action_props"]["facts"]
    assert not closed["visit_href"]
    assert closed["visit_note"] == "This Trading Post visit has ended."


@pytest.mark.parametrize("as_json", [False, True])
def test_owner_can_finish_manual_visit_and_resume_the_same_cycle_action(
    ended_sequence, owner, player, client, as_json
):
    from django.urls import reverse

    from n26.core.operations import operation
    from n26.library import authoring as a
    from n26.tests.fixtures import island_props

    gang, fighter, start = ended_sequence
    action = a.create_action(
        "Contact the merchant",
        "post_cycle",
        requires_ended_cycle=True,
        outcomes=[
            a.create_outcome(
                "Trade", a.apply_changes(a.contribute_trade_points(amount=2))
            )
        ],
    )
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
    sheet = reverse("n26-gang", args=[gang.pk])
    sheet_page = client.get(sheet)
    assert f"?action={action.pk}" in sheet_page.content.decode()
    initial = island_props(sheet_page.content, "gang-sheet")
    refreshed = client.get(reverse("n26-gang-sheet-data", args=[gang.pk])).json()
    for page in (initial, refreshed):
        assert page["campaign"]["sequence"]["visit_action"] == str(action.pk)
    review = start(action)
    with operation(gang, actor=player) as op:
        op.visit_trading_post([], brought=4)
    conflict = client.post(review["commandHref"], review["values"])
    assert conflict.status_code == 409
    blocked_url = conflict.json()["reviewUrl"]
    blocked = client.get(blocked_url, follow=True).context["action_props"]
    assert blocked["facts"]["stage"] == "visit-blocked"
    manage = blocked["facts"]["blocked_visit_href"]
    client.force_login(owner)
    assert not client.get(blocked_url, follow=True).context["action_props"]["facts"][
        "blocked_visit_href"
    ]
    assert client.get(manage).status_code == 404
    client.force_login(player)
    visit = island_props(client.get(manage).content, "gang-edit")["visit"]
    finish = visit["href"]
    command = {"act": "finish"}
    headers = {}
    if as_json:
        headers["HTTP_ACCEPT"] = "application/json"
        command.update(
            activity=visit["activity"],
            revision=visit["revision"],
            request_key=visit["requestKey"],
        )
    response = client.post(finish, command, **headers)
    if as_json:
        assert response.status_code == 200
        assert response.json()["requestKey"] == visit["requestKey"]
        resume = response.json()["nextUrl"]
    else:
        assert response.status_code == 302
        resume = response.url
    resumed = client.get(resume, follow=True).context["action_props"]
    assert resumed["facts"]["stage"] == "review"
    saved = client.post(resumed["commandHref"], resumed["values"])
    assert saved.status_code == 200, saved.content
    done = saved.json()["nextUrl"]
    # Replaying the old finish form leaves the replacement cycle visit open.
    replay = client.post(finish, command, **headers)
    if as_json:
        assert replay.json()["nextUrl"] == resume
    else:
        assert replay.url == resume
    assert client.get(done).context["action_props"]["facts"]["undo_href"]
    client.force_login(owner)
    receipt = client.get(done).context["action_props"]["facts"]
    assert "gang owner" in receipt["visit_note"]
    assert not receipt["visit_href"]
    with operation(gang, actor=player) as op:
        op.leave_trading_post()
    closed = client.get(done).context["action_props"]["facts"]
    assert not closed["undo_href"]
    assert "ended" in closed["visit_note"]


def test_visit_uses_only_active_model_counters_and_model_targeted_bonuses(
    ended_sequence, player, client
):
    from n26.core.action_records import eligible_outcomes
    from n26.core.operations import operation
    from n26.core.trading import model_counter_readings
    from n26.library import authoring as a
    from n26.tests.sandbox.actions import modifier, targets_every_model

    gang, fighter, start = ended_sequence
    counter = a.create_counter("Market contacts")
    visit = a.create_outcome(
        "Visit", a.apply_changes(a.contribute_trade_points(counter=counter))
    )
    action = a.create_action("Trade run", "post_cycle", requires_ended_cycle=True)
    a.add_action_outcome(action, visit, eligibility_counter=counter)
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
        op.tally(op.assign(counter, gang=gang), 7)
    assert visit not in eligible_outcomes(action, fighter)

    contact = a.create_rule("Market introduction")
    modifier(
        "Contacts for each fighter",
        targets_every_model(),
        a.ef_contributes_to_counter(counter, 2),
        carried_by=contact,
    )
    with operation(gang, actor=player) as op:
        op.assign(contact, gang=gang)
    assert model_counter_readings(fighter)[counter.pk][0] == 2
    with operation(gang, actor=player) as op:
        op.tally(op.assign(counter, miniature=fighter), 3)
    assert model_counter_readings(fighter)[counter.pk][0] == 5

    review = start(action)
    assert review["facts"]["receipt"][0]["value"] == "+5 TP"
    confirmed = client.post(review["commandHref"], review["values"])
    assert confirmed.status_code == 200, confirmed.content
    gang.refresh_from_db()
    assert gang.open_visit.trade_points == 5


def test_first_visit_refuses_an_overflowing_contribution(
    ended_sequence, player, client
):
    from n26.core.operations import operation
    from n26.library import authoring as a
    from n26.tests.sandbox.actions import modifier, targets_model

    gang, fighter, start = ended_sequence
    counter = a.create_counter("Allowance")
    contact = a.create_subtype("Market broker")
    modifier(
        "Bonus",
        targets_model(),
        a.ef_contributes_to_counter(counter, 1),
        carried_by=contact,
    )
    outcome = a.create_outcome(
        "Visit", a.apply_changes(a.contribute_trade_points(counter=counter))
    )
    action = a.create_action(
        "Market errands", "post_cycle", outcomes=[outcome], requires_ended_cycle=True
    )
    with operation(gang, actor=player) as op:
        op.assign(contact, miniature=fighter)
        op.assign(action, miniature=fighter)
        op.tally(op.assign(counter, miniature=fighter), 2_147_483_647)
    review = start(action)
    response = client.post(review["commandHref"], review["values"])
    assert response.status_code == 422
    assert b"allowance limit" in response.content
    gang.refresh_from_db()
    assert gang.open_visit is None


@pytest.mark.parametrize("extra_first", [True, False])
def test_connected_and_ordinary_visit_each_have_one_use(
    ended_sequence, player, client, make_profile, extra_first
):
    from n26.core.operations import operation
    from n26.core.trading import receipt_for
    from n26.library import authoring
    from n26.library.models import Action, Subtype
    from n26.library.standard_content import STANDARD_CONTENT

    gang, fighter, start = ended_sequence
    skill = authoring.create_skill("Connected")
    make_profile("Underhive Trader")
    seed = STANDARD_CONTENT["post-cycle-trading-post"]
    seed.create()
    seed.create()
    assert seed.check() == (5, 5)
    action = Action.objects.get(name="Visit Trading Post")
    with operation(gang, actor=player) as op:
        op.assign(skill, miniature=fighter)
        op.assign(Subtype.objects.get(name="Leader"), miniature=fighter)

    def review(additional):
        choose = start(action)
        key = str(action.outcomes.get(additional_use=additional).outcome_id)
        selected = client.post(
            choose["commandHref"], {**choose["values"], "outcome": key}
        )
        assert selected.status_code == 200, selected.content
        return client.get(selected.json()["nextUrl"], follow=True).context[
            "action_props"
        ]

    for position, additional in enumerate([extra_first, not extra_first]):
        page = review(additional)
        assert not page["facts"]["post_cycle_warning"]
        assert page["facts"]["receipt"][0]["value"] == (
            "+1 TP" if additional else "+2 TP"
        )
        response = client.post(page["commandHref"], page["values"])
        assert response.status_code == 200, response.content
        history = client.get(page["postCycleHref"]).context["props"]
        (row,) = history["fighters"]
        assert [
            r["action"] for r in history["records"] if r["fighterId"] == row["id"]
        ] == ["Visit Trading Post"] * (position + 1)
        assert row["hasAvailableAction"] is (position == 0)
        (visit,) = row["actions"]
        assert visit["available"] is (position == 0)
        assert visit["additional"] == (
            "Connected visit" if not extra_first and position == 0 else ""
        )
        assert history["records"][0]["participation"] == (
            ["Additional action"] if additional else []
        )
    gang.refresh_from_db()
    assert receipt_for(gang).remaining == 3
    third = review(True)
    assert "already used Connected visit" in third["facts"]["post_cycle_warning"]


@pytest.mark.django_db(transaction=True)
def test_concurrent_visitors_share_one_cycle_allowance(
    ended_sequence, player, client, make_profile
):
    from queue import Queue

    from django.test import Client

    from n26.core.operations import operation
    from n26.core.trading import receipt_for
    from n26.library import authoring
    from n26.tests.sandbox.actions import hire

    gang, fighter, start = ended_sequence
    other = hire(gang, make_profile("Scout"), "Finch")
    outcome = authoring.create_outcome(
        "Contribute",
        authoring.apply_changes(authoring.contribute_trade_points(amount=2)),
    )
    action = authoring.create_action(
        "Market trip", "post_cycle", outcomes=[outcome], requires_ended_cycle=True
    )
    with operation(gang, actor=player) as op:
        for member in (fighter, other):
            op.assign(action, miniature=member)
    late = hire(gang, make_profile("Courier"), "Wren")
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=late)
    before_opening = start(action, late)
    waiting = Queue()
    for member in (fighter, other):
        waiting.put(start(action, member))

    def confirm():
        own_client = Client()
        own_client.cookies = client.cookies.copy()
        review = waiting.get_nowait()
        response = own_client.post(review["commandHref"], review["values"])
        assert response.status_code == 200, response.content

    concurrent(confirm)
    gang.refresh_from_db()
    receipt = receipt_for(gang)
    assert receipt.remaining == 4
    assert {visitor.name for visitor in receipt.contributors} == {
        fighter.name,
        other.name,
    }
    # Closing a reviewed pool must not recreate it on late confirmation.
    stale = start(action)
    with operation(gang, actor=player) as op:
        op.leave_trading_post()
    assert (
        client.post(before_opening["commandHref"], before_opening["values"]).status_code
        == 422
    )
    assert client.post(stale["commandHref"], stale["values"]).status_code == 422
    gang.refresh_from_db()
    assert gang.open_visit is None
    with operation(gang, actor=player) as op:
        op.visit_trading_post(brought=7)
    assert client.post(stale["commandHref"], stale["values"]).status_code == 409
    gang.refresh_from_db()
    assert receipt_for(gang).remaining == 7


@pytest.mark.parametrize("connected_first", [True, False])
def test_connected_does_not_use_an_ordinary_train_action(
    ended_sequence, player, client, connected_first
):
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.models import Action, Counter
    from n26.library.standard_content import STANDARD_CONTENT

    gang, fighter, start = ended_sequence
    skill = authoring.create_skill("Connected")
    STANDARD_CONTENT["train-action"].create()
    STANDARD_CONTENT["post-cycle-trading-post"].create()
    with operation(gang, actor=player) as op:
        op.assign(skill, miniature=fighter)
        xp = op.assign(
            Counter.objects.in_default_pack().get(name="XP"), miniature=fighter
        )
        op.tally(xp, 3)
    actions = [
        Action.objects.get(name=name) for name in ("Visit Trading Post", "Train")
    ]
    if not connected_first:
        actions.reverse()
    for action in actions:
        review = start(action)
        assert review["facts"]["stage"] == "review"
        assert not review["facts"]["post_cycle_warning"]
        assert client.post(review["commandHref"], review["values"]).status_code == 200


@pytest.fixture
def bionics(ended_sequence, make_profile, player):
    from n26.core.operations import operation
    from n26.library.models import Action, Pickable, Slot, Subtype
    from n26.library.standard_content import STANDARD_CONTENT
    from n26.tests.sandbox.actions import hire

    gang, leader, start = ended_sequence
    doc = hire(gang, make_profile("Rogue Doc"), "Iona")
    mara = hire(gang, make_profile("Ganger"), "Mara")
    setup = STANDARD_CONTENT["fit-bionics"]
    setup.create()
    setup.create()
    assert setup.status() == "complete"
    slot = Slot.objects.get(name="Lasting Injury")
    hand = Pickable.objects.get(slot_type=slot.slot_type, name="Hand Injury")
    critical = Pickable.objects.get(slot_type=slot.slot_type, name="Critical Injury")
    with operation(gang, actor=player) as op:
        op.assign(Subtype.objects.get(name="Leader"), miniature=leader)
        anchor = op.assign(slot, miniature=mara)
        hands = [op.choose(anchor, hand), op.choose(anchor, hand)]
        critical_pick = op.choose(anchor, critical)
    return (
        gang,
        leader,
        doc,
        mara,
        hands,
        critical_pick,
        Action.objects.get(name="Fit Bionics"),
        start,
    )


@pytest.mark.parametrize(
    "acting,number,expected", [("doc", 1, 0), ("doc", 2, 50), ("leader", 2, 100)]
)
def test_fit_bionics_charges_once_and_records_patient(
    bionics, acting, number, expected, client, owner
):
    gang, leader, doc, mara, hands, critical, action, start = bionics
    before = gang.recompute_credits()
    choose = start(action, doc if acting == "doc" else leader)
    choices = choose["facts"]["effectSelection"]["choices"]
    assert {r["patientName"] for r in choices} == {"Mara"}
    assert [r["key"] for r in choices if r["disabled"]] == [str(critical.pk)]
    selected = client.post(
        choose["commandHref"],
        {**choose["values"], "selection": ",".join(str(r.pk) for r in hands[:number])},
    )
    assert selected.status_code == 200, selected.content
    client.force_login(owner)
    review = client.get(selected.json()["nextUrl"]).context["action_props"]
    assert "Mara" in review["facts"]["reviewChoice"]["title"]
    assert any(
        line["value"] == f"{expected}¢" and line["label"] == "This action"
        for line in review["facts"]["payments"][0]
    )
    saved = client.post(review["commandHref"], review["values"])
    assert saved.status_code == 200, saved.content
    assert client.post(review["commandHref"], review["values"]).json()["replayed"]
    assert gang.recompute_credits() == before - expected
    for row in [*hands, critical]:
        row.refresh_from_db()
        assert row.archived == (row in hands[:number])


def test_fit_bionics_refuses_critical_and_mixed_patients(bionics, player):
    from n26.core.effect_removal import EffectSelectionChanged, target
    from n26.core.models import ActionRecord
    from n26.core.operations import operation

    gang, leader, doc, mara, hands, critical, action, _ = bionics
    with operation(gang, actor=player) as op:
        anchor = op.assign(hands[0].chosen_for.slot, miniature=leader)
        other = op.choose(anchor, hands[0].pickable)
    record = ActionRecord(gang=gang, fighter=doc, action=action)
    configured = action.outcomes.get().outcome.operation
    for rows in [[critical], [hands[0], other]]:
        with pytest.raises(EffectSelectionChanged):
            target(record, configured, {"effects": [str(row.pk) for row in rows]})


@pytest.mark.parametrize("legacy_receipt", [False, True])
def test_fit_bionics_warns_in_both_orders_and_undo_restores_only_treatment(
    bionics, player, client, legacy_receipt
):
    from n26.core.operations import operation
    from n26.library.models import Action, Counter
    from n26.library.standard_content import STANDARD_CONTENT

    gang, _, doc, patient, hands, critical, action, start = bionics
    before = gang.recompute_credits()
    STANDARD_CONTENT["train-action"].create()
    train = Action.objects.get(name="Train")
    with operation(gang, actor=player) as op:
        xp = Counter.objects.get(name="XP")
        balance = patient.assignments.filter(
            counter=xp, archived=False
        ).first() or op.assign(xp, miniature=patient)
        op.tally(balance, 3)

    def submit(page, **values):
        response = client.post(page["commandHref"], {**page["values"], **values})
        assert response.status_code == 200, response.content
        return response.json()["nextUrl"]

    def page(url):
        return client.get(url, follow=True).context["action_props"]

    training = page(submit(start(train, patient)))
    # The first saved draft predates the author's warning. Reloading review must
    # show the new setting and let the player confirm it.
    action.warn_selected_fighter_action = False
    action.save()
    review_url = submit(
        start(action, doc), selection=",".join(str(row.pk) for row in hands)
    )
    assert not page(review_url)["facts"]["post_cycle_warning"]
    action.warn_selected_fighter_action = True
    action.save()
    review = page(review_url)
    assert "Mara already took Train" in review["facts"]["post_cycle_warning"]
    assert review["facts"]["submit_label"] == "Continue anyway"
    with operation(gang, actor=player) as op:
        op.rename(patient, "Mae")
    review = page(review_url)
    treatment = page(submit(review))
    from n26.core.models import ActionRecord

    record = ActionRecord.objects.get(action=action)
    assert record.review["target"]["restricted_fighter"] == str(patient.pk)
    if legacy_receipt:
        record.review["target"].pop("restricted_fighter")
        record.review["target"].pop("subject")
        assert record.review["target"]["warn_patient_action"] is True
        record.save(update_fields=["review"])
    # Changing today's content cannot change the rule on a completed receipt.
    action.warn_selected_fighter_action = False
    action.save(update_fields=["warn_selected_fighter_action"])
    submit(page(training["facts"]["undo_href"]))

    def participation():
        props = client.get(treatment["postCycleHref"]).context["props"]
        selected = next(
            row for row in props["fighters"] if row["id"] == str(patient.pk)
        )
        result = next(row for row in props["records"] if row["id"] == str(record.pk))
        return selected, result

    selected, result = participation()
    assert not selected["hasAvailableAction"]
    assert selected["actions"] and not any(a["available"] for a in selected["actions"])
    assert result["usesActionOf"] == selected["id"]
    assert result["selectedName"] == "Mae"
    assert result["participation"] == ["Uses Mae’s action"]
    assert "Mae" not in result["outcome"]
    assert (
        result["outcome"]
        == "Removed Hand Injury (1 of 2), Hand Injury (2 of 2) (50¢ paid)"
    )
    blocked = start(train, patient)
    assert "Mae was selected for Fit Bionics" in blocked["facts"]["post_cycle_warning"]
    submit(page(blocked["facts"]["cancel_href"]))
    undo = page(treatment["facts"]["undo_href"])
    assert "50¢" in undo["facts"]["undo_detail"]
    submit(undo)
    assert gang.recompute_credits() == before
    for row in [*hands, critical]:
        row.refresh_from_db()
        assert not row.archived
    # Undo releases participation. The injury still warrants its own warning.
    selected, result = participation()
    assert selected["hasAvailableAction"] and not result["usesActionOf"]
    assert result["state"] == "Undone" and result["participation"] == ["Selected Mae"]
    fresh = start(train, patient)["facts"]
    assert fresh["post_cycle_warning"] == "Mae is critically injured."
    assert fresh["submit_label"] == "Continue anyway"


def test_fit_bionics_restores_dependants_and_refuses_reused_injury_roll(
    bionics, player, client
):
    from n26.core.effect_removal import undo, undo_snapshot
    from n26.core.models import ActionRecord
    from n26.core.operations import Refusal, operation
    from n26.library.models import Counter

    gang, leader, _, patient, hands, _, action, start = bionics
    anchor = hands[0].chosen_for
    with operation(gang, actor=player) as op:
        roll = op.roll(anchor.slot, miniature=patient, rolled=51)
        injury = op.choose(anchor, hands[0].pickable, roll=roll)
        child = op.assign(
            Counter.objects.create(name="Treatment consequence"),
            miniature=patient,
            caused_by=injury,
        )
    choose = start(action, leader)
    response = client.post(
        choose["commandHref"], {**choose["values"], "selection": str(injury.pk)}
    )
    review = client.get(response.json()["nextUrl"], follow=True).context["action_props"]
    response = client.post(review["commandHref"], review["values"])
    assert response.status_code == 200
    record = ActionRecord.objects.get(action=action, fighter=leader)
    expected = undo_snapshot(record)
    assert expected["effects"] == [str(injury.pk), str(child.pk)]
    with operation(gang, actor=player) as op:
        reused = op.choose(anchor, hands[0].pickable, roll=roll)
        with pytest.raises(Refusal, match="changed"):
            undo_snapshot(record)
        op.remove(reused)
        undo(op, record, expected)
    child.refresh_from_db()
    assert not child.archived


def test_fit_bionics_selected_descendant_can_be_restored(bionics, player, client):
    from n26.core.effect_removal import undo_snapshot
    from n26.core.models import ActionRecord
    from n26.core.operations import operation

    gang, leader, _, patient, hands, _, action, start = bionics
    parent = hands[0]
    with operation(gang, actor=player) as op:
        child = op.assign(
            parent.pickable,
            miniature=patient,
            chosen_for=parent.chosen_for,
            chosen_for_slot=parent.chosen_for_slot,
            caused_by=parent,
        )
    choose = start(action, leader)
    response = client.post(
        choose["commandHref"],
        {**choose["values"], "selection": f"{parent.pk},{child.pk}"},
    )
    review = client.get(response.json()["nextUrl"], follow=True).context["action_props"]
    assert client.post(review["commandHref"], review["values"]).status_code == 200
    record = ActionRecord.objects.get(action=action)
    assert undo_snapshot(record)["effects"] == [str(parent.pk), str(child.pk)]


def test_fit_bionics_patient_choices_have_constant_query_count(
    bionics, player, django_assert_num_queries
):
    from n26.core.effect_removal import assignments, selection_choices
    from n26.core.models import ActionRecord
    from n26.core.operations import operation

    gang, leader, doc, _, hands, _, action, _ = bionics
    record = ActionRecord(gang=gang, fighter=doc, action=action)
    configured = action.outcomes.get().outcome.operation

    def choices():
        with django_assert_num_queries(2):
            return selection_choices(list(assignments(record, configured)), configured)[
                1
            ]

    assert len(choices()) == 3
    with operation(gang, actor=player) as op:
        anchor = op.assign(hands[0].chosen_for.slot, miniature=leader)
        for _ in range(4):
            op.choose(anchor, hands[0].pickable)
    assert len(choices()) == 7


def test_bionics_protects_parents_of_a_critical_pick(bionics, player):
    from n26.core.effect_removal import (
        EffectSelectionChanged,
        assignments,
        selection_choices,
        target,
    )
    from n26.core.models import ActionRecord
    from n26.core.operations import operation

    gang, _, doc, patient, hands, critical, action, _ = bionics
    parent = hands[0]
    with operation(gang, actor=player) as op:
        op.assign(
            critical.pickable,
            miniature=patient,
            chosen_for=parent.chosen_for,
            chosen_for_slot=parent.chosen_for_slot,
            caused_by=parent,
        )
    record = ActionRecord(gang=gang, fighter=doc, action=action)
    config = action.outcomes.get().outcome.operation
    choices = {
        row["key"]: row
        for row in selection_choices(list(assignments(record, config)), config)[1]
    }
    assert choices[str(parent.pk)]["disabled"]
    assert not choices[str(hands[1].pk)]["disabled"]
    with pytest.raises(EffectSelectionChanged):
        target(record, config, {"effects": [str(parent.pk)]})


@pytest.mark.parametrize(
    ("second_profile", "permanent"), [(False, False), (True, False), (False, True)]
)
def test_overcharge_selects_one_owned_profile_and_expires(
    ended_sequence,
    make_profile,
    player,
    owner,
    client,
    campaign,
    second_profile,
    permanent,
):
    from n26.core.action_records import undo_action
    from n26.core.models import ActionRecord
    from n26.core.operations import clone_gang, operation
    from n26.core.weapon_profile_actions import active_changes, roster, undo_snapshot
    from n26.library import authoring
    from n26.library.models import Action, StatlineType
    from n26.library.standard_content import STANDARD_CONTENT, WEAPON_STATLINE
    from n26.tests.sandbox.actions import hire

    gang, bearer, start = ended_sequence
    jack = hire(gang, make_profile("Ammo-jack"), "Patch")
    seed = STANDARD_CONTENT["overcharge"]
    seed.create()
    seed.create()
    assert seed.status() == "complete"
    action = Action.objects.get(name="Overcharge")
    config = action.outcomes.get().outcome.modify_weapon_profile
    if permanent:
        config.duration = "permanent"
        config.save()
    strength = config.modifiers.get(changes_stat__isnull=False).changes_stat.stat
    if permanent:
        strength.maximum = 4
        strength.save()
    authoring.modifier(
        "Unstable amplifier",
        authoring.targets_weapons(authoring.has_traits(config.excluded_trait)),
        authoring.ef_changes_stat(strength, "improve", 1),
        attach_to=bearer.membership.profile,
    )
    category = authoring.create_category(config.section, "Test guns")
    weapon = authoring.create_weapon(
        "Arc projector",
        category=category,
        statline_type=StatlineType.objects.get(name=WEAPON_STATLINE),
    )
    primary = authoring.add_weapon_profile(weapon, "")
    authoring.set_statline(primary, strength="3")
    if second_profile:
        extra = authoring.add_weapon_profile(weapon, "Focus")
        authoring.set_statline(extra, strength="4")
    with operation(gang, actor=player) as op:
        if permanent:
            op.assign(primary, miniature=bearer)
        else:
            op.give_weapon(bearer, weapon)
    if second_profile:
        # Adding another copy changes the choices, but every content type is
        # already present and the roster should still use the same queries.
        sample = ActionRecord(gang=gang, fighter=jack, action=action)
        config = type(config).objects.select_related("excluded_trait").get(pk=config.pk)
        with CaptureQueriesContext(connection) as one_copy:
            assert len(list(roster(sample, config))) == 2
        with operation(gang, actor=player) as op:
            op.give_weapon(bearer, weapon)
        with CaptureQueriesContext(connection) as two_copies:
            assert len(list(roster(sample, config))) == 4
        assert len(two_copies) == len(one_copy)
    page = start(action, jack)
    if second_profile:
        rows = page["facts"]["weaponProfiles"]
        assert len(rows) == 4
        assert len({row["weapon"] for row in rows}) == 2
        chosen = next(row for row in rows if row["profile"] == "Focus")
        response = client.post(
            page["commandHref"], {**page["values"], "selection": chosen["value"]}
        )
        assert response.status_code == 200, response.content
        page = client.get(response.json()["nextUrl"], follow=True).context[
            "action_props"
        ]
    assert page["facts"]["stage"] == "review"
    result = client.post(page["commandHref"], page["values"])
    assert result.status_code == 200, result.content
    assert client.post(page["commandHref"], page["values"]).json()["replayed"]
    record = ActionRecord.objects.get(action=action)
    target = record.review["target"]
    assert target["stat_changes"] == [
        {
            "label": "Strength",
            "value": "3 → 4" if permanent else "4 → 6" if second_profile else "3 → 5",
        }
    ]
    assert target["duration"] == ("Permanent" if permanent else "Through Cycle 2")
    receipt = client.get(result.json()["nextUrl"], follow=True).context["action_props"]
    assert any(line["value"] == "Unstable" for line in receipt["facts"]["receipt"])
    assert receipt["facts"]["weapon_bearer_href"].endswith(f"#model-{bearer.pk}")
    assert active_changes().filter(record=record).count() == 2
    rows = list(roster(record, config))
    assert {
        row["value"] for row, profile in rows if "Unstable" in profile.trait_names
    } == {target["value"]}
    assert all(
        bool(row["reason"]) == (row["weaponKey"] == target["weaponKey"])
        for row, _ in rows
    )
    if second_profile:
        advance(campaign, owner, cycles.load(campaign))
        assert not active_changes().filter(record=record).exists()
        assert all(not row["reason"] for row, _ in roster(record, config))
    if permanent:
        from n26.core.render import _weapon_changes, build_statline

        part = authoring.create_wargear("Cooling regulator")
        authoring.modifier(
            "Regulate output",
            authoring.targets_weapons(),
            authoring.ef_changes_stat(strength, "worsen", 1),
            attach_to=part,
        )
        with operation(gang, actor=player) as op:
            op.assign(part, miniature=bearer)
            cloned = op.clone_miniature(bearer)
        for row, profile in roster(record, config):
            if row["fighter"] in {cloned.name, bearer.name}:
                line = build_statline(
                    profile.node.assignable, changes_for=_weapon_changes(profile)
                )
                assert (
                    next(
                        cell.value
                        for cell in line.cells
                        if cell.full_name == "Strength"
                    )
                    == "3"
                )
        with operation(gang, actor=player) as op:
            op.move(Assignment.objects.get(pk=target["value"]), gang.stash)
    snapshot = clone_gang(gang, owner=player, actor=player, name="Roster snapshot")
    snapshot_changes = active_changes().filter(assignment__gang_root=snapshot)
    if permanent:
        assert (
            snapshot_changes.filter(assignment__stash_root=snapshot.stash).count() == 2
        )
        assert (
            snapshot_changes.filter(
                assignment__miniature_root__name=cloned.name
            ).count()
            == 2
        )
    else:
        assert not snapshot_changes.exists()
    if not second_profile and not permanent:
        from n26.core.deletion import destroy_campaign
        from n26.core.weapon_profile_actions import receipt_lines

        destroy_campaign(campaign)
        record.refresh_from_db()
        assert record.cycle_id is None
        assert receipt_lines(record, completed=True)[-1].value == "Expired"
        assert not record.profile_changes.exists()
    with operation(gang, actor=player) as op:
        undo_action(op, record, expected=undo_snapshot(record))
    assert not active_changes().filter(record=record).exists()
    record.refresh_from_db()
    assert record.state == ActionRecord.State.UNDONE
    assert record.review["target"] == target
    if permanent:
        copies = active_changes().filter(assignment__miniature_root=cloned)
        assert copies.filter(record__isnull=True).count() == 2
        assert snapshot_changes.filter(record__isnull=True).count() == 4
        assert any(
            row["fighter"] == cloned.name and row["reason"]
            for row, _ in roster(record, config)
        )
    if second_profile:
        # Recording against the original cycle after its successor has ended
        # produces a historical receipt, with no contribution to the live card.
        from n26.core.weapon_profile_actions import preview

        late = preview(record, config, record.terms)
        assert late["expired"]
        assert late["expires_with"] == target["expires_with"]
        state = cycles.load(campaign)
        cycles.replace_plan(
            campaign,
            actor=owner,
            steps=(),
            mode="fixed",
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        state = cycles.load(campaign)
        cycles.finish(
            campaign,
            actor=owner,
            expected_current=state.current_cycle_id,
            expected_revision=state.revision,
            request_key=uuid4(),
        )
        record.cycle_id = state.current_cycle_id
        last = preview(record, config, record.terms)
        assert last["expired"] and last["expires_with"] is None


@pytest.mark.parametrize("manual", [True, False])
@pytest.mark.parametrize("rolled,expected,warn", [(6, 6, False), (11, 3, True)])
def test_auguries_single_and_multiple_target_flow(
    ended_sequence,
    make_profile,
    player,
    client,
    monkeypatch,
    rolled,
    expected,
    warn,
    manual,
):
    from n26.core.models import ActionRecord, LedgerEvent
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.models import Action, Counter, Dice, StatlineType, Subtype
    from n26.library.standard_content import MODEL_STATLINE, STANDARD_CONTENT
    from n26.tests.sandbox.actions import hire

    gang, first, start = ended_sequence
    profile = make_profile("Shivver")
    STANDARD_CONTENT["auguries"].create()
    STANDARD_CONTENT["auguries"].create()
    assert STANDARD_CONTENT["auguries"].status() == "complete"
    profile.profile_type.statline_type = StatlineType.objects.get(name=MODEL_STATLINE)
    profile.profile_type.save()
    authoring.set_statline(profile, willpower="7")
    shivver = hire(gang, profile, "Serra")
    rank = Subtype.objects.get(name="Leader")
    xp = Counter.objects.get(name="XP")
    with operation(gang, actor=player) as op:
        op.assign(rank, miniature=first)
        held = first.assignments.filter(
            counter=xp, archived=False
        ).first() or op.assign(xp, miniature=first)
        op.tally(held, 4)
    action = Action.objects.get(name="Auguries")
    assert action.warn_selected_fighter_action is False
    if warn:
        # Authors can apply the same rule to a counter check, independent of treatment.
        authoring.revise(action, warn_selected_fighter_action=True)
    if rolled == 11:
        xp.annotation = "advancement"
        xp.save(update_fields=["annotation"])
        extra = hire(gang, make_profile("Other reader"), "Mara")
        with operation(gang, actor=player) as op:
            op.assign(rank, miniature=extra)
        selection = start(action, shivver)
        assert {row["label"] for row in selection["facts"]["modelChoices"]} == {
            "Rook",
            "Mara",
        }
        by_name = {
            row["label"]: row["details"] for row in selection["facts"]["modelChoices"]
        }
        assert by_name["Rook"] == ["XP (advancement) 4"]
        assert by_name["Mara"] == [
            "XP (advancement) 0"
            if extra.assignments.filter(counter=xp, archived=False).exists()
            else "XP (advancement) —"
        ]
        submitted = client.post(
            selection["commandHref"],
            {**selection["values"], "selection": str(first.pk)},
        )
        review = client.get(submitted.json()["nextUrl"], follow=True).context[
            "action_props"
        ]
    else:
        review = start(action, shivver)
    assert review["facts"]["stage"] == "review"
    assert "Serra" in review["facts"]["reviewChoice"]["title"]
    assert review["facts"]["submit_label"] == "Roll 2D6"
    assert "passed" not in review["facts"]["reviewChoice"]
    faces = [2, 4] if rolled == 6 else [5, 6]
    if manual:
        import json

        for invalid in ["[]", "[[7,1]]", "[[6]]", "[[true,4]]", "[[2,4],[6]]"]:
            bad = client.post(
                review["commandHref"], {**review["values"], "table_dice": invalid}
            )
            assert bad.status_code == 422
        review["values"]["table_dice"] = json.dumps([faces])
    rolls = iter([] if manual else faces)
    monkeypatch.setattr(Dice, "roll", lambda *args: next(rolls))
    response = client.post(review["commandHref"], review["values"])
    assert response.status_code == 200, response.content
    assert client.post(review["commandHref"], review["values"]).json()["replayed"]
    record = ActionRecord.objects.get(action=action)
    assert record.review.get("table_dice") == ([faces] if manual else None)
    assert record.review["target"].get("restricted_fighter") == (
        str(first.pk) if warn else None
    )
    assert record.review["model_result"]["after"] == expected
    assert record.ledger_events.filter(kind=LedgerEvent.Kind.ROLLED).count() == 1
    receipt = client.get(response.json()["nextUrl"], follow=True).context[
        "action_props"
    ]
    history = client.get(receipt["postCycleHref"]).context["props"]
    assert history["records"][0]["participation"] == [
        "Uses Rook’s action" if warn else "Selected Rook"
    ]
    selected = next(row for row in history["fighters"] if row["name"] == "Rook")
    assert history["records"][0]["usesActionOf"] == (selected["id"] if warn else "")
    choice = receipt["facts"]["reviewChoice"]
    assert choice["passed"] is (rolled <= 7)
    assert history["records"][0]["outcome"] == (
        "Passed (+2 XP)" if rolled <= 7 else "Failed (-1 XP)"
    )
    assert "Rook" in choice["details"][0]
    assert choice["rolls"][0]["faces"] == faces
    assert choice["rolls"][0]["total"] == rolled
    del record.review["model_result"]["faces"]
    record.save(update_fields=["review"])
    legacy = client.get(response.json()["nextUrl"], follow=True).context["action_props"]
    assert legacy["facts"]["reviewChoice"]["rolls"][0]["faces"] == []


@pytest.mark.parametrize(
    "critical,rolled,success", [(True, None, True), (False, 2, False), (False, 3, True)]
)
def test_tend_arthromite_resolves_the_creature_only(
    ended_sequence, make_profile, player, client, monkeypatch, critical, rolled, success
):
    from n26.core.models import ActionRecord, LedgerEvent
    from n26.core.operations import operation
    from n26.core.status import Status
    from n26.library.models import Action, Dice, Pickable, Slot
    from n26.library.standard_content import STANDARD_CONTENT
    from n26.tests.sandbox.actions import hire

    gang, unrelated, start = ended_sequence
    herder = hire(gang, make_profile("Arthromite Herder"), "Kora")
    creature = hire(gang, make_profile("Arthromite Duneskuttler"), "Skiff")
    recipe = STANDARD_CONTENT["tend-arthromite"]
    recipe.create()
    recipe.create()
    assert recipe.check() == (3, 6)
    action = Action.objects.get(name="Tend Arthromite")
    slot = Slot.objects.get(name="Lasting Injury")
    with operation(gang, actor=player) as op:
        anchor = op.assign(slot, miniature=creature)
        injury = op.choose(
            anchor, Pickable.objects.get(slot_type=slot.slot_type, name="Hand Injury")
        )
        if critical:
            marker = op.choose(
                anchor,
                Pickable.objects.get(slot_type=slot.slot_type, name="Critical Injury"),
            )
            op.set_status(creature, Status.CRITICAL)
        else:
            op.set_status(creature, Status.ACTIVE)

    def roll(*args):
        assert not critical, "automatic recovery must not roll"
        return rolled

    monkeypatch.setattr(Dice, "roll", roll)
    review = start(action, herder)
    assert review["facts"]["stage"] == "review"
    assert review["facts"]["submit_label"] == ("Confirm" if critical else "Roll D6")
    response = client.post(review["commandHref"], review["values"])
    assert response.status_code == 200, response.content
    assert client.post(review["commandHref"], review["values"]).json()["replayed"]
    receipt = client.get(response.json()["nextUrl"], follow=True).context[
        "action_props"
    ]
    assert "Skiff" in receipt["facts"]["reviewChoice"]["title"]
    assert [r["faces"] for r in receipt["facts"]["reviewChoice"]["rolls"]] == (
        [] if critical else [[rolled]]
    )
    record = ActionRecord.objects.get(action=action)
    assert record.review["model_result"] == {"roll": rolled, "success": success}
    assert record.ledger_events.filter(kind=LedgerEvent.Kind.ROLLED).count() == (
        0 if critical else 1
    )
    injury.refresh_from_db()
    assert injury.archived == (success and not critical)
    if critical:
        marker.refresh_from_db()
        assert marker.archived
    creature.refresh_from_db()
    assert creature.status == (Status.RECOVERY if success else Status.ACTIVE)
    unrelated.refresh_from_db()
    assert unrelated.status == Status.ACTIVE


@pytest.mark.parametrize(
    "plan,dice,units,actor_name,status,amount,injury",
    [
        ("decline", [], 0, "Rogue Doc", "dead", 0, None),
        ("treat", [1], 0, "Rogue Doc", "dead", 0, None),
        ("treat", [2, 3], 0, "Escher Chem Wytch", "recovery", 10, 53),
        ("treat", [3], 1, "Rogue Doc", "recovery", 30, None),
        ("treat", [4], 0, "Leader", "recovery", 30, None),
    ],
)
@pytest.mark.parametrize("manual", [False, True])
def test_medical_escort_confirmed_treatment(
    manual,
    ended_sequence,
    make_profile,
    player,
    client,
    monkeypatch,
    plan,
    dice,
    units,
    actor_name,
    status,
    amount,
    injury,
):
    from n26.core.models import ActionRecord, LedgerEvent
    from n26.core.operations import operation
    from n26.core.status import Status
    from n26.library.models import Action, Dice, Pickable, Slot, Subtype
    from n26.library.standard_content import STANDARD_CONTENT
    from n26.tests.sandbox.actions import hire

    gang, patient, start = ended_sequence
    escort = hire(gang, make_profile(actor_name), "Vale")
    STANDARD_CONTENT["medical-escort"].create()
    STANDARD_CONTENT["medical-escort"].create()
    slot = Slot.objects.get(name="Lasting Injury")
    with operation(gang, actor=player) as op:
        if actor_name == "Leader":
            op.assign(Subtype.objects.get(name="Leader"), miniature=escort)
        anchor = op.assign(slot, miniature=patient)
        marker = op.choose(
            anchor,
            Pickable.objects.get(slot_type=slot.slot_type, name="Critical Injury"),
        )
        op.set_status(patient, Status.CRITICAL)
    action = Action.objects.get(name="Medical Escort")
    balance = gang.recompute_credits()
    choose = start(action, escort)
    assert choose["facts"]["stage"] == "choose"
    assert choose["facts"]["modelChoices"] == [
        {
            "value": str(patient.pk),
            "label": patient.name,
            "profile": "Worker",
            "details": ["Critical Injury"],
        }
    ]
    response = client.post(
        choose["commandHref"],
        {
            **choose["values"],
            "selection": str(patient.pk),
            "plan": plan,
            "units": units,
            "kit": "keep",
        },
    )
    assert response.status_code == 200, response.content
    review = client.get(response.json()["nextUrl"], follow=True).context["action_props"]
    assert review["facts"]["stage"] == "review"
    assert (
        not ActionRecord.objects.get(action=action)
        .ledger_events.filter(kind=LedgerEvent.Kind.ROLLED)
        .exists()
    )
    assert ("diceEntry" in review["facts"]) == bool(dice)
    if manual and dice:
        import json

        if injury:
            invalid = client.post(
                review["commandHref"], {**review["values"], "table_dice": "[[2]]"}
            )
            assert invalid.status_code == 422
            marker.refresh_from_db()
            assert not marker.archived and gang.recompute_credits() == balance
        review["values"]["table_dice"] = json.dumps([[face] for face in dice])
    rolls = iter([] if manual else dice)
    monkeypatch.setattr(Dice, "roll", lambda *args, **kwargs: next(rolls))
    completed = client.post(review["commandHref"], review["values"])
    assert completed.status_code == 200, completed.content
    assert client.post(review["commandHref"], review["values"]).json()["replayed"]
    record = ActionRecord.objects.get(action=action)
    receipt = client.get(completed.json()["nextUrl"], follow=True).context[
        "action_props"
    ]
    assert [r["faces"] for r in receipt["facts"]["reviewChoice"]["rolls"]] == [
        [n] for n in dice
    ]
    if plan == "treat":
        for page in (review, receipt):
            lines = {
                line["label"]: line["value"] for line in page["facts"]["payments"][0]
            }
            if actor_name == "Leader":
                assert "Treatment" not in lines
                assert list(lines.values()).count("30¢") == 1
            else:
                assert lines["Treatment"] == "30¢"
            assert lines["This action"] == f"{amount}¢"
        assert review["facts"]["submit_label"] == (
            f"Pay {amount}¢ and roll D6" if amount else "Roll D6"
        )
        assert review["facts"]["reviewChoice"]["groups"][-1]["summary"] == "Recovery"
    else:
        assert review["facts"]["submit_label"] == "Confirm death"
        assert review["facts"]["payments"] == []
    assert record.review["model_result"]["injury_roll"] == injury
    assert gang.recompute_credits() == balance - amount
    patient.refresh_from_db()
    assert patient.status == status
    marker.refresh_from_db()
    assert marker.archived == (status == "recovery")
    assert record.ledger_events.filter(kind=LedgerEvent.Kind.ROLLED).count() == len(
        dice
    )
    if plan == "treat":
        assert (
            record.ledger_events.get(
                kind=LedgerEvent.Kind.ROLLED, dice=Dice.D6
            ).roll_modifier
            == units
        )
    receipt = client.get(completed.json()["nextUrl"], follow=True).context[
        "action_props"
    ]
    assert patient.name in receipt["facts"]["reviewChoice"]["title"]


def test_treatment_equipment_preview_loads_names_in_batches(
    ended_sequence, player, homebrew
):
    from types import SimpleNamespace

    from n26.core import equipment_disposal
    from n26.core.models import Miniature
    from n26.core.operations import operation
    from n26.library import authoring

    gang, fighter, _ = ended_sequence
    record = SimpleNamespace(gang_id=gang.pk)
    kit = [authoring.create_wargear(f"Filter {i}", pack=homebrew) for i in range(6)]

    def measure(additions):
        with operation(gang, actor=player) as op:
            for item in additions:
                op.assign(item, miniature=fighter)
        fresh = Miniature.objects.get(pk=fighter.pk)
        with CaptureQueriesContext(connection) as queries:
            report = equipment_disposal.preview(record, fresh)
        return report["names"], len(queries)

    small, first = measure(kit[:1])
    large, second = measure(kit[1:])
    assert small == [kit[0].name]
    assert large == [item.name for item in kit]
    assert second == first


@pytest.mark.parametrize(
    "kit,faces,status,injury",
    [
        ("stash", [1], "dead", None),
        ("lost", [1], "dead", None),
        ("keep", [1], "dead", None),
        ("stash", [2, 4], "recovery", 24),
        ("lost", [4], "recovery", None),
        ("stale", [], "critical", None),
    ],
)
def test_custom_treatment_keeps_equipment_together(
    ended_sequence,
    player,
    make_profile,
    homebrew,
    client,
    monkeypatch,
    kit,
    faces,
    status,
    injury,
):
    from n26.core.models import ActionRecord, LedgerEvent
    from n26.core.operations import operation
    from n26.core.status import Status
    from n26.library import authoring
    from n26.library.models import Dice
    from n26.tests.sandbox.actions import attach, give_weapon, hire

    gang, patient, start = ended_sequence
    escort = hire(gang, make_profile("Mechanic"), "Thorn")
    kind = authoring.create_slot_type("Damage", is_lasting_effect=True, pack=homebrew)
    table = authoring.create_picklist(
        "Repairs", kind, dice="d66", roll_selects="band", pack=homebrew
    )
    scar = authoring.create_pickable("Worn gears", kind, pack=homebrew)
    authoring.add_picklist_member(table, scar, roll_low=21, roll_high=26, pack=homebrew)
    slot = authoring.create_slot("Damage", kind, table, min_picks=0, pack=homebrew)
    care = authoring.medical_care(11, 9, 3, 2, slot, pack=homebrew)
    treatment = authoring.treat_model(
        patient.membership.profile.profile_type,
        kind,
        5,
        medical_care=care,
        pack=homebrew,
    )
    action = authoring.create_action(
        "Emergency repairs",
        "post_cycle",
        outcomes=[authoring.create_outcome("Refit", treatment, pack=homebrew)],
        requires_ended_cycle=True,
        pack=homebrew,
    )
    gun = give_weapon(patient, authoring.create_weapon("Hammer", pack=homebrew))
    sight = attach(gun, authoring.create_weapon_accessory("Lens", pack=homebrew))
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=escort)
        op.set_status(patient, Status.CRITICAL)
    balance = gang.recompute_credits()
    choose = start(action, escort)
    response = client.post(
        choose["commandHref"],
        {
            **choose["values"],
            "selection": str(patient.pk),
            "plan": "treat",
            "units": 1,
            "kit": "stash" if kit == "stale" else kit,
        },
    )
    assert response.status_code == 200, response.content
    review = client.get(response.json()["nextUrl"], follow=True).context["action_props"]
    assert choose["facts"]["medicalOptions"]["supplyPrice"] == 9
    assert review["facts"]["submit_label"] == "Pay 20¢ and roll D6"
    assert any(
        row["label"] == "+1 to the roll" and row["value"] == "9¢" and not row["sub"]
        for row in review["facts"]["payments"][0]
    )
    if kit == "lost":
        assert (
            "loses eligible equipment permanently"
            in review["facts"]["reviewChoice"]["description"]
        )
    assert [row["label"] for row in review["facts"]["reviewChoice"]["groups"]] == [
        "1–2",
        "3–4",
        "5+",
    ]
    rolls = iter(faces)
    monkeypatch.setattr(Dice, "roll", lambda dice: next(rolls))
    if kit == "stale":
        attach(gun, authoring.create_weapon_accessory("Guard", pack=homebrew))
    completed = client.post(review["commandHref"], review["values"])
    record = ActionRecord.objects.get(action=action)
    if kit == "stale":
        assert completed.status_code in (400, 409, 422)
        assert not record.ledger_events.filter(kind=LedgerEvent.Kind.ROLLED).exists()
        assert gang.recompute_credits() == balance
    else:
        assert completed.status_code == 200, completed.content
        assert client.post(review["commandHref"], review["values"]).json()["replayed"]
        assert gang.recompute_credits() == balance - 20
        assert record.review["model_result"]["injury_roll"] == injury
    patient.refresh_from_db()
    assert patient.status == status
    for part in (gun, sight):
        part.refresh_from_db()
        assert part.archived == (status == "dead" and kit == "lost")
        assert bool(part.stash_root_id) == (status == "dead" and kit == "stash")
    gang.refresh_from_db()
    assert_reconciled(gang)


def test_medical_escort_supplier_and_conflicting_bionics(
    bionics, player, client, make_profile, monkeypatch
):
    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.core.status import Status
    from n26.library.models import Action, Dice
    from n26.library.standard_content import STANDARD_CONTENT
    from n26.tests.sandbox.actions import hire

    gang, leader, doc, patient, hands, _, bionic, start = bionics
    dealer = hire(gang, make_profile("Chem Dealer"), "Nyx")
    STANDARD_CONTENT["medical-escort"].create()

    def submit(page, **values):
        res = client.post(page["commandHref"], {**page["values"], **values})
        assert res.status_code == 200, res.content
        return client.get(res.json()["nextUrl"], follow=True).context["action_props"]

    completed = submit(submit(start(bionic, doc), selection=str(hands[0].pk)))
    assert completed["facts"]["stage"] == "done"
    with operation(gang, actor=player) as op:
        op.set_status(patient, Status.CRITICAL)
    action = Action.objects.get(name="Medical Escort")
    choose = start(action, leader)
    assert choose["facts"]["medicalOptions"]["suppliers"] == [
        {"key": str(dealer.pk), "label": "Nyx"}
    ]
    review = submit(
        choose,
        selection=str(patient.pk),
        plan="treat",
        units="1",
        kit="stash",
        suppliers=str(dealer.pk),
    )
    assert "already received Fit Bionics" in review["facts"]["post_cycle_warning"]
    assert review["facts"]["submit_label"] == "Pay 50¢ and roll D6 anyway"
    assert (
        "eligible equipment goes to the stash"
        in review["facts"]["reviewChoice"]["description"]
    )
    before = gang.recompute_credits()
    monkeypatch.setattr(Dice, "roll", lambda *args, **kwargs: 4)
    submit(review)
    assert gang.recompute_credits() == before - 50
    from n26.core.medical_care import suppliers

    record = ActionRecord.objects.get(action=action)
    assert (
        suppliers(record, action.outcomes.get().outcome.treat_model.medical_care) == []
    )
    repeat = start(bionic, doc)
    if repeat["facts"]["stage"] == "choose":
        repeat = submit(repeat, selection=str(hands[1].pk))
    assert "already received Medical Escort" in repeat["facts"]["post_cycle_warning"]


def test_medical_escort_never_substitutes_death_on_stale_payment(
    ended_sequence, make_profile, player, client
):
    from n26.core.models import ActionRecord, LedgerEvent
    from n26.core.operations import operation
    from n26.core.status import Status
    from n26.library.models import Action, Subtype
    from n26.library.standard_content import STANDARD_CONTENT
    from n26.tests.sandbox.actions import hire

    gang, leader, start = ended_sequence
    patient = hire(gang, make_profile("Patient"), "Mara")
    STANDARD_CONTENT["medical-escort"].create()
    with operation(gang, actor=player) as op:
        op.assign(Subtype.objects.get(name="Leader"), miniature=leader)
        op.set_status(patient, Status.CRITICAL)
    action = Action.objects.get(name="Medical Escort")
    choose = start(action, leader)
    response = client.post(
        choose["commandHref"],
        {
            **choose["values"],
            "selection": str(patient.pk),
            "plan": "treat",
            "units": "0",
            "kit": "keep",
        },
    )
    review = client.get(response.json()["nextUrl"], follow=True).context["action_props"]
    with operation(gang, actor=player) as op:
        op.receive_credits(-gang.recompute_credits(), "Other purchases")
    response = client.post(review["commandHref"], review["values"])
    assert response.status_code in (409, 422)
    patient.refresh_from_db()
    assert patient.status == Status.CRITICAL
    record = ActionRecord.objects.get(action=action)
    assert record.state == ActionRecord.State.STARTED
    assert not record.ledger_events.filter(kind=LedgerEvent.Kind.ROLLED).exists()


@pytest.mark.parametrize("faces", [(2, 4), (5, 6)])
def test_death_rites_uses_authored_results_once(
    ended_sequence, make_profile, player, owner, client, monkeypatch, faces
):
    from n26.core.model_checks import characteristic, roster
    from n26.core.models import ActionRecord, Assignment, LedgerEvent
    from n26.core.operations import operation
    from n26.core.status import Status
    from n26.library import authoring, death_rites
    from n26.library.models import (
        Action,
        Dice,
        HasSubtypes,
        Pickable,
        Slot,
        Stat,
        StatlineType,
        Subtype,
    )
    from n26.library.standard_content import MODEL_STATLINE
    from n26.tests.sandbox.actions import hire

    gang, patient, start = ended_sequence
    destination = make_profile("Death-Maiden")
    actor_profile = make_profile("Chymist")
    death_rites.create()
    death_rites.create()
    action = Action.objects.get(name="Death Rites")
    config = action.outcomes.get().outcome.model_check
    actor_profile.profile_type.statline_type = StatlineType.objects.get(
        name=MODEL_STATLINE
    )
    actor_profile.profile_type.save()
    patient_profile = patient.membership.profile
    patient_profile.profile_type = actor_profile.profile_type
    destination.profile_type = actor_profile.profile_type
    authoring.set_statline(actor_profile, intelligence="7")
    authoring.set_statline(patient_profile, toughness="3")
    authoring.set_statline(destination, toughness="5")
    champion = Subtype.objects.get(name="Champion")
    authoring.add_built_in(destination, champion)
    loner = authoring.create_subtype("Loner")
    authoring.add_built_in(destination, loner)
    rule = authoring.create_rule("Poison Blood")
    authoring.add_built_in(destination, rule)
    actor = hire(gang, actor_profile, "Vesper")
    bundle_change = config.pass_result.effects.modifiers.get().changes_stat
    bundle_change.amount = 2
    bundle_change.save()
    gear = authoring.create_wargear("Patient’s respirator")
    filter_kit = authoring.create_wargear("Spare filters")
    case_rule = authoring.create_rule("Respirator supplies")
    authoring.add_built_in(case_rule, filter_kit)
    authoring.add_built_in(gear, case_rule)
    old_rule = authoring.create_rule("Old profile training")
    authoring.add_built_in(old_rule, gear)
    authoring.add_built_in(patient_profile, old_rule)
    option = authoring.create_default_set(
        "Optional respirator", members=[gear], price=5
    )
    authoring.offer_option(destination, "Optional kit", default_set=option)
    injury_slot = Slot.objects.get(name="Lasting Injury")
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=actor)
        op.assign(Subtype.objects.get(name="Leader"), miniature=patient)
        patient.membership.refresh_from_db()
        op.reconcile_defaults(patient.membership)
        kit = Assignment.objects.get(miniature_root=patient, wargear=gear)
        filters = Assignment.objects.get(miniature_root=patient, wargear=filter_kit)
        independent_rule = op.assign(old_rule, miniature=patient)
        anchor = op.assign(injury_slot, miniature=patient)
        injury = op.choose(
            anchor,
            Pickable.objects.get(name="Eye Injury", slot_type=injury_slot.slot_type),
        )
    choice = start(action, actor)
    assert choice["facts"]["stage"] == "choose"
    assert choice["facts"]["requireTargetSelection"]
    assert not choice["values"].get("selection")
    chosen = client.post(
        choice["commandHref"], {**choice["values"], "selection": str(patient.pk)}
    )
    review = client.get(chosen.json()["nextUrl"], follow=True).context["action_props"]
    assert review["facts"]["stage"] == "review"
    passed, failed = review["facts"]["reviewChoice"]["groups"]
    assert (passed["label"], failed["label"]) == ("Pass", "Fail")
    assert destination.name in passed["summary"]
    assert failed["summary"] == f"{patient.name} dies."
    assert "Toughness 3 → 5" in passed["summary"]
    to_stash = next(
        row["value"] for row in failed["rows"] if row["label"] == "Equipment to stash"
    )
    assert set(to_stash.split(", ")) == {gear.name, filter_kit.name}
    gang.refresh_from_db()
    before = gang.credits
    scope = config.pass_result.effects.modifiers.get().targets_miniature
    condition = HasSubtypes.objects.create(scope=scope)
    condition.subtypes.add(Subtype.objects.get(name="Leader"))
    refused = client.post(review["commandHref"], review["values"])
    assert refused.status_code in (400, 409, 422)
    gang.refresh_from_db()
    assert gang.credits == before
    from n26.core.fighter_check_results import branch

    conditional = branch(
        ActionRecord.objects.get(action=action), patient, config.pass_result
    )
    assert any(
        row["label"] == "Granted effect" and "Leader" in row["value"]
        for row in conditional["preview"]["rows"]
    )
    assert not any(
        row["label"] == "Toughness" for row in conditional["preview"]["rows"]
    )
    condition.delete()
    rolls = iter(faces)
    monkeypatch.setattr(Dice, "roll", lambda *args: next(rolls))
    response = client.post(review["commandHref"], review["values"])
    assert response.status_code == 200, response.content
    assert client.post(review["commandHref"], review["values"]).json()["replayed"]
    record = ActionRecord.objects.get(action=action)
    receipt = client.get(response.json()["nextUrl"], follow=True).context[
        "action_props"
    ]["facts"]["reviewChoice"]
    client.force_login(owner)
    arbitrator = client.get(response.json()["nextUrl"], follow=True)
    assert arbitrator.context["action_props"]["facts"]["reviewChoice"] == receipt
    assert receipt["rolls"][0]["faces"] == list(faces)
    assert record.ledger_events.filter(kind=LedgerEvent.Kind.ROLLED).count() == 1
    gang.refresh_from_db()
    assert gang.credits == before - 60
    patient.refresh_from_db()
    kit.refresh_from_db()
    injury.refresh_from_db()
    if sum(faces) <= 7:
        assert patient.membership.profile_id == destination.pk
        assert not kit.archived
        inherited = Assignment.objects.get(
            miniature_root=patient, rule=rule, archived=False
        )
        authoring.add_built_in(rule, gear)
        with operation(gang, actor=player) as op:
            assert not op.reconcile_defaults(inherited).created
        assert (
            Assignment.objects.filter(
                miniature_root=patient, rule=old_rule, archived=False
            )
            .get()
            .pk
            == independent_rule.pk
        )
        with operation(gang, actor=player) as op:
            op.rechoose(patient.membership, option=option)
        assert (
            Assignment.objects.filter(
                miniature_root=patient, wargear=gear, archived=False
            ).count()
            == 2
        )
        assert kit.miniature_root_id == patient.pk
        assert injury.archived
        assert set(
            Assignment.objects.filter(
                miniature_root=patient, archived=False, subtype__isnull=False
            ).values_list("subtype__name", flat=True)
        ) == {"Champion", "Loner"}
        assert Assignment.objects.filter(
            miniature_root=patient, archived=False, rule=rule
        ).exists()
        candidates, folds = roster(record, config)
        assert patient not in candidates
        assert (
            characteristic(
                folds[patient.pk], Stat.objects.get(field_name="toughness"), patient
            )
            == 5
        )
        assert "Toughness +2" in " ".join(receipt["details"])
        with operation(gang, actor=player) as op:
            op.remove(kit)
        filters.refresh_from_db()
        assert filters.archived
    else:
        assert patient.status == Status.DEAD and kit.stash_root_id == gang.stash.pk
        assert not injury.archived
        from n26.core.cycle_context import CycleContext

        # A matching injury must not let another roll resurrect a settled fighter,
        # even when the receipt only has the general selection fields.
        with operation(
            gang, actor=player, cycle_context=CycleContext.from_cycle(record.cycle)
        ) as op:
            op.choose(
                anchor,
                Pickable.objects.get(
                    name="Memorable Death", slot_type=injury_slot.slot_type
                ),
            )
        record.review["target"].pop("patient")
        record.save(update_fields=["review"])
        assert patient not in roster(record, config)[0]


def test_death_rites_requires_this_cycles_matching_injury(
    ended_sequence, make_profile, player, campaign
):
    from types import SimpleNamespace

    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from n26.core import fighter_check_results
    from n26.core.cycle_context import CycleContext
    from n26.core.model_checks import candidates
    from n26.core.models import LedgerEvent, Miniature
    from n26.core.operations import operation
    from n26.core.status import Status
    from n26.library import death_rites
    from n26.library.models import Action, Pickable, Slot, Subtype
    from n26.tests.sandbox.actions import hire

    gang, actor, _ = ended_sequence
    current, other = campaign.cycles.order_by("order")[:2]
    make_profile("Death-Maiden")
    death_rites.create()
    action = Action.objects.get(name=death_rites.NAME)
    config = action.outcomes.get().outcome.model_check
    record = SimpleNamespace(
        gang=gang, gang_id=gang.pk, fighter_id=actor.pk, cycle_id=current.pk
    )
    slot = Slot.objects.get(name="Lasting Injury")
    leader = Subtype.objects.get(name="Leader")

    def eligibility_queries():
        roster = Miniature.objects.filter(membership__gang=gang)
        with CaptureQueriesContext(connection) as captured:
            list(fighter_check_results.eligible(roster, record, config))
        return len(captured)

    before = eligibility_queries()
    for name, cycle, injury, status in [
        ("Fallen", current, "Memorable Death", None),
        ("Critical", current, "Critical Injury", None),
        ("Old death", other, "Memorable Death", None),
        ("Unrelated death", current, "Critical Injury", Status.DEAD),
        ("No injury", current, None, Status.DEAD),
    ]:
        person = hire(gang, actor.membership.profile, name)
        with operation(
            gang, actor=player, cycle_context=CycleContext.from_cycle(cycle)
        ) as op:
            op.assign(leader, miniature=person)
            if injury:
                pick = op.choose(
                    op.assign(slot, miniature=person),
                    Pickable.objects.get(name=injury, slot_type=slot.slot_type),
                )
            if status:
                op.set_status(person, status)
        if name == "Old death":
            with operation(
                gang, actor=player, cycle_context=CycleContext.from_cycle(current)
            ) as op:
                op.event(pick, LedgerEvent.Kind.AMENDED)
    allowed, _ = candidates(record, config)
    assert {fighter.name for fighter in allowed} == {"Critical", "Fallen"}
    assert eligibility_queries() == before


def test_record_only_action_warns_names_and_releases_cycle_use(
    ended_sequence, player, client, make_profile
):
    from n26.core.action_records import _has_access
    from n26.core.models import ActionRecord
    from n26.core.operations import operation
    from n26.library import authoring, ritual_focus
    from n26.library.models import Action
    from n26.tests.sandbox.actions import hire

    gang, first, start = ended_sequence
    second = hire(gang, make_profile("Volunteer"), "Mara")
    variant_type = authoring.create_slot_type("Variant")
    corrupted = authoring.create_pickable("Chaos Corrupted", variant_type)
    ritual_focus.create()
    action = Action.objects.get(name="Ritual Focus")
    assert not _has_access(first, action)
    slot = authoring.create_slot(
        "Variant",
        variant_type,
        authoring.create_picklist("Variants", variant_type, members=[corrupted]),
        assigned_to="gang",
        min_picks=0,
        max_picks=1,
    )
    with operation(gang, actor=player) as op:
        op.choose(op.assign(slot, gang=gang), corrupted)
    assert _has_access(first, action) and _has_access(second, action)
    authoring.revise(action, name="Stand watch")

    def confirm(page):
        response = client.post(page["commandHref"], page["values"])
        assert response.status_code == 200, response.content
        return client.get(response.json()["nextUrl"], follow=True).context[
            "action_props"
        ]

    page = start(action, first)
    assert page["facts"]["stage"] == "review"
    assert page["facts"]["submit_label"] == "Record Stand watch"
    assert page["facts"]["reviewChoice"]["title"] == action.outcomes.get().outcome.name
    receipt = confirm(page)
    assert client.post(page["commandHref"], page["values"]).json()["replayed"]
    record = ActionRecord.objects.get(action=action)
    assert record.state == ActionRecord.State.COMPLETED and record.cycle_id
    assert record.review["target"]["record_only"] and not record.payment_id
    second_page = start(action, second)
    assert first.name in second_page["facts"]["post_cycle_warning"]
    assert second_page["facts"]["submit_label"] == "Continue anyway"
    other_receipt = confirm(second_page)
    authoring.revise(action, name="Train")
    outcome = record.outcome
    original_name = outcome.name
    authored = outcome.record_action
    replacement = authoring.apply_changes(authoring.give_gang_credits(10))
    authoring.revise(
        outcome, name="Receive pay", record_action=None, apply_changes=replacement
    )
    rows = client.get(receipt["postCycleHref"]).context["props"]["records"]
    assert {(row["action"], row["outcome"]) for row in rows} == {
        ("Stand watch", original_name)
    }
    historical = client.get(rows[0]["href"]).context["action_props"]
    assert historical["title"] == "Stand watch"
    assert historical["facts"]["reviewChoice"]["title"] == original_name
    for result in (receipt, other_receipt):
        undo = client.get(result["facts"]["undo_href"]).context["action_props"]
        assert undo["facts"]["submit_label"] == "Undo Stand watch"
        assert (
            undo["facts"]["undo_detail"] == "History will show this action as undone."
        )
        assert client.post(undo["commandHref"], undo["values"]).status_code == 200
    assert not ActionRecord.objects.filter(
        action=action, state=ActionRecord.State.COMPLETED
    ).exists()
    authoring.revise(outcome, record_action=authored, apply_changes=None)
    retry = start(action, second)["facts"]
    assert not retry["post_cycle_warning"]
    assert retry["submit_label"] == "Record Train"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("manual", [False, True])
def test_pack_roll_applies_changes_in_order_once(
    ended_sequence, player, client, homebrew, monkeypatch, manual
):
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.models import Dice

    gang, fighter, start = ended_sequence
    counter = authoring.create_counter("Favours owed", pack=homebrew)
    changes = [
        (authoring.counter_change(counter, "set", 7, pack=homebrew), "", False),
        (authoring.give_gang_credits(19, pack=homebrew), "d3", False),
        (authoring.counter_change(counter, "subtract", 3, pack=homebrew), "", False),
    ]
    table = authoring.roll_for_result(
        "d6",
        [],
        [("Settled", [{"low": 1, "high": 6}], changes, "", None, [])],
        pack=homebrew,
    )
    action = authoring.create_action(
        "Settle accounts",
        "post_cycle",
        outcomes=[authoring.create_outcome("Payment", table, pack=homebrew)],
        requires_ended_cycle=True,
        pack=homebrew,
    )
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
        held = op.assign(counter, miniature=fighter)
        op.open_counter(held, 1)
    page = start(action)
    before = gang.recompute_credits()
    assert page["facts"]["reviewChoice"]["groups"][0]["items"] == [
        "Favours owed →7",
        "Gain D3+19¢",
        "Favours owed −3",
    ]
    if manual:
        assert page["facts"]["diceEntry"]["options"][0]["prompts"][0]["dice"] == "D3"
        for missing in ("[[6]]", "[[6],[4]]"):
            invalid = client.post(
                page["commandHref"], {**page["values"], "table_dice": missing}
            )
            assert invalid.status_code == 422
            held.refresh_from_db()
            assert held.counter_value.value == 1 and gang.recompute_credits() == before
        page["values"]["table_dice"] = "[[6],[2]]"
    rolls = iter([] if manual else [6, 2])
    monkeypatch.setattr(Dice, "roll", lambda dice: next(rolls))
    response = client.post(page["commandHref"], page["values"])
    assert response.status_code == 200, response.content
    receipt = client.get(response.json()["nextUrl"], follow=True).context[
        "action_props"
    ]["facts"]["reviewChoice"]
    assert receipt["details"] == [
        "Favours owed 1 → 7",
        "Stash +21¢",
        "Favours owed 7 → 4",
    ]
    assert client.post(page["commandHref"], page["values"]).json()["replayed"]
    held.refresh_from_db()
    assert held.counter_value.value == 4
    assert gang.recompute_credits() == before + 21
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("face", "earned"), [(1, 0), (3, 12)])
def test_roll_table_signed_review_and_replay(
    ended_sequence, player, client, monkeypatch, face, earned
):
    import json

    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.action_builder import create_from_draft
    from n26.library.models import Dice

    counter = authoring.create_counter("Salvage count")

    gang, fighter, start = ended_sequence
    action = create_from_draft(
        json.dumps(
            {
                "name": "Search",
                "timing": "post_cycle",
                "acquisitionPrice": "0",
                "useMode": "free",
                "requiresEndedCycle": True,
                "outcomes": [
                    {
                        "name": "Search the ruins",
                        "operation": "roll_for_result",
                        "table": {
                            "dice": "d6",
                            "modifiers": [{"label": "Carrying tools", "amount": 2}],
                            "results": [
                                {
                                    "name": "Empty",
                                    "bands": [
                                        {"kind": "natural", "value": 1},
                                        {"kind": "below", "value": 2},
                                    ],
                                },
                                {
                                    "name": "Salvage",
                                    "bands": [{"kind": "above", "value": 3}],
                                    "changes": [
                                        {"kind": "credits", "dice": "d6", "amount": 5},
                                        {
                                            "kind": "counter",
                                            "mode": "add",
                                            "amount": 3,
                                            "dice": "d3",
                                            "counter": str(counter.pk),
                                        },
                                    ],
                                },
                            ],
                        },
                    }
                ],
            }
        )
    )
    skill = authoring.create_skill("Salvager")
    authoring.modifier(
        "Skilled salvage",
        authoring.targets_model(),
        authoring.ef_action_credit_bonus(action, 3),
        attach_to=skill,
    )
    with operation(gang, actor=player) as op:
        op.assign(skill, miniature=fighter)
        op.assign(action, miniature=fighter)
        held = op.assign(counter, miniature=fighter)
        op.open_counter(held, 0)
    page = start(action)
    assert (
        page["facts"]["reviewChoice"]["groups"][0]["label"] == "Natural 1 / 2 or less"
    )
    before = gang.recompute_credits()
    assert "roll_modifiers" in page["fields"]
    assert "+3¢" in page["facts"]["reviewChoice"]["groups"][1]["items"][0]
    rolls = iter([face, 4, 2])
    monkeypatch.setattr(Dice, "roll", lambda dice: next(rolls))
    body = {**page["values"], "roll_modifiers": "0"}
    response = client.post(page["commandHref"], body)
    assert response.status_code == 200, response.content
    receipt = client.get(response.json()["nextUrl"], follow=True).context[
        "action_props"
    ]["facts"]["reviewChoice"]
    assert receipt["title"] == ("Salvage" if earned else "Empty")
    assert receipt["rolls"][0]["faces"] == [face]
    assert client.post(page["commandHref"], body).json()["replayed"]
    assert gang.recompute_credits() == before + earned
    held.refresh_from_db()
    assert held.counter_value.value == (5 if earned else 0)
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.parametrize(
    "choice,adjustment,reward,case",
    [
        ("North", 2, True, "one"),
        ("South", -2, False, "one"),
        ("South", -2, True, "several"),
        ("North", 0, True, "absent"),
        ("North", 2, True, "stale"),
        ("North", 2, True, "unavailable"),
        ("North", 2, True, "minimum"),
    ],
)
def test_cycle_roll_context(
    ended_sequence,
    player,
    client,
    make_profile,
    monkeypatch,
    choice,
    adjustment,
    reward,
    case,
):
    import json

    from n26.core.models import Assignment
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.action_builder import create_from_draft
    from n26.library.models import Dice
    from n26.tests.sandbox.actions import hire

    gang, first, start = ended_sequence
    helper = hire(gang, make_profile("Volunteer"), "Mara")
    counter = authoring.create_counter("Scout points")
    kind = authoring.create_slot_type("Direction")
    options = {
        name: authoring.create_pickable(name, kind) for name in ["North", "South"]
    }
    route = authoring.create_picklist("Route", kind, members=options.values())

    def create(name, spec):
        return create_from_draft(
            json.dumps(
                dict(
                    name=name,
                    timing="post_cycle",
                    requiresEndedCycle=True,
                    useMode="free",
                    acquisitionPrice="0",
                    outcomes=[dict(name=name, **spec)],
                )
            )
        )

    previous = create("Scout", {"operation": "record_action"})
    action = create(
        "Navigate",
        {
            "operation": "roll_for_result",
            "table": {
                "dice": "d6",
                "previous": str(previous.pk),
                "picklist": str(route.pk),
                "modifiers": [
                    {"label": "Known route", "source": "same", "amount": 2},
                    {"label": "New route", "source": "different", "amount": -2},
                ],
                "results": [
                    {
                        "name": "Lost",
                        "bands": [{"kind": "below", "value": 3}],
                        "gangEffect": "clear",
                    },
                    {
                        "name": "Arrival",
                        "bands": [{"kind": "above", "value": 4}],
                        "gangEffect": "set",
                        "changes": [
                            {
                                "kind": "counter",
                                "counter": str(counter.pk),
                                "amount": 3,
                                "mode": "add",
                                "recipient": "participant",
                                "dice": "d3",
                            }
                        ],
                    },
                ],
            },
        },
    )
    with operation(gang, actor=player) as op:
        op.assign(previous, miniature=helper)
        op.assign(action, miniature=first)
        if case != "absent":
            op.assign(options["North"], gang=gang)
        held = op.assign(counter, miniature=helper)
        op.open_counter(held, 0)

    def scout(fighter):
        page = start(previous, fighter)
        response = client.post(page["commandHref"], page["values"])
        assert response.status_code == 200
        return client.get(response.json()["nextUrl"], follow=True).context[
            "action_props"
        ]["facts"]

    if case != "absent":
        completed = scout(helper)
    if case == "several":
        extra = hire(gang, make_profile("Backup"), "Rune")
        with operation(gang, actor=player) as op:
            op.assign(previous, miniature=extra)
            op.open_counter(op.assign(counter, miniature=extra), 0)
        scout(extra)
        missing = hire(gang, make_profile("Reserve"), "Fern")
        with operation(gang, actor=player) as op:
            op.assign(previous, miniature=missing)
        scout(missing)
    page = start(action)
    review = page["facts"]["reviewChoice"]
    assert {"roll_modifiers", "roll_choice", "roll_participant"} <= set(page["fields"])
    assert [o["label"] for o in review["previous"]["options"]] == (
        [] if case == "absent" else ["Mara", "Rune"] if case == "several" else ["Mara"]
    )
    assert review["choice"]["current"] == (
        "" if case == "absent" else str(options["North"].pk)
    )
    rolls = iter([6 if reward else 3, 2])
    monkeypatch.setattr(Dice, "roll", lambda dice: next(rolls))
    body = {**page["values"], "roll_choice": str(options[choice].pk)}
    if case == "several":
        body["roll_participant"] = str(helper.pk)
    if case in {"unavailable", "minimum"}:
        if case == "minimum":
            authoring.revise(counter, minimum=1)
        else:
            authoring.revise(options["North"], staged=True)
        response = client.post(page["commandHref"], body)
        assert response.status_code in (400, 409, 422), response.content
        assert next(rolls) == 6
        return
    if case == "stale":
        undo = client.get(completed["undo_href"]).context["action_props"]
        assert client.post(undo["commandHref"], undo["values"]).status_code == 200
        response = client.post(page["commandHref"], body)
        assert response.status_code in (400, 409, 422), response.content
        assert next(rolls) == 6
        return
    response = client.post(page["commandHref"], body)
    assert response.status_code == 200, response.content
    receipt = client.get(response.json()["nextUrl"], follow=True).context[
        "action_props"
    ]["facts"]["reviewChoice"]
    history = client.get(page["postCycleHref"]).context["props"]
    assert history["records"][0]["participation"] == (
        [] if case == "absent" else [f"{previous.name}: Mara"]
    )
    if case == "absent":
        assert len(receipt["rolls"]) == 1
    assert receipt["rolls"][0]["modifier"] == adjustment
    assert client.post(page["commandHref"], body).json()["replayed"]
    held.refresh_from_db()
    assert held.counter_value.value == (5 if reward and case != "absent" else 0)
    assert list(
        Assignment.objects.filter(
            gang=gang, archived=False, pickable__slot_type=kind
        ).values_list("pickable__name", flat=True)
    ) == ([choice] if reward else [])
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.parametrize(
    "case",
    [
        "ungated",
        "missing",
        "ambiguous",
        "stale",
        "override",
        "matched",
        "fixed",
        "tamper",
        "invalid-status",
    ],
)
def test_roll_matches_another_gang_slot_without_changing_it(
    ended_sequence, player, client, homebrew, monkeypatch, case
):
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.models import Dice
    from n26.library.roll_tables import compile_table

    gang, fighter, start = ended_sequence
    route = authoring.create_slot_type("Trade route", pack=homebrew)
    destination = authoring.create_pickable("North", route, pack=homebrew)
    guild = authoring.create_pickable(
        "Caravan", authoring.create_slot_type("Guild", pack=homebrew), pack=homebrew
    )
    passes = authoring.create_slot_type("Pass", pack=homebrew)
    north = authoring.create_pickable("NORTH", passes, qualifier="Pass", pack=homebrew)
    south = authoring.create_pickable("South", passes, pack=homebrew)
    menu = authoring.create_picklist(
        "Travel pass", passes, members=[(north, "Northgate"), south], pack=homebrew
    )
    if case == "ambiguous":
        duplicate = authoring.create_pickable(
            "North", passes, qualifier="Spare", pack=homebrew
        )
        authoring.add_picklist_member(menu, duplicate, pack=homebrew)
    table = compile_table(
        {
            "dice": "d6",
            "picklist": str(menu.pk),
            "matchSlot": str(route.pk),
            "fixedMatch": case not in {"matched", "override"},
            "matchWhen": str(guild.pk),
            "modifiers": [
                {"label": "Familiar", "source": "same", "amount": 3},
                {"label": "Unfamiliar", "source": "different", "amount": -1},
            ],
            "results": [
                {"name": "Late", "bands": [{"kind": "below", "value": 2}]},
                {
                    "name": "Crossed",
                    "verdict": "success",
                    "gangEffect": "set",
                    "bands": [{"kind": "above", "value": 3}],
                },
            ],
        },
        lambda model, key, label: model.objects.get(pk=key),
        pack=homebrew,
    )
    action = authoring.create_action(
        "Set out",
        "post_cycle",
        pack=homebrew,
        requires_ended_cycle=True,
        outcomes=[authoring.create_outcome("Cross the gate", table, pack=homebrew)],
    )
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
        op.assign(south, gang=gang)
        if case != "ungated":
            op.assign(guild, gang=gang)
        if case != "missing":
            held = op.assign(destination, gang=gang)
    page = start(action)
    choice = page["facts"]["reviewChoice"]["choice"]
    assert choice["current"] == str(south.pk)
    if case in {"ungated", "missing", "ambiguous"}:
        assert not page["values"]["roll_choice"] and "matched" not in choice
        assert ("reminder" in choice) == (case != "ungated")
        return
    assert choice["matched"] == {"value": str(north.pk), "label": "North"}
    assert page["values"]["roll_choice"] == str(north.pk)
    body = page["values"]
    if case == "fixed":
        assert body["roll_status"] == "no"
    if case == "invalid-status":
        body["roll_status"] = "maybe"
    if case in {"override", "tamper"}:
        body["roll_choice"] = str(south.pk)
    if case == "stale":
        with operation(gang, actor=player) as op:
            op.remove(held)
    rolls = iter([5, 6])
    monkeypatch.setattr(Dice, "roll", lambda dice: next(rolls))
    result = client.post(page["commandHref"], body)
    if case in {"stale", "tamper", "invalid-status"}:
        assert result.status_code in (400, 409, 422)
        assert next(rolls) == 5
        return
    assert result.status_code == 200, result.content
    completed = client.get(result.json()["nextUrl"], follow=True).context[
        "action_props"
    ]["facts"]["reviewChoice"]
    assert completed["verdict"] == "success"
    assert completed["title"] == "Crossed"
    if case == "override":
        assert completed["rollContext"][:2] == [
            {"label": "Gang’s Trade route", "value": "North"},
            {"label": "Trade route for this roll", "value": "South"},
        ]
    assert completed["rolls"][0]["modifier"] == (
        3 if case == "override" else 0 if case == "fixed" else -1
    )
    assert completed["details"] == (
        ["Kept Travel pass (South)"]
        if case == "override"
        else ["Travel pass: South → Northgate"]
    )
    assert Assignment.objects.filter(pk=held.pk, archived=False).exists()
    assert list(
        Assignment.objects.filter(
            gang=gang, pickable__slot_type=passes, archived=False
        ).values_list("pickable_id", flat=True)
    ) == [south.pk if case == "override" else north.pk]


@pytest.mark.parametrize(
    "faces,result,linked,correct",
    [
        ([1, 1], "Unworthy", False, False),
        ([3, 4], "No answer", True, False),
        ([5, 4], "Heeded", True, False),
        ([1, 1], "Unworthy", True, True),
        ([3, 4], "Heeded", True, True),
        ([2, 2], "No answer", True, True),
    ],
)
def test_lead_ritual_uses_focus_and_does_not_change_dedication(
    ended_sequence,
    player,
    owner,
    client,
    make_profile,
    monkeypatch,
    faces,
    result,
    linked,
    correct,
):
    from n26.core.action_records import _has_access
    from n26.core.models import Miniature
    from n26.core.operations import operation
    from n26.library import authoring, lead_ritual, ritual_focus
    from n26.library.models import Action, Counter, Dice, ProfileType, Subtype
    from n26.tests.sandbox.actions import hire

    gang, leader, start = ended_sequence
    participant = hire(gang, make_profile("Volunteer"), "Rune")
    variant = authoring.create_pickable(
        "Chaos Corrupted", authoring.create_slot_type("Variant")
    )
    god = authoring.create_pickable(
        "Blood God", authoring.create_slot_type("Chaos God")
    )
    ritual_focus.create()
    cult, _ = ritual_focus._carriers()
    from n26.library.models import StatlineType
    from n26.library.standard_content import (
        MODEL_STATLINE,
        _create_model_characteristics,
    )

    _create_model_characteristics()
    fighter_type = ProfileType.objects.get(name="Fighter")
    authoring.revise(
        fighter_type, statline_type=StatlineType.objects.get(name=MODEL_STATLINE)
    )
    spawn = authoring.create_profile("Chaos Spawn", fighter_type, cult, price=130)
    lead_ritual.create()
    action = Action.objects.get(foundation_key=lead_ritual.KEY)
    focus = Action.objects.get(foundation_key=ritual_focus.KEY)
    table = action.outcomes.get().outcome.roll_for_result
    favour = table.gang_picklist.members.get(pickable__name="Blood God").pickable

    def slot(pick):
        return authoring.create_slot(
            pick.slot_type.name,
            pick.slot_type,
            authoring.create_picklist(
                pick.slot_type.name, pick.slot_type, members=[pick]
            ),
            assigned_to="gang",
            min_picks=0,
            max_picks=1,
        )

    with operation(gang, actor=player) as op:
        op.choose(op.assign(slot(variant), gang=gang), variant)
        dedication = op.choose(op.assign(slot(god), gang=gang), god)
        op.assign(Subtype.objects.get(name="Leader"), miniature=leader)
        held = op.assign(Counter.objects.get(name="XP"), miniature=participant)
        op.open_counter(held, 0)
        kit = op.assign(authoring.create_wargear("Kit"), miniature=participant, paid=5)
        if linked:
            pet = op.hire(
                make_profile("Companion"),
                "Ash",
                paid=0,
                caused_by=participant.membership,
            )
        if result == "Unworthy":
            op.assign(favour, gang=gang)
    assert _has_access(leader, action) and not _has_access(participant, action)
    page = start(focus, participant)
    response = client.post(page["commandHref"], page["values"])
    assert response.status_code == 200, response.content
    page = start(action)
    review = page["facts"]["reviewChoice"]
    assert review["choice"]["fixed"]
    assert page["values"]["roll_status"] == ("yes" if result == "Unworthy" else "no")
    if correct:
        page["values"]["roll_status"] = "no" if result == "Unworthy" else "yes"
    assert review["choice"]["slotLabel"] == "Chaos God"
    assert review["choice"]["label"] == "Chaos favour"
    assert (
        review["choice"]["matched"]["value"]
        == page["values"]["roll_choice"]
        == str(favour.pk)
    )
    assert review["choice"]["current"] == (
        str(favour.pk) if result == "Unworthy" else ""
    )
    assert "reminder" not in review["choice"]
    assert review["groups"][0]["replacement"] == "Chaos Spawn"
    before = gang.recompute_credits()
    if correct:
        import json

        extra = (
            [2, 1, 6, 3, 4, 5, 6]
            if result == "Unworthy"
            else [2]
            if result == "Heeded"
            else []
        )
        page["values"]["table_dice"] = json.dumps([faces, *[[n] for n in extra]])
    rolls = iter([] if correct else [*faces, 2, 1, 6, 3, 4, 5, 6])
    monkeypatch.setattr(Dice, "roll", lambda dice: next(rolls))
    body = page["values"]
    response = client.post(page["commandHref"], body)
    assert response.status_code == 200, response.content
    completed = client.get(response.json()["nextUrl"], follow=True).context[
        "action_props"
    ]
    receipt = completed["facts"]["reviewChoice"]
    assert receipt["title"] == result
    assert receipt.get("verdict") == {"Unworthy": "failure", "Heeded": "success"}.get(
        result
    )
    assert receipt["rollContext"][:2] == [
        {"label": "Ritual Focus", "value": "Rune"},
        {"label": "Chaos God for this roll", "value": "Blood God"},
    ]
    assert (
        receipt["details"][0]
        == {
            "Unworthy": "Lost Chaos favour (Blood God)",
            "Heeded": "Gained Chaos favour (Blood God)",
            "No answer": "No change to Chaos favour",
        }[result]
    )
    assert receipt["rolls"][0]["modifier"] == (2 if body["roll_status"] == "yes" else 0)
    assert receipt["rollContext"][2] == {
        "label": "Chaos favour for this roll",
        "value": body["roll_status"].title(),
    }
    history = client.get(completed["postCycleHref"]).context["props"]
    assert history["records"][0]["participation"] == [f"{focus.name}: Rune"]
    assert not history["records"][0]["usesActionOf"]
    assert client.post(page["commandHref"], body).json()["replayed"]
    assert gang.recompute_credits() == before
    assert Assignment.objects.filter(
        gang=gang, pickable=favour, archived=False
    ).exists() == (result == "Heeded")
    dedication.refresh_from_db()
    assert not dedication.archived
    participant.membership.refresh_from_db()
    assert participant.membership.archived == (result == "Unworthy" and not linked)
    if linked:
        pet.membership.refresh_from_db()
        assert not pet.membership.archived
    if result == "Unworthy" and linked:
        assert "replacementId" not in receipt and len(receipt["rolls"]) == 8
        assert receipt["description"] == "Replace Rune with Chaos Spawn manually."
        assert "Linked models" in receipt["details"][-1]
        kit.refresh_from_db()
        assert kit.miniature_root_id == participant.pk and not kit.archived
    elif result == "Unworthy":
        assert receipt["description"] == "Chaos Spawn replaced Rune."
        new = Miniature.objects.get(pk=receipt["replacementId"])
        assert new.membership.profile == spawn and new.rating == 130
        assert new.stat_overrides.count() == 7 and len(receipt["rolls"]) == 8
        assert (
            new.stat_overrides.get(
                statline_type_stat__stat__field_name="strength"
            ).value
            == "3"
        )
        kit.refresh_from_db()
        assert not kit.archived and kit.stash_root_id == gang.stash.pk
    else:
        assert receipt["description"] == ""
        held.refresh_from_db()
        assert held.counter_value.value == (5 if result == "Heeded" else 0)
    client.force_login(owner)
    assert (
        client.get(response.json()["nextUrl"], follow=True).context["action_props"][
            "facts"
        ]["reviewChoice"]
        == receipt
    )
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.parametrize("opponent", [False, True])
def test_custom_boon_keeps_personal_rewards_with_the_holder(
    ended_sequence, campaign, gang_type, owner, player, client, homebrew, opponent
):
    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.income import ensure_income_counter
    from n26.library.roll_tables import compile_boon
    from n26.tests.sandbox.actions import add_asset, assign_asset
    from n26.tests.sandbox.test_boon_choice_display import selectable
    from n26.tests.sandbox.test_holding_choices import choose_for

    gang, fighter, start = ended_sequence
    holder = gang
    if opponent:
        holder = found_gang("East quay", gang_type, owner=owner, budget=300)
        join_campaign(holder, campaign)
    kind = authoring.add_asset_type(campaign.campaign_type, "Outpost", "pooled")
    income = ensure_income_counter()
    if not Assignment.objects.filter(gang_root=holder, counter=income).exists():
        with operation(holder, actor=holder.owner) as op:
            op.assign(income, gang=holder)
    site = selectable(authoring.create_asset("Workshop", kind, income=21))
    authoring.modifier(
        "Extra income",
        authoring.targets_gang_alone(),
        authoring.ef_contributes_to_counter(income, 11),
        attach_to=site["asset"],
    )
    with campaign_operation(campaign, actor=owner) as op:
        op.add_assets(
            [site["asset"]], name="Old Foundry", income=37, request_key=uuid4()
        )
    holding = assign_asset(campaign.campaign_assets.get(name="Old Foundry"), holder)
    chosen = choose_for(holding, site["alternate"], site["slot"])
    if not opponent:
        assign_asset(add_asset(campaign, site["asset"], name="Market"), holder)
    table = compile_boon(
        {"boonType": str(kind.pk), "boonSource": "opponent" if opponent else "own"},
        lambda model, key, label: model.objects.get(pk=key),
        pack=homebrew,
    )
    action = authoring.create_action(
        "Collect outpost supplies",
        "post_cycle",
        outcomes=[authoring.create_outcome("Supplies", table, pack=homebrew)],
        requires_ended_cycle=True,
        pack=homebrew,
    )
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
    before = gang.recompute_credits()
    other_before = holder.recompute_credits()
    page = start(action)
    choices = page["facts"]["reviewChoice"]["boon"]["options"]
    assets = {item["name"]: item for option in choices for item in option["assets"]}
    message = site["alternate"].summary
    if opponent:
        assert message not in str(choices)
    else:
        assert assets["Market"]["credits"] == 32
        assert assets["Market"]["manual"] == []
    expected = 37 if opponent else 11
    assert assets["Old Foundry"]["credits"] == expected
    assert assets["Old Foundry"]["manual"] == ([] if opponent else [message])
    body = {**page["values"], "roll_boon": str(holder.pk if opponent else holding.pk)}
    if opponent:
        body["roll_override"] = str(holder.pk)
    response = client.post(page["commandHref"], body)
    assert response.status_code == 200, response.content
    assert client.post(page["commandHref"], body).json()["replayed"]
    facts = client.get(response.json()["nextUrl"], follow=True).context["action_props"][
        "facts"
    ]
    assert (message in facts["reviewChoice"]["details"]) == (not opponent)
    assert [
        line["value"] for line in facts["receipt"] if line["kind"] == "credits"
    ] == [f"+{expected}¢"]
    assert gang.recompute_credits() == before + expected
    if opponent:
        assert holder.recompute_credits() == other_before
    holding.refresh_from_db()
    chosen.refresh_from_db()
    assert holding.holder.gang_id == holder.pk and not chosen.archived
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.parametrize("case", ["own", "miss", "hit", "stale", "unrecorded", "empty"])
def test_asset_boon_receipt(
    ended_sequence, campaign, gang_type, owner, player, client, monkeypatch, case
):
    import json

    from n26.core.operations import operation
    from n26.library import authoring
    from n26.library.action_builder import create_from_draft
    from n26.library.models import Dice
    from n26.tests.sandbox.actions import add_asset, assign_asset, unassign_asset

    gang, fighter, start = ended_sequence
    kind = authoring.add_asset_type(campaign.campaign_type, "Route", "pooled")
    other = found_gang("The visitors", gang_type, owner=owner, budget=400)
    join_campaign(other, campaign)
    own = case == "own"
    if case not in {"unrecorded", "empty", "own"}:
        cycle = campaign.cycle_transitions.get(kind="advanced").previous_cycle
        with campaign_operation(campaign, actor=owner) as op:
            op.record_battle(
                date.today(),
                [gang, other],
                scenario="Showdown",
                cycle=s.SavedCycleRef(str(cycle.pk)),
            )
    asset = authoring.create_asset("River", kind, income=13)
    holdings = []
    if case != "empty":
        for name in ("North", "South"):
            holding = add_asset(campaign, asset, name=name)
            assign_asset(holding, gang if own else other)
            holdings.append(holding)
    action = create_from_draft(
        json.dumps(
            dict(
                name="Reap",
                timing="post_cycle",
                requiresEndedCycle=True,
                useMode="free",
                acquisitionPrice="0",
                outcomes=[
                    dict(
                        name="Income",
                        operation="collect_boon",
                        boonType=str(kind.pk),
                        boonSource="own" if own else "opponent",
                        boonDice="" if own else "d6",
                        threshold=5,
                    )
                ],
            )
        )
    )
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
    page = start(action)
    review = page["facts"]["reviewChoice"]
    choices = review["boon"]["options"]
    before = gang.recompute_credits()
    old = other.recompute_credits()
    rolls = iter([] if own else [4 if case == "miss" else 5])
    monkeypatch.setattr(Dice, "roll", lambda dice: next(rolls))
    monkeypatch.setattr("n26.core.asset_rewards.secrets.choice", lambda rows: rows[-1])
    if case == "empty":
        assert not choices
        body = {**page["values"], "roll_boon": str(other.pk)}
        assert client.post(page["commandHref"], body).status_code in (400, 409, 422)
        return
    assert len(choices) == (2 if own else 1)
    assert choices[-1]["assets"][-1]["credits"] == 13
    body = {**page["values"], "roll_boon": choices[-1]["value"]}
    if case == "stale":
        unassign_asset(holdings[-1])
        assign_asset(holdings[-1], other)
        assert client.post(page["commandHref"], body).status_code in (400, 409, 422)
        assert next(rolls) == 5
        return
    if case == "unrecorded":
        assert choices[0]["unrecorded"]
        assert client.post(page["commandHref"], body).status_code in (400, 409, 422)
        body["roll_override"] = str(other.pk)
    result = client.post(page["commandHref"], body)
    assert result.status_code == 200, result.content
    assert client.post(page["commandHref"], body).json()["replayed"]
    receipt = client.get(result.json()["nextUrl"], follow=True).context["action_props"][
        "facts"
    ]["reviewChoice"]
    assert len(receipt["rolls"]) == (0 if own else 1)
    assert ("South (River)" in receipt["details"]) == (case != "miss")
    assert gang.recompute_credits() == before + (0 if case == "miss" else 13)
    assert other.recompute_credits() == old
    for holding in holdings:
        holding.refresh_from_db()
        assert holding.holder.gang_id == (gang if own else other).pk
    for changed in (gang, other):
        changed.refresh_from_db()
        assert_reconciled(changed)

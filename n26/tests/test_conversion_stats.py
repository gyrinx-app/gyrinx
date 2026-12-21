"""Converted characteristics survive owner edits and subsequent profile changes."""

from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from gyrinx.maintenance.models import Backfill
from n26.core import conversion_repair, fighter_check_results
from n26.core.forms import statline_override_form_for
from n26.core.model_checks import characteristic, computed_roster
from n26.core.models import ActionRecord, LedgerEvent, ProfileRole
from n26.core.operations import operation
from n26.core.render import card_to_model_card
from n26.library import authoring
from n26.library.models import Action, FighterCheckResult
from n26.tests.sandbox.actions import found_gang, hire

pytestmark = pytest.mark.django_db


@pytest.fixture
def conversion(gang_type, make_profile, make_statline, other_pack):
    user = User.objects.create_superuser("operator", "operator@example.com", "password")
    gang = found_gang("Ash Veil", gang_type, owner=user)
    original = make_profile("Scout", pack=other_pack)
    destination = make_profile("Guard", pack=other_pack)
    make_statline(original, toughness=3, movement=5)
    make_statline(destination, toughness=4, movement=6)
    action = authoring.create_action(
        "Promote", Action.Timing.POST_CYCLE, pack=other_pack
    )
    fighter = hire(gang, original, "Sera")
    record = ActionRecord.objects.create(
        gang=gang, fighter=fighter, action=action, request_key=uuid4()
    )
    result = FighterCheckResult.objects.create(profile=destination, pack=other_pack)
    return fighter, record, result


def convert(fighter, record, result):
    with operation(record.gang) as op:
        plan = fighter_check_results.branch(record, fighter, result)
        fighter_check_results.apply(
            op, record, result, {"subject": str(fighter.pk)}, plan
        )
    fighter.refresh_from_db()


def check_base(fighter, expected):
    fold = computed_roster(fighter.membership.gang)[fighter.pk]
    stat = fighter.membership.profile.statline.stats.get(
        statline_type_stat__stat__field_name="toughness"
    ).statline_type_stat.stat
    assert characteristic(fold, stat, fighter) == expected
    card = card_to_model_card(
        fold.card, fold, name=fighter.name, stat_overrides=fold.card.stat_overrides
    )
    t = next(cell for cell in card.statline.cells if cell.short_name == "T")
    assert t.value == str(expected)
    assert (
        bool(t.modified_by)
        == fighter.stat_overrides.filter(statline_type_stat__stat=stat).exists()
    )


def edit(fighter, value):
    form = statline_override_form_for(fighter.membership.profile).opened_on(
        fighter, {"statline-toughness": value}
    )
    assert form.is_valid(), form.errors
    with operation(fighter.membership.gang) as op:
        op.set_stats(fighter, form.changes())


@pytest.mark.parametrize("before", ["", "3", "6"])
def test_edit_and_clear_after_conversion(conversion, before):
    fighter, record, result = conversion
    edit(fighter, before)
    convert(fighter, record, result)
    check_base(fighter, int(before or 3))
    form = statline_override_form_for(result.profile).opened_on(fighter)
    t = next(c for c in form.cells() if c.short_name == "T")
    assert (t.value, t.placeholder) == (before, "3")
    edit(fighter, "5")
    check_base(fighter, 5)
    edit(fighter, "")
    check_base(fighter, 3)
    assert LedgerEvent.objects.filter(
        miniature=fighter,
        kind=LedgerEvent.Kind.STAT_CLEARED,
        note__contains="3 prints again",
    ).exists()


def test_cloning_and_converting_again_preserve_the_original_base(
    conversion, make_profile, make_statline
):
    fighter, record, result = conversion
    convert(fighter, record, result)
    with operation(record.gang) as op:
        clone = op.clone_miniature(fighter)
    check_base(clone, 3)
    next_profile = make_profile("Veteran", pack=result.pack)
    make_statline(next_profile, toughness=7)
    result.profile = next_profile
    convert(clone, record, result)
    check_base(clone, 3)


@pytest.mark.parametrize("reentered", [False, True])
def test_legacy_repair_uses_the_saved_base_and_preserves_player_edits(
    conversion, client, task_queue, reentered
):
    fighter, record, result = conversion
    gang = record.gang
    old = fighter.membership.profile
    plan = fighter_check_results.branch(record, fighter, result)
    with operation(gang) as op:
        ProfileRole.objects.update_or_create(
            assignment=fighter.membership, defaults={"converted_from": old}
        )
        fighter.membership.profile = result.profile
        fighter.membership.save()
        op.set_stats(
            fighter,
            [
                (
                    cell,
                    plan["old_values"][str(cell.pk)],
                    f"Promote · keep {cell.full_name}",
                )
                for cell in old.statline_type.stats.all()
                if str(cell.pk) in plan["old_values"]
            ],
        )
        record.state = ActionRecord.State.COMPLETED
        record.completed_event = op.event(
            fighter, LedgerEvent.Kind.ACTION_USE_COMPLETED, action_record=record
        )
        record.save()
    assert conversion_repair.find().problems
    record.review = {
        "target": {
            "subject": str(fighter.pk),
            "branches": {"fail" if reentered else "pass": plan},
        },
        "model_result": {"passed": not reentered},
    }
    record.save()
    fighter.refresh_from_db()
    toughness = old.statline_type.stats.get(stat__field_name="toughness")
    with operation(gang) as op:
        op.set_stats(fighter, [(toughness, "", "T cleared")])
    client.force_login(gang.owner)
    url = reverse("admin:maintenance_n26_preserve_conversion_stats")
    assert "1 automatic override" in client.get(url).content.decode()
    assert fighter.stat_overrides.count() == 1
    with task_queue.capture():
        assert client.post(url).status_code == 302
    if reentered:
        movement = old.statline_type.stats.get(stat__field_name="movement")
        with operation(gang) as op:
            op.set_stats(fighter, [(movement, '5"', "Player edit")])
    task_queue.deliver_all()
    task_queue.redeliver_last()
    assert Backfill.objects.get().status == Backfill.Status.DONE
    assert fighter.stat_overrides.count() == int(reentered)
    assert conversion_repair.find().nothing_here
    check_base(fighter, 3)

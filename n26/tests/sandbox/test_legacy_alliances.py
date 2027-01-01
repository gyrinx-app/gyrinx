"""Operators can review free picks without charging a gang or guessing its appointment."""

import json
from io import StringIO

import pytest
from django.apps import apps
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext

from n26.core import alliances
from n26.core.models import AllianceAgreement, GroupIntake, LedgerEvent
from n26.core.reconcile import assert_reconciled
from n26.library import asset_actions
from n26.library import authoring as a
from n26.library.alliance_slot import HOUSE
from n26.library.core_campaign import seed_core_campaign
from n26.library.models import Pickable, Slot
from n26.tests.sandbox.actions import (
    add_asset,
    assign,
    assign_asset,
    choose,
    found_campaign,
    found_gang,
    join_campaign,
    remove,
    unassign_asset,
)
from n26.tests.sandbox.test_alliance_agreement import build_alliance, request_for

pytestmark = pytest.mark.django_db


def review(*args):
    out = StringIO()
    call_command("review_legacy_alliances", *args, stdout=out)
    return json.loads(out.getvalue())["picks"]


def test_free_imperial_picks_keep_their_ledger_and_ownership_evidence(gang_type, owner):
    seed_core_campaign(apps)
    asset_actions.create()
    territory = asset_actions._territory()
    campaign = found_campaign("Sunrise", territory.campaign_type, owner=owner)
    gang = found_gang("The Watch", gang_type, owner=owner, budget=500)
    membership = join_campaign(gang, campaign)
    slot = Slot.objects.get(name=asset_actions.ALLIANCE)
    house = Pickable.objects.get(name=HOUSE)
    pick = choose(membership.type_carrier, house, slot=slot)
    a.revise(house, name="Court")
    mine = a.create_asset("Mine", territory)
    first = add_asset(campaign, mine)
    assign_asset(first, gang)
    with CaptureQueriesContext(connection) as small:
        (original,) = review()
    assert original["ally"] == "Court"
    assert original["paid"] == original["rating_contribution"] == 0
    assert original["ledger_entry_id"] == str(pick.ledger_entry.pk)
    assert original["campaign_id"] == str(campaign.pk)
    assert original["membership_id"] == str(membership.pk)
    assert original["group_intake_id"] is None
    unassign_asset(first)
    assign_asset(first, gang)
    first.refresh_from_db()
    assert (
        original["current_holdings"][0]["ownership_revision"] < first.ownership_revision
    )
    second = add_asset(campaign, mine)
    assign_asset(second, gang)
    duplicate = choose(membership.type_carrier, house, slot=slot)
    other = found_gang("Patrol", gang_type, owner=owner, budget=500)
    join_campaign(other, campaign)
    paid = assign(house, gang=other, paid=80, rating=90)
    before = LedgerEvent.objects.count()
    with CaptureQueriesContext(connection) as many:
        entries = review()
    assert len(many) == len(small)
    assert len(entries) == 3
    scoped = review("--gang", str(gang.pk))
    assert {entry["id"] for entry in scoped} == {str(pick.pk), str(duplicate.pk)}
    for entry in scoped:
        assert entry["picks_for_gang"] == 2
        assert {item["id"] for item in entry["current_holdings"]} == {
            str(first.pk),
            str(second.pk),
        }
        assert "appointment" not in entry
    (separate,) = review("--gang", str(other.pk))
    assert separate["id"] == str(paid.pk)
    assert separate["current_holdings"] == []
    assert (separate["paid"], separate["rating_contribution"]) == (80, 90)
    assert LedgerEvent.objects.count() == before
    assert not GroupIntake.objects.exists()
    assert not AllianceAgreement.objects.exists()
    remove(duplicate)
    (remaining,) = review("--gang", str(gang.pk))
    assert remaining["id"] == str(pick.pk)
    assert remaining["picks_for_gang"] == 1
    for team in (gang, other):
        team.refresh_from_db()
        assert_reconciled(team)


def test_an_agreement_and_its_delegation_are_outside_the_review(
    gang_type, owner, person_type, campaign_type
):
    deal = build_alliance(owner, gang_type, person_type, campaign_type)
    alliances.submit(deal.gang, owner, **request_for(deal, "form_and_hire"))
    assert review() == []
    assert GroupIntake.objects.count() == 1
    deal.gang.refresh_from_db()
    assert_reconciled(deal.gang)

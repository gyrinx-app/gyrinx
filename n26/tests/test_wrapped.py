from uuid import uuid4

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from n26.core.models import Activity, Battle, CampaignRoll
from n26.core.operations import clone_gang, operation
from n26.core.status import Status
from n26.library.models import Weapon
from n26.tests.sandbox.actions import found_campaign, found_gang, hire, join_campaign
from n26.wrapped import observations

pytestmark = pytest.mark.django_db


def test_roster_purchases_and_corrected_deaths(
    owner, gang_type, make_profile, default_pack
):
    gang = found_gang("Night", gang_type, owner=owner)
    fighter = hire(gang, make_profile("Leader"), "Tin", owner=owner)
    gun = Weapon.objects.create(name="Plasma gun", pack=default_pack)
    with operation(gang, actor=owner) as op:
        op.visit_trading_post(brought=10)
        visit = Activity.objects.get(gang=gang, kind=Activity.Kind.TRADING_POST_VISIT)
        op.buy(fighter, thing=gun, paid=125)
        op.close_activity(visit)
        op.set_status(fighter, Status.DEAD)
    today = timezone.localdate()
    data = observations(owner, today)
    assert data.fallen == ["Tin"]
    assert {c.art: c.headline for c in data.stories} == {
        "purchase": "Plasma gun",
        "post": "1 visit",
    }
    with operation(gang, actor=owner) as op:
        op.set_status(fighter, Status.ACTIVE)
    clone_gang(gang, name="Copy", owner=owner, actor=owner)
    data = observations(owner, today)
    assert data.fallen == []
    assert data.recruits == 1
    assert [(h.profile, h.name) for h in data.hires] == [("Leader", "Tin")]
    assert data.weapons == {"Plasma gun": 1}
    assert len(data.rosters) == 1


def test_battles_and_generated_rolls(
    owner, gang_type, campaign_type, django_user_model
):
    today = timezone.localdate()
    rival = django_user_model.objects.create_user(username="opponent")
    campaign = found_campaign("Ash", campaign_type, owner=owner)
    for actor, source, count in [
        (owner, "generated", 2),
        (rival, "generated", 3),
        (owner, "manual", 4),
    ]:
        CampaignRoll.objects.create(
            actor=actor,
            campaign=campaign,
            source=source,
            dice="d6",
            count=count,
            rolled=6 * count,
            request_key=uuid4(),
        )
    assert observations(owner, today).stories[0].headline == "12 on 2D6"
    gang = found_gang("Us", gang_type, owner=owner)
    other = found_gang("Them", gang_type, owner=rival)
    join_campaign(gang, campaign)
    join_campaign(other, campaign)

    def play():
        battle = Battle.objects.create(
            campaign=campaign, date=today, result=Battle.Result.DRAW
        )
        battle.gangs.add(gang, other)

    play()
    with CaptureQueriesContext(connection) as one:
        assert observations(owner, today).battles == 1
    for _ in range(4):
        play()
    with CaptureQueriesContext(connection) as many:
        data = observations(owner, today)
    assert len(many) == len(one)
    assert data.battles == 5
    assert data.campaigns == 1
    assert list(data.meetings.values()) == [[(today, "draw")] * 5]

"""The gang keeps departed models' cards without offering them for play."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.core.models import PrintConfig
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.flags import DEPARTURES
from n26.tests.sandbox.actions import create_weapon, found_gang, give_weapon, hire

pytestmark = pytest.mark.django_db


@pytest.fixture
def watch(default_pack, owner, gang_type, make_profile):
    FeatureFlag.objects.create(slug=DEPARTURES, availability=Availability.EVERYONE)
    gang = found_gang("Harbour watch", gang_type, owner=owner, budget=500)
    guard = make_profile("Guard")
    keeper = hire(gang, guard, "Rook", paid=30)
    visitor = hire(gang, guard, "Vale", paid=20)
    rifle = give_weapon(visitor, create_weapon("Harbour rifle"), paid=15)
    return gang, keeper, visitor, rifle


def test_removing_a_temporary_source_keeps_its_departed_member_and_kit(watch):
    from n26.library.authoring import create_rule

    gang, keeper, _, _ = watch
    with operation(gang, actor=gang.owner) as op:
        source = op.assign(create_rule("Escort"), gang=gang)
        visitor = op.hire(keeper.membership.profile, "Ash", paid=0, caused_by=source)
        kit = op.buy(visitor, thing=create_weapon("Ash’s pistol"), paid=5)
        op.set_status(visitor, Status.LEFT)
    with operation(gang, actor=gang.owner) as op:
        op.remove(source)
    source.refresh_from_db()
    visitor.membership.refresh_from_db()
    kit.refresh_from_db()
    assert source.archived
    assert not visitor.membership.archived and not kit.archived
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.parametrize("owner_view", [True, False])
def test_the_departed_card_is_read_only_and_separate_from_the_dead(
    client, watch, owner_view
):
    gang, keeper, visitor, rifle = watch
    with operation(gang, actor=gang.owner) as op:
        op.set_status(keeper, Status.DEAD)
        op.set_status(visitor, Status.LEFT)
    if owner_view:
        client.force_login(gang.owner)
    page = client.get(reverse("n26-gang-sheet-data", args=[gang.pk])).json()
    dead, departed = page["members"]
    assert dead["card"]["stored"]["status"] == Status.DEAD
    assert bool(dead["editHref"]) == owner_view
    assert not departed["editHref"] and not departed["equipHref"]
    assert not departed["menu"] and not departed["actions"]
    card = departed["card"]
    assert card["name"] == visitor.name
    assert card["stored"]["statusLabel"] == "Left gang"
    assert not card["stored"]["statusHref"] and not card["stored"]["modelCardsHref"]
    assert card["weapons"][0]["name"] == rifle.weapon.name
    assert card["rating"] == page["figures"]["roster"]["rating"] == 0
    assert page["figures"]["roster"]["count"] == 0
    assert page["credits"] == 435
    assert not page["stash"]
    assert_reconciled(gang)


def test_a_saved_print_and_a_stale_selection_do_not_reinstate_a_departed_model(
    client, watch
):
    gang, keeper, visitor, rifle = watch
    client.force_login(gang.owner)
    setup = PrintConfig.objects.create(gang=gang, name="Patrol")
    setup.miniatures.set([keeper, visitor])
    setup.assignments.set([rifle])
    with operation(gang, actor=gang.owner) as op:
        op.set_status(visitor, Status.LEFT)
    setup_url = reverse("n26-print-setup", args=[gang.pk])
    page = client.get(setup_url, HTTP_ACCEPT="application/json").json()
    assert [model["name"] for model in page["models"]] == [keeper.name]
    assert page["saved"][0]["count"] == 1
    for url in [page["printHref"], page["saved"][0]["printHref"]]:
        printed = client.get(url)
        assert [item["card"].name for item in printed.context["rows"]] == [keeper.name]
    stale = client.post(
        setup_url,
        {
            "intent": "save",
            "name": "Watch",
            "orientation": "portrait",
            "revision": "",
            "scratch_revision": "",
            "picker": "1",
            "fighters": [str(visitor.pk)],
        },
        HTTP_ACCEPT="application/json",
    )
    assert stale.status_code == 409
    assert setup.miniatures.count() == 2
    assert_reconciled(gang)


def test_more_departed_cards_do_not_add_queries_to_the_gang_sheet(client, watch):
    gang, keeper, visitor, rifle = watch
    client.force_login(gang.owner)
    sheet = reverse("n26-gang-sheet-data", args=[gang.pk])

    def reads(expected):
        with CaptureQueriesContext(connection) as queries:
            page = client.get(sheet).json()
        assert len(page["members"]) == expected
        assert page["figures"]["roster"]["count"] == 1
        return len(queries)

    with operation(gang, actor=gang.owner) as op:
        op.set_status(visitor, Status.LEFT)
    reads(2)
    one = reads(2)
    for i in range(5):
        extra = hire(gang, keeper.membership.profile, f"Visitor {i}", paid=20)
        give_weapon(extra, rifle.weapon, paid=15)
        with operation(gang, actor=gang.owner) as op:
            op.set_status(extra, Status.LEFT)
    assert reads(7) <= one
    assert_reconciled(gang)

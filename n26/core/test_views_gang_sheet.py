"""The gang sheet: the design system's view over real rows.

Everything the page draws comes from ``render_gang``, which has its own
tests — these are about the wiring: who may see a gang, what a bad URL
does, and that the dashboard's rows actually reach it.
"""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.models import Gang
from n26.core.operations import operation
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def tester(db):
    """The signed-in person these tests look at the app as."""
    return User.objects.create_user("player")


@pytest.fixture
def gang(gang_type, tester):
    return Gang.objects.create(
        name="The Ashen Choir",
        owner=tester,
        gang_type=gang_type,
        starting_credits=1000,
        credits=340,
    )


def test_draws_the_gang(client, tester, gang):
    client.force_login(tester)
    response = client.get(reverse("n26-gang", args=[gang.pk]))
    assert response.status_code == 200
    body = response.content.decode()
    assert gang.name in body
    assert str(gang.gang_type) in body


@pytest.mark.parametrize("query", ["", "?sell=nonsense"])
def test_the_sheet_builds_the_gang_card_once(client, tester, gang, monkeypatch, query):
    from n26.core import card

    built = []
    build_gang_card = card.build_gang_card

    def counted(*args, **kwargs):
        built.append(None)
        return build_gang_card(*args, **kwargs)

    monkeypatch.setattr(card, "build_gang_card", counted)
    client.force_login(tester)

    assert client.get(reverse("n26-gang", args=[gang.pk]) + query).status_code == 200
    assert len(built) == 1


def test_the_figures_carry_the_roster_count_and_its_breakdown(
    client, tester, gang, make_profile, make_statline
):
    """Count both fighters under one profile and keep each model's rating."""
    profile = make_profile("Ganger", price=55)
    make_statline(profile)
    with operation(gang, actor=tester) as op:
        op.hire(profile, "Vex")
        op.hire(profile, "Sull")

    client.force_login(tester)
    response = client.get(reverse("n26-gang", args=[gang.pk]))
    roster = island_props(response, "gang-sheet")["figures"]["roster"]
    assert roster["count"] == 2
    assert roster["rating"] == 110
    assert [(group["profile"], group["count"]) for group in roster["groups"]] == [
        ("Ganger", 2)
    ]
    assert {model["name"]: model["rating"] for model in roster["models"]} == {
        "Vex": 55,
        "Sull": 55,
    }


def test_model_panels_keep_rich_text_and_owner_links(
    client, tester, gang, make_profile, make_statline
):
    profile = make_profile("Ganger", price=55)
    make_statline(profile)
    with operation(gang, actor=tester) as op:
        model = op.hire(profile, "Vex")
        op.edit_lore(model, "<p>From the <strong>underhive</strong>.</p>")
        op.edit_notes(model, '<p style="text-align: center">Patrol at dawn.</p>')

    path = reverse("n26-gang", args=[gang.pk])
    client.force_login(tester)
    response = client.get(path)
    (props,) = island_props(response, "gang-sheet")["members"]
    assert props["card"]["name"] == "Vex"
    assert props["editHref"] == reverse("n26-edit-fighter", args=[model.pk])
    assert [(item["label"], item["href"]) for item in props["menu"]["items"]] == [
        ("Mark as…", f"{path}?status={model.pk}"),
        ("Clone model", reverse("n26-clone-fighter", args=[model.pk])),
        ("Refund", f"{path}?refund={model.pk}"),
        ("Delete", f"{path}?delete={model.pk}"),
    ]
    assert props["menu"]["items"][-1]["tone"] == "danger"
    (paragraph,) = props["lore"]["content"]
    assert paragraph["children"][1] == {
        "tag": "strong",
        "attributes": {},
        "children": ["underhive"],
    }
    assert props["notes"]["content"][0]["attributes"] == {
        "style": {"textAlign": "center"}
    }

    client.logout()
    public = island_props(client.get(path), "gang-sheet")
    (read_only,) = public["members"]
    assert read_only["lore"]["content"] == props["lore"]["content"]
    assert read_only["editHref"] == ""
    assert read_only["menu"] is None
    assert public["csrfToken"] == ""


def test_draws_the_gangs_standing_facts(client, tester, gang):
    """A counter the gang keeps reaches the details list, name and value."""
    from n26.library.authoring import create_counter
    from n26.tests.sandbox.actions import assign, tally

    tally(assign(create_counter("Meat"), gang=gang, actor=tester), +3)

    client.force_login(tester)
    body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
    assert "Meat" in body


def test_someone_elses_gang_is_there_to_be_read(client, gang):
    """A roster is shareable: the address shows the same gang to whoever
    opens it, and owning it is what adds the controls."""
    stranger = User.objects.create_user("stranger")
    client.force_login(stranger)
    response = client.get(reverse("n26-gang", args=[gang.pk]))

    assert response.status_code == 200
    assert gang.name in response.content.decode()


def test_a_gang_reads_without_signing_in_at_all(client, gang):
    response = client.get(reverse("n26-gang", args=[gang.pk]))

    assert response.status_code == 200
    assert gang.name in response.content.decode()


def test_an_archived_gang_is_not_found(client, tester, gang):
    gang.archived = True
    gang.save()
    client.force_login(tester)
    assert client.get(reverse("n26-gang", args=[gang.pk])).status_code == 404


def test_a_pk_that_is_not_a_ulid_is_not_found(client, tester):
    """The id reaches ULIDField, which raises rather than missing.

    Without the view catching that, a mistyped URL is a 500 and an
    error report, for what is only ever somebody's bad link.
    """
    client.force_login(tester)
    assert client.get("/n26/gangs/nonsense/").status_code == 404


def test_founding_still_wins_over_the_id_route(client, tester):
    """`gangs/new/` must not resolve "new" as a gang id."""
    client.force_login(tester)
    assert client.get(reverse("n26-create-gang")).status_code == 200


def test_the_dashboard_links_to_the_sheet(client, tester, gang):
    """The row's href is the whole point of the screen being reachable."""
    client.force_login(tester)
    body = client.get(reverse("n26-dashboard")).content.decode()
    assert reverse("n26-gang", args=[gang.pk]) in body


def test_a_card_states_what_a_fighter_is_worth_and_no_other_money(
    client, tester, gang, make_profile, make_statline
):
    """A card is read while playing, where what a gun cost the gang months ago
    answers nothing at the table. So the fighter's own rating stays — it is
    what they are worth now — and the per-item prices go."""
    from n26.library.authoring import create_weapon

    profile = make_profile("Ganger", price=55)
    make_statline(profile)
    with operation(gang, actor=tester) as op:
        fighter = op.hire(profile, "Vex", paid=55)
        op.give_weapon(fighter, create_weapon("Autogun", price=30), paid=30)

    client.force_login(tester)
    body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()

    assert "Autogun" in body
    # The fighter's rating, on the header badge.
    assert "85¢" in body
    # Not the gun's price beside its name, in either shape the card had.
    assert "(30¢)" not in body
    assert "(+30¢)" not in body


def test_the_stash_keeps_its_prices(client, tester, gang):
    """The card and the stash read the same component; only the card asked it
    to stop. A stash is read while deciding what to sell, where the figure is
    the whole point."""
    from n26.core.browse import browse
    from n26.core.models import Stash
    from n26.library.authoring import create_collection, create_wargear

    # This file's gang is built directly rather than founded, so it has no
    # storage yet; founding is what normally makes one.
    Stash.objects.create(gang=gang)
    crate = create_wargear("Ammo crate", price=25)
    listing = create_collection("Trading Post", entries=[(crate, {})])
    with operation(gang, actor=tester) as op:
        op.buy(gang.stash, next(browse(listing).all_lines()))

    client.force_login(tester)
    body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
    assert "Ammo crate" in body
    assert "25¢" in body


class TestStashActions:
    """Gear in the stash can be handed on from the gang sheet itself."""

    @pytest.fixture
    def kit(self, gang, tester, make_profile, make_statline):
        """A fighter with an autogun, and a telescopic sight in the stash."""
        from n26.core.models import Stash
        from n26.library.authoring import create_weapon, create_weapon_accessory

        profile = make_profile("Ganger", price=55)
        make_statline(profile)
        stash, _ = Stash.objects.get_or_create(gang=gang)
        sight = create_weapon_accessory("Telescopic sight", price=25)
        with operation(gang, actor=tester) as op:
            fighter = op.hire(profile, "Vex", paid=55)
            gun = op.give_weapon(
                fighter, create_weapon("Autogun", price=20, profiles=[("", 0)]), paid=20
            )
            bolted = op.buy(gun, thing=sight)
            op.move(bolted, stash)
        return gun, bolted

    def test_a_stashed_wargear_line_offers_reassign(
        self, client, tester, gang, gang_type
    ):
        from n26.library.authoring import create_wargear

        knife = create_wargear("Knife", price=10)
        with operation(gang, actor=tester) as op:
            op.found(gang_type)
            bought = op.buy(gang.stash, thing=knife, paid=10)

        client.force_login(tester)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()

        assert "Reassign" in body
        assert f"reassign={bought.pk}" in body
        assert "Actions for Knife" in body

    def test_a_stashed_accessory_offers_fit_to_a_weapon_in_its_menu(
        self, client, tester, gang, kit
    ):
        _, bolted = kit
        client.force_login(tester)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()

        assert "Telescopic sight" in body
        assert f"reassign={bolted.pk}" in body
        assert "Fit to a weapon" in body

    def test_reassign_opens_a_picker_over_the_gangs_guns(
        self, client, tester, gang, kit
    ):
        gun, bolted = kit
        client.force_login(tester)
        response = client.get(
            reverse("n26-gang", args=[gang.pk]) + f"?reassign={bolted.pk}"
        )
        body = response.content.decode()
        dialog = response.context["dialog"]

        sheet = island_props(response, "gang-sheet")
        assert sheet["commands"]["stash"] == (
            reverse("n26-equip-stash-command", args=[gang.pk]) + "?display=sheet"
        )
        panel = sheet["stashConfirmation"]
        assert panel["assignment"] == str(bolted.pk)
        assert panel["choices"][0]["pk"] == str(gun.pk)
        assert panel["revision"] == dialog["revision"]
        assert dialog["weapons"] == [{"pk": str(gun.pk), "label": "Autogun (Vex)"}]
        from bs4 import BeautifulSoup

        dialog_html = BeautifulSoup(body, "html.parser").select_one("dialog[open]")
        assert dialog_html and dialog_html.select_one("input[name=stash_review]")
        assert reverse("n26-reassign", args=[bolted.pk]) in body
        assert dialog_html.select_one('input[name="to"][value="weapon"]')

    def test_sheet_sale_uses_the_stash_command_once(
        self, client, tester, gang, kit, endpoint_result
    ):
        from uuid import uuid4

        _, sight = kit
        client.force_login(tester)
        href = reverse("n26-gang", args=[gang.pk])
        response = client.get(href, {"sell": str(sight.pk)})
        sheet = island_props(response, "gang-sheet")
        panel = sheet["stashConfirmation"]
        command = sheet["commands"]["stash"]
        data = {
            "action": "sell",
            "assignment": str(sight.pk),
            "request_key": str(uuid4()),
            "revision": panel["revision"],
        }
        first = endpoint_result(client.post(command, data))
        assert not first["replay"]
        assert first["requestKey"] == data["request_key"]
        assert "Sold Telescopic sight" in first["message"]
        sight.refresh_from_db()
        assert sight.archived
        stale = client.get(href, {"sell": str(sight.pk)})
        assert island_props(stale, "gang-sheet")["stashConfirmation"] is None
        assert b'data-react-name="equip"' not in stale.content
        assert b"Sold Telescopic sight" not in stale.content
        replay = endpoint_result(client.post(command, data))
        assert replay == {**first, "replay": True}

    def test_an_older_equipment_page_can_finish_its_pending_sale(
        self, client, tester, gang, kit
    ):
        from uuid import uuid4

        _, sight = kit
        client.force_login(tester)
        command = reverse("n26-equip-stash-command", args=[gang.pk]) + "?return=sheet"
        data = {
            "action": "sell",
            "assignment": str(sight.pk),
            "list": "stash",
            "request_key": str(uuid4()),
        }
        first = client.post(command, data).json()
        assert first["outcome"] == "completed"
        assert first["page"]["messages"] == []
        stale = client.get(reverse("n26-gang", args=[gang.pk]))
        assert b"Sold Telescopic sight" in stale.content
        assert (
            client.post(command, data).json()["page"]["figures"]
            == first["page"]["figures"]
        )

    def test_something_that_is_not_in_the_stash_opens_nothing(
        self, client, tester, gang, kit
    ):
        gun, _ = kit
        client.force_login(tester)
        response = client.get(
            reverse("n26-gang", args=[gang.pk]) + f"?reassign={gun.pk}"
        )
        assert response.context["dialog"] is None

    def test_a_pk_that_is_not_a_ulid_opens_nothing(self, client, tester, gang, kit):
        client.force_login(tester)
        response = client.get(
            reverse("n26-gang", args=[gang.pk]) + "?reassign=nonsense"
        )
        assert response.context["dialog"] is None

    def test_another_gangs_stash_is_not_reachable(
        self, client, tester, gang, kit, gang_type
    ):
        """Scoped to this gang's own stash: the address names an assignment,
        and one belonging to somebody else is not on this sheet."""
        from n26.core.models import Stash
        from n26.library.authoring import create_weapon_accessory

        _, _ = kit
        stranger = User.objects.create_user("stranger")
        theirs = Gang.objects.create(
            name="Their Gang", owner=stranger, gang_type=gang_type
        )
        their_stash, _ = Stash.objects.get_or_create(gang=theirs)
        with operation(theirs, actor=stranger) as op:
            hidden = op.buy(
                their_stash, thing=create_weapon_accessory("Suspensors", price=30)
            )

        client.force_login(tester)
        response = client.get(
            reverse("n26-gang", args=[gang.pk]) + f"?reassign={hidden.pk}"
        )
        assert response.context["dialog"] is None

    def test_a_confirmation_here_asks_for_the_whole_page(
        self, client, tester, gang, kit
    ):
        """A page without partial-update hosts must receive full-page confirmation responses."""
        _, bolted = kit

        client.force_login(tester)
        body = client.get(
            reverse("n26-gang", args=[gang.pk]) + f"?sell={bolted.pk}"
        ).content.decode()

        assert "Sell Telescopic sight?" in body
        assert "hx-post" not in body

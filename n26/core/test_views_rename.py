"""Fighter rename dialogs open from their URL and write only on submission.

The model page supplies the control. Gang sheets can reopen a live member's
dialog through the rename query parameter without JavaScript.
"""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.models import Gang, LedgerEntry, LedgerEvent

pytestmark = pytest.mark.django_db


@pytest.fixture
def tester(db):
    """The signed-in person these tests look at the app as."""
    return User.objects.create_user("player")


@pytest.fixture
def gang(tester, gang_type):
    return Gang.objects.create(
        name="The Ashen Choir",
        owner=tester,
        gang_type=gang_type,
        starting_credits=1000,
        credits=1000,
    )


@pytest.fixture
def vex(tester, gang, make_profile, make_statline):
    from n26.core.operations import operation

    profile = make_profile("Ganger", price=0)
    make_statline(profile)
    with operation(gang, actor=tester) as op:
        return op.hire(profile, "Vex")


class TestThePencilOnTheCard:
    """A name is edited from the model's own page. The pencil next to
    the name on the sheet is too easy to take for Edit."""

    def test_the_sheet_does_not_offer_the_rename(self, client, tester, gang, vex):
        client.force_login(tester)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert 'aria-label="Rename Vex"' not in body
        assert f"?rename={vex.pk}" not in body

    def test_the_url_opens_the_dialog_with_the_name_in_it(
        self, client, tester, gang, vex
    ):
        from n26.tests.test_react_helpers import island_props

        client.force_login(tester)
        url = reverse("n26-gang", args=[gang.pk])
        response = client.get(f"{url}?rename={vex.pk}")
        body = response.content.decode()
        assert "Rename Vex" in body
        assert f'action="{reverse("n26-rename-fighter", args=[vex.pk])}"' in body
        # Prefilled, because most renames are small edits to what is there.
        assert 'value="Vex"' in body
        dialog = island_props(response, "gang-sheet")["renameDialog"]
        assert dialog["name"] == dialog["value"] == "Vex"
        assert dialog["actionUrl"] == reverse("n26-rename-fighter", args=[vex.pk])
        assert dialog["cancelUrl"] == url
        assert dialog["csrfToken"]
        opened = client.get(f"{url}?rename={vex.pk}", HTTP_ACCEPT="application/json")
        assert opened.status_code == 200
        assert opened.json()["renameDialog"]["value"] == "Vex"

    def test_a_stale_name_draws_no_dialog(self, client, tester, gang, vex):
        """A link that no longer names one of this gang's live members is
        a page without a dialog, not an error worth a screen."""
        client.force_login(tester)
        url = reverse("n26-gang", args=[gang.pk])
        for stray in ("not-a-ulid", "01KZZZZZZZZZZZZZZZZZZZZZZZ"):
            response = client.get(f"{url}?rename={stray}")
            assert response.status_code == 200
            assert "<dialog" not in response.content.decode()


class TestTheAct:
    """POST renames; everything else about the address only asks again."""

    def test_the_owner_renames(self, client, tester, gang, vex):
        client.force_login(tester)
        response = client.post(
            reverse("n26-rename-fighter", args=[vex.pk]), {"name": "Karn"}
        )
        assert response.status_code == 302
        assert response.url == reverse("n26-gang", args=[gang.pk])
        vex.refresh_from_db()
        assert vex.name == "Karn"

    def test_the_sheet_rename_command_returns_json_and_replays(
        self, client, tester, gang, vex, endpoint_result
    ):
        from uuid import uuid4

        from n26.core.fighter_details import detail_review
        from n26.tests.test_react_helpers import island_props

        client.force_login(tester)
        dialog = island_props(
            client.get(reverse("n26-gang", args=[gang.pk]), {"rename": vex.pk}),
            "gang-sheet",
        )["renameDialog"]
        payload = {
            "name": "Karn",
            "review": dialog["review"],
            "request_key": str(uuid4()),
        }
        saved = endpoint_result(
            client.post(dialog["actionUrl"], payload, HTTP_ACCEPT="application/json")
        )
        assert saved["outcome"] == "completed"
        assert saved["requestKey"] == payload["request_key"]
        vex.refresh_from_db()
        assert vex.name == "Karn"
        replay = endpoint_result(
            client.post(dialog["actionUrl"], payload, HTTP_ACCEPT="application/json")
        )
        assert replay["replay"] is True
        assert vex.ledger_events.filter(kind=LedgerEvent.Kind.RENAMED).count() == 1
        refused = client.post(
            dialog["actionUrl"],
            {
                "name": " ",
                "review": detail_review(vex, "name"),
                "request_key": str(uuid4()),
            },
            HTTP_ACCEPT="application/json",
        )
        assert refused.status_code == 422
        assert refused.json()["errors"]["name"]

    def test_a_rename_moves_no_money(self, client, tester, gang, vex):
        """The name is the model's own and nothing the books watch: no
        ledger entry is written, so the gang's totals cannot drift."""
        client.force_login(tester)
        before = LedgerEntry.objects.count()
        client.post(reverse("n26-rename-fighter", args=[vex.pk]), {"name": "Karn"})
        assert LedgerEntry.objects.count() == before

    def test_a_rename_keeps_request_correlation(self, client, tester, gang, vex):
        client.force_login(tester)
        client.post(
            reverse("n26-rename-fighter", args=[vex.pk]),
            {"name": "Karn"},
            HTTP_X_CLOUD_TRACE_CONTEXT="b" * 32 + "/123;o=1",
        )

        event = LedgerEvent.objects.filter(kind=LedgerEvent.Kind.RENAMED).latest(
            "created"
        )
        assert len(event.request_id) == 32
        assert event.trace_id == "b" * 32

    def test_a_stranger_gets_a_404_and_changes_nothing(self, client, gang, vex):
        """Which fighters exist is not something to probe for, so the
        answer to somebody else's rename is the same as to no fighter
        at all."""
        client.force_login(User.objects.create_user("someone-else"))
        response = client.post(
            reverse("n26-rename-fighter", args=[vex.pk]), {"name": "Mine Now"}
        )
        assert response.status_code == 404
        vex.refresh_from_db()
        assert vex.name == "Vex"

    def test_a_blank_name_is_refused(self, client, tester, gang, vex):
        client.force_login(tester)
        response = client.post(
            reverse("n26-rename-fighter", args=[vex.pk]), {"name": "   "}
        )
        # Back to the open dialog, with the fighter still named.
        assert response.status_code == 302
        assert f"?rename={vex.pk}" in response.url
        vex.refresh_from_db()
        assert vex.name == "Vex"

    def test_get_only_reopens_the_dialog(self, client, tester, gang, vex):
        """GET returns to the dialog without renaming the model."""
        client.force_login(tester)
        response = client.get(reverse("n26-rename-fighter", args=[vex.pk]))
        assert response.status_code == 302
        assert f"?rename={vex.pk}" in response.url
        vex.refresh_from_db()
        assert vex.name == "Vex"

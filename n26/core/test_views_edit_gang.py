"""Gang editing updates names, colours and credit budgets.

Changed budgets cannot be below current wealth. Recompute credits from the new
budget and recorded spend; setting a budget equal to spent value leaves no
credits.
"""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.models import Gang, LedgerEvent
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled
from n26.tests.fixtures import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def tester(db):
    return User.objects.create_user("player")


@pytest.fixture
def gang(tester, gang_type):
    """A gang with no founding budget and zero tracked credits."""
    return Gang.objects.create(
        name="The Ashen Choir",
        owner=tester,
        gang_type=gang_type,
        starting_credits=None,
        credits=0,
    )


@pytest.fixture
def worth_eighty(tester, gang, make_profile, make_statline):
    """A gang holding a model rated at 80 credits."""
    profile = make_profile("Ganger", price=80)
    make_statline(profile)
    with operation(gang, actor=tester) as op:
        op.hire(profile, "Vex")
    gang.refresh_from_db()
    assert gang.wealth == 80
    return gang


def edit_url(gang):
    return reverse("n26-edit-gang", args=[gang.pk])


class TestThePage:
    def test_the_sheet_offers_the_way_here(self, client, tester, gang):
        client.force_login(tester)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert edit_url(gang) in body

    def test_the_form_arrives_filled_with_the_gang(self, client, tester, gang):
        gang.colour = "amber"
        gang.starting_credits = 1000
        gang.credits = 1000
        gang.save()
        client.force_login(tester)
        body = client.get(edit_url(gang)).content.decode()
        props = island_props(body, "gang-edit")
        assert props["tab"] == "general"
        assert props["name"] == "The Ashen Choir"
        assert props["budget"] == "1000"
        assert props["colour"] == "amber"
        assert props["gangType"] == str(gang.gang_type)
        assert props["action"] == edit_url(gang)
        assert props["cancelUrl"] == reverse("n26-gang", args=[gang.pk])

    def test_a_stranger_gets_a_404(self, client, gang):
        client.force_login(User.objects.create_user("someone-else"))
        assert client.get(edit_url(gang)).status_code == 404
        assert client.post(edit_url(gang), {"name": "Mine Now"}).status_code == 404


class TestRenaming:
    def test_a_colour_outside_the_palette_is_refused(self, client, tester, gang):
        """Validate colour choices on submission even when the request bypasses the
        palette picker.
        """
        client.force_login(tester)
        response = client.post(
            edit_url(gang),
            {"name": gang.name, "colour": "red; background-image: url(x)"},
        )
        assert response.status_code == 200
        assert "colour" in response.context["form"].errors
        gang.refresh_from_db()
        assert gang.colour == ""

    def test_name_and_colour_save(self, client, tester, gang):
        client.force_login(tester)
        response = client.post(
            edit_url(gang), {"name": "The Rust Sermon", "colour": "amber"}
        )
        assert response.status_code == 302
        assert response.url == reverse("n26-gang", args=[gang.pk])
        gang.refresh_from_db()
        assert gang.name == "The Rust Sermon"
        assert gang.colour == "amber"
        assert gang.starting_credits is None
        assert gang.credits == 0


class TestTheBudget:
    def test_a_budget_above_wealth_leaves_the_difference_in_hand(
        self, client, tester, worth_eighty
    ):
        gang = worth_eighty
        client.force_login(tester)
        response = client.post(
            edit_url(gang), {"name": gang.name, "starting_credits": "100"}
        )
        assert response.status_code == 302
        gang.refresh_from_db()
        assert gang.starting_credits == 100
        assert gang.credits == 20
        assert gang.wealth == 100
        assert_reconciled(gang)

    def test_a_budget_of_exactly_wealth_leaves_exactly_nothing(
        self, client, tester, worth_eighty
    ):
        gang = worth_eighty
        client.force_login(tester)
        client.post(edit_url(gang), {"name": gang.name, "starting_credits": "80"})
        gang.refresh_from_db()
        assert gang.starting_credits == 80
        assert gang.credits == 0
        assert not gang.credits_unlimited
        assert_reconciled(gang)

    def test_a_budget_below_wealth_is_refused_and_nothing_changes(
        self, client, tester, worth_eighty
    ):
        gang = worth_eighty
        client.force_login(tester)
        response = client.post(
            edit_url(gang), {"name": "Sneaky Rename", "starting_credits": "79"}
        )
        # Reject the entire form when budget validation fails, including unrelated name
        # changes.
        assert response.status_code == 200
        errors = island_props(response.content, "gang-edit")["errors"]
        assert "worth 80¢" in errors["starting_credits"][0]
        gang.refresh_from_db()
        assert gang.name == "The Ashen Choir"
        assert gang.starting_credits is None
        assert_reconciled(gang)

    def test_a_blank_budget_clears_the_limit(self, client, tester, worth_eighty):
        gang = worth_eighty
        gang.starting_credits = 100
        gang.credits = 20
        gang.save()
        client.force_login(tester)
        client.post(edit_url(gang), {"name": gang.name, "starting_credits": ""})
        gang.refresh_from_db()
        assert gang.credits_unlimited
        # Unlimited credits use a stored zero rather than a remaining-budget figure.
        assert gang.credits == 0
        assert_reconciled(gang)

    def test_raising_an_existing_budget_raises_the_cash(
        self, client, tester, worth_eighty
    ):
        """Recompute available credits as the budget less recorded spend."""
        gang = worth_eighty
        client.force_login(tester)
        client.post(edit_url(gang), {"name": gang.name, "starting_credits": "100"})
        client.post(edit_url(gang), {"name": gang.name, "starting_credits": "150"})
        gang.refresh_from_db()
        assert gang.starting_credits == 150
        assert gang.credits == 70
        assert_reconciled(gang)

    def test_an_untouched_budget_never_blocks_a_rename(self):
        """Apply the wealth floor only when changing the budget, so unrelated edits
        can preserve an existing lower budget.
        """
        from types import SimpleNamespace

        from n26.core.forms import EditGangForm

        under_water = SimpleNamespace(
            name="The Ashen Choir", starting_credits=100, wealth=104
        )
        unchanged = EditGangForm(
            under_water, data={"name": "Renamed Anyway", "starting_credits": "100"}
        )
        assert unchanged.is_valid()
        lowered = EditGangForm(
            under_water, data={"name": "Renamed Anyway", "starting_credits": "101"}
        )
        assert not lowered.is_valid()
        assert "worth 104¢" in str(lowered.errors["starting_credits"])

    def test_a_budgeted_gang_cannot_shrink_below_its_wealth(
        self, client, tester, worth_eighty
    ):
        gang = worth_eighty
        client.force_login(tester)
        client.post(edit_url(gang), {"name": gang.name, "starting_credits": "100"})
        gang.refresh_from_db()
        assert gang.wealth == 100
        response = client.post(
            edit_url(gang), {"name": gang.name, "starting_credits": "90"}
        )
        assert response.status_code == 200
        errors = island_props(response.content, "gang-edit")["errors"]
        assert "worth 100¢" in errors["starting_credits"][0]
        gang.refresh_from_db()
        assert gang.starting_credits == 100
        assert_reconciled(gang)


def png_upload(name="banner.png"):
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", (16, 9), "teal").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class TestNotesLoreAndPicture:
    """Notes, lore and pictures save independently without clearing fields absent
    from that form.
    """

    def test_notes_and_lore_save_and_are_recorded(self, client, tester, gang):
        client.force_login(tester)
        notes = client.post(
            edit_url(gang), {"act": "notes", "notes": "<p>Meet at the sump gate.</p>"}
        )
        lore = client.post(
            edit_url(gang), {"act": "lore", "lore": "<p>Founded on a debt.</p>"}
        )
        assert notes.status_code == 302
        assert notes.url == edit_url(gang) + "?tab=notes"
        assert lore.url == edit_url(gang) + "?tab=notes"
        gang.refresh_from_db()
        assert gang.notes == "<p>Meet at the sump gate.</p>"
        assert gang.lore == "<p>Founded on a debt.</p>"
        recorded = LedgerEvent.objects.filter(gang=gang, miniature=None)
        assert recorded.filter(kind=LedgerEvent.Kind.NOTED).count() == 1
        assert recorded.filter(kind=LedgerEvent.Kind.LORE_EDITED).count() == 1

    def test_saving_notes_leaves_the_lore_alone(self, client, tester, gang):
        gang.lore = "<p>Founded on a debt.</p>"
        gang.save(update_fields=["lore"])
        client.force_login(tester)
        client.post(
            edit_url(gang), {"act": "notes", "notes": "<p>Meet at the sump gate.</p>"}
        )
        gang.refresh_from_db()
        assert gang.notes == "<p>Meet at the sump gate.</p>"
        assert gang.lore == "<p>Founded on a debt.</p>"

    def test_an_unchanged_field_writes_no_event(self, client, tester, gang):
        client.force_login(tester)
        words = {"act": "notes", "notes": "<p>same</p>"}
        client.post(edit_url(gang), words)
        client.post(edit_url(gang), words)
        assert (
            LedgerEvent.objects.filter(gang=gang, kind=LedgerEvent.Kind.NOTED).count()
            == 1
        )

    def test_the_history_says_what_happened_in_gang_words(self, client, tester, gang):
        client.force_login(tester)
        client.post(
            edit_url(gang), {"act": "notes", "notes": "<p>Meet at the sump gate.</p>"}
        )
        client.post(
            edit_url(gang), {"act": "lore", "lore": "<p>Founded on a debt.</p>"}
        )
        body = client.get(reverse("n26-gang-history", args=[gang.pk])).content.decode()
        assert (
            "edited the gang&#x27;s notes" in body or "edited the gang's notes" in body
        )
        assert "edited the gang&#x27;s lore" in body or "edited the gang's lore" in body

    def test_a_form_without_the_boxes_clears_nothing(self, client, tester, gang):
        gang.notes = "<p>Meet at the sump gate.</p>"
        gang.lore = "<p>Founded on a debt.</p>"
        gang.save(update_fields=["notes", "lore"])
        client.force_login(tester)
        client.post(edit_url(gang), {"name": gang.name})
        gang.refresh_from_db()
        assert gang.notes == "<p>Meet at the sump gate.</p>"
        assert gang.lore == "<p>Founded on a debt.</p>"

    def test_the_notes_tab_reads_them_back(self, client, tester, gang):
        gang.notes = "<p>Meet at the sump gate.</p>"
        gang.save(update_fields=["notes"])
        client.force_login(tester)
        general = client.get(edit_url(gang)).content.decode()
        notes_tab = client.get(edit_url(gang) + "?tab=notes").content.decode()
        assert "Meet at the sump gate" not in general
        props = island_props(notes_tab, "gang-edit")
        assert props["notes"]["initialValue"] == "<p>Meet at the sump gate.</p>"
        assert props["lore"]["initialValue"] == ""
        assert props["readUrl"] == edit_url(gang) + "?tab=notes"
        assert "?tab=notes" in general
        assert 'aria-current="page"' in notes_tab
        assert "hx-post" not in notes_tab
        assert "imagecrop.js" not in notes_tab

    def test_saving_notes_answers_with_a_toast_and_not_a_page(
        self, client, tester, gang
    ):
        import json

        client.force_login(tester)
        response = client.post(
            edit_url(gang),
            {"act": "notes", "notes": "<p>Meet at the sump gate.</p>"},
            headers={"HX-Request": "true"},
        )
        assert response.status_code == 204
        said = json.loads(response["HX-Trigger"])["n26-toasts"]
        assert said[0]["message"] == "Notes saved."
        gang.refresh_from_db()
        assert gang.notes == "<p>Meet at the sump gate.</p>"

    def test_saving_lore_answers_with_a_toast_and_not_a_page(
        self, client, tester, gang
    ):
        import json

        client.force_login(tester)
        response = client.post(
            edit_url(gang),
            {"act": "lore", "lore": "<p>Founded on a debt.</p>"},
            headers={"HX-Request": "true"},
        )
        assert response.status_code == 204
        said = json.loads(response["HX-Trigger"])["n26-toasts"]
        assert said[0]["message"] == "Lore saved."
        gang.refresh_from_db()
        assert gang.lore == "<p>Founded on a debt.</p>"

    def test_the_picture_is_stored_removed_and_otherwise_left_be(
        self, client, tester, gang, own_storage
    ):
        client.force_login(tester)
        client.post(edit_url(gang), {"act": "picture", "image": png_upload()})
        gang.refresh_from_db()
        assert gang.image.name.startswith("gang-images/")
        held = gang.image.name

        # Submitting general gang fields must preserve the separately managed picture.
        client.post(edit_url(gang), {"name": gang.name})
        gang.refresh_from_db()
        assert gang.image.name == held

        client.post(edit_url(gang), {"act": "picture", "remove_image": "on"})
        gang.refresh_from_db()
        assert not gang.image
        recorded = LedgerEvent.objects.filter(gang=gang, miniature=None)
        assert recorded.filter(kind=LedgerEvent.Kind.IMAGE_SET).count() == 1
        assert recorded.filter(kind=LedgerEvent.Kind.IMAGE_CLEARED).count() == 1

    def test_the_crop_dialog_is_told_the_servers_own_shape(self, client, tester, gang):
        """Use the server's crop ratio and size-cap constants in the upload dialog
        attributes.
        """
        from n26.core.images import LANDSCAPE, MAX_PX

        client.force_login(tester)
        body = client.get(edit_url(gang) + "?tab=notes").content.decode()
        picture = island_props(body, "gang-edit")["picture"]
        assert picture["ratio"] == str(LANDSCAPE)
        assert picture["maxPx"] == MAX_PX


class TestEditGangJSON:
    headers = {"Accept": "application/json"}

    @pytest.mark.parametrize(
        "action, kind",
        [("notes", LedgerEvent.Kind.NOTED), ("lore", LedgerEvent.Kind.LORE_EDITED)],
    )
    def test_saved_writing_round_trips_without_touching_the_other_field(
        self, client, tester, gang, action, kind
    ):
        client.force_login(tester)
        other = "lore" if action == "notes" else "notes"
        Gang.objects.filter(pk=gang.pk).update(**{other: "<p>Keep this.</p>"})
        text = "<p>Meet at the sump gate.</p>"

        response = client.post(
            edit_url(gang), {"act": action, action: text}, headers=self.headers
        )
        assert response.status_code == 200
        assert response.json() == {"message": f"{action.title()} saved."}
        assert LedgerEvent.objects.filter(gang=gang, kind=kind).count() == 1
        current = client.get(edit_url(gang) + "?tab=notes", headers=self.headers)
        assert current.json() == {
            action: text,
            other: "<p>Keep this.</p>",
            "imageUrl": "",
        }
        assert "no-store" in current["Cache-Control"]
        assert "Accept" in current["Vary"]

    def test_a_rejected_json_upload_changes_nothing(
        self, client, tester, gang, own_storage
    ):
        from django.core.files.uploadedfile import SimpleUploadedFile

        client.force_login(tester)
        uploaded = client.post(
            edit_url(gang),
            {"act": "picture", "image": png_upload()},
            headers=self.headers,
        )
        gang.refresh_from_db()
        assert uploaded.status_code == 200
        assert uploaded.json() == {
            "imageUrl": gang.image.url,
            "message": "Picture saved.",
        }

        invalid = SimpleUploadedFile(
            "fake.png", b"not a picture", content_type="image/png"
        )
        rejected = client.post(
            edit_url(gang), {"act": "picture", "image": invalid}, headers=self.headers
        )
        assert rejected.status_code == 422
        assert rejected.json()["errors"]["image"]
        gang.refresh_from_db()
        assert gang.image.url == uploaded.json()["imageUrl"]
        assert (
            LedgerEvent.objects.filter(
                gang=gang, kind=LedgerEvent.Kind.IMAGE_SET
            ).count()
            == 1
        )

        removed = client.post(
            edit_url(gang),
            {"act": "picture", "remove_image": "on"},
            headers=self.headers,
        )
        assert removed.json() == {"imageUrl": "", "message": "Picture removed."}
        gang.refresh_from_db()
        assert not gang.image
        assert (
            LedgerEvent.objects.filter(
                gang=gang, kind=LedgerEvent.Kind.IMAGE_CLEARED
            ).count()
            == 1
        )

    def test_only_the_owner_can_read_and_save_the_editor(self, client, gang):
        read_url = edit_url(gang) + "?tab=notes"
        update = {"act": "notes", "notes": "<p>Keep out.</p>"}
        assert client.get(read_url, headers=self.headers).status_code == 401
        assert (
            client.post(edit_url(gang), update, headers=self.headers).status_code == 401
        )

        client.force_login(User.objects.create_user("someone-else"))
        assert client.get(read_url, headers=self.headers).status_code == 404
        assert (
            client.post(edit_url(gang), update, headers=self.headers).status_code == 404
        )
        gang.refresh_from_db()
        assert gang.notes == ""

    def test_unknown_json_action_cannot_clear_writing_or_change_general(
        self, client, tester, gang
    ):
        client.force_login(tester)
        response = client.post(
            edit_url(gang),
            {"act": "unexpected", "name": "Must not save"},
            headers=self.headers,
        )
        assert response.status_code == 422
        gang.refresh_from_db()
        assert gang.name == "The Ashen Choir"

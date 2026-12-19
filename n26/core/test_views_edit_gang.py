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
        next_revision = island_props(
            client.get(edit_url(gang) + "?tab=notes").content, "gang-edit"
        )["revisions"]["notes"]
        client.post(edit_url(gang), {**words, "revision": next_revision})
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
        assert [tab["id"] for tab in props["page"]["tabs"] if tab["current"]] == [
            "notes"
        ]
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

        next_revision = island_props(
            client.get(edit_url(gang) + "?tab=notes").content, "gang-edit"
        )["revisions"]["picture"]
        client.post(
            edit_url(gang),
            {"act": "picture", "remove_image": "on", "revision": next_revision},
        )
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
        self, client, tester, gang, action, kind, endpoint_result
    ):
        client.force_login(tester)
        other = "lore" if action == "notes" else "notes"
        Gang.objects.filter(pk=gang.pk).update(**{other: "<p>Keep this.</p>"})
        text = "<p>Meet at the sump gate.</p>"

        notes_at = edit_url(gang) + "?tab=notes"
        initial = island_props(client.get(notes_at).content, "gang-edit")["revisions"]
        response = client.post(
            edit_url(gang),
            {"act": action, action: text, "revision": initial[action]},
            headers=self.headers,
        )
        assert response.status_code == 200
        revision = endpoint_result(response)["revision"]
        assert revision != initial[action]
        assert response.json() == {
            "message": f"{action.title()} saved.",
            "revision": revision,
            action: text,
        }
        assert LedgerEvent.objects.filter(gang=gang, kind=kind).count() == 1
        current = client.get(notes_at, headers=self.headers)
        assert current.json() == {
            action: text,
            other: "<p>Keep this.</p>",
            "imageUrl": "",
            "revisions": {**initial, action: revision},
        }
        assert "no-store" in current["Cache-Control"]
        assert "Accept" in current["Vary"]

    def test_a_rejected_json_upload_changes_nothing(
        self, client, tester, gang, own_storage
    ):
        from django.core.files.uploadedfile import SimpleUploadedFile

        client.force_login(tester)
        notes_at = edit_url(gang) + "?tab=notes"
        initial = client.get(notes_at, headers=self.headers).json()["revisions"]
        uploaded = client.post(
            edit_url(gang),
            {"act": "picture", "image": png_upload(), "revision": initial["picture"]},
            headers=self.headers,
        )
        gang.refresh_from_db()
        assert uploaded.status_code == 200
        uploaded_revision = uploaded.json()["revision"]
        assert uploaded_revision != initial["picture"]
        assert uploaded.json() == {
            "imageUrl": gang.image.url,
            "message": "Picture saved.",
            "revision": uploaded_revision,
        }

        invalid = SimpleUploadedFile(
            "fake.png", b"not a picture", content_type="image/png"
        )
        rejected = client.post(
            edit_url(gang),
            {"act": "picture", "image": invalid, "revision": uploaded_revision},
            headers=self.headers,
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
            {"act": "picture", "remove_image": "on", "revision": uploaded_revision},
            headers=self.headers,
        )
        assert removed.status_code == 200
        assert removed.json()["message"] == "Picture removed."
        assert removed.json()["imageUrl"] == ""
        assert removed.json()["revision"] != uploaded_revision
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

    def test_a_delayed_notes_save_cannot_overwrite_a_newer_save_after_recovery(
        self, client, tester, gang
    ):
        client.force_login(tester)
        at = edit_url(gang)
        notes_at = at + "?tab=notes"

        def snapshot():
            response = client.get(notes_at, headers=self.headers)
            assert response.status_code == 200
            return response.json()

        initial = snapshot()
        delayed = {
            "act": "notes",
            "notes": "A disconnected draft",
            "revision": initial["revisions"]["notes"],
        }
        recovery = snapshot()
        assert recovery == initial

        newer = client.post(
            at,
            {
                **delayed,
                "notes": "A deliberate later edit",
                "revision": recovery["revisions"]["notes"],
            },
            headers=self.headers,
        )
        assert newer.status_code == 200
        rejected = client.post(at, delayed, headers=self.headers)
        assert rejected.status_code == 409
        assert rejected.json()["revision"] == newer.json()["revision"]
        assert rejected.json()["notes"] == "A deliberate later edit"
        assert rejected.json()["errors"]["__all__"]
        assert snapshot()["notes"] == "A deliberate later edit"

        # Clearing the newer notes does not make the disconnected revision current.
        cleared = client.post(
            at,
            {**delayed, "notes": "", "revision": rejected.json()["revision"]},
            headers=self.headers,
        )
        assert cleared.status_code == 200
        assert client.post(at, delayed, headers=self.headers).status_code == 409
        fresh = snapshot()
        assert fresh["notes"] == initial["notes"]
        assert fresh["revisions"]["notes"] != initial["revisions"]["notes"]
        assert fresh["revisions"]["lore"] == initial["revisions"]["lore"]
        assert fresh["revisions"]["picture"] == initial["revisions"]["picture"]
        assert (
            LedgerEvent.objects.filter(gang=gang, kind=LedgerEvent.Kind.NOTED).count()
            == 2
        )

    @pytest.mark.parametrize(
        ("field", "kind"),
        [("notes", LedgerEvent.Kind.NOTED), ("lore", LedgerEvent.Kind.LORE_EDITED)],
    )
    def test_saving_the_same_text_prevents_an_earlier_save(
        self, client, tester, gang, field, kind
    ):
        client.force_login(tester)
        at = edit_url(gang)
        notes_at = at + "?tab=notes"
        with operation(gang, actor=tester) as op:
            getattr(op, f"edit_gang_{field}")("Keep this text")
        original = client.get(notes_at, headers=self.headers).json()

        # Start A, lose the connection, read the saved value, and submit B.
        first = {
            "act": field,
            field: "Delayed edit",
            "revision": original["revisions"][field],
        }
        kept = client.post(at, {**first, field: original[field]}, headers=self.headers)
        assert kept.status_code == 200
        generation = kept.json()["revision"]
        assert generation != original["revisions"][field]

        delayed = client.post(at, first, headers=self.headers)
        assert delayed.status_code == 409
        assert delayed.json()["revision"] == generation
        assert delayed.json()[field] == original[field]
        saved = client.get(notes_at, headers=self.headers).json()
        assert saved == {
            **original,
            "revisions": {**original["revisions"], field: generation},
        }
        assert LedgerEvent.objects.filter(gang=gang, kind=kind).count() == 1

    def test_removing_an_empty_picture_prevents_an_earlier_upload(
        self, client, tester, gang, own_storage, endpoint_result
    ):
        client.force_login(tester)
        at = edit_url(gang)
        notes_at = at + "?tab=notes"
        initial = client.get(notes_at, headers=self.headers).json()
        picture = {"act": "picture", "revision": initial["revisions"]["picture"]}

        # A form submitted without a picture action does not reserve a save.
        untouched = client.post(at, picture, headers=self.headers)
        assert untouched.status_code == 200
        assert untouched.json()["revision"] == picture["revision"]
        removed = client.post(
            at, {**picture, "remove_image": "on"}, headers=self.headers
        )
        assert removed.status_code == 200
        generation = endpoint_result(removed)["revision"]
        assert generation != picture["revision"]

        delayed = client.post(
            at, {**picture, "image": png_upload()}, headers=self.headers
        )
        assert delayed.status_code == 409
        assert delayed.json()["imageUrl"] == ""
        assert delayed.json()["revision"] == generation
        assert client.get(notes_at, headers=self.headers).json() == {
            **initial,
            "revisions": {**initial["revisions"], "picture": generation},
        }
        assert not LedgerEvent.objects.filter(
            gang=gang,
            kind__in=[LedgerEvent.Kind.IMAGE_SET, LedgerEvent.Kind.IMAGE_CLEARED],
        ).exists()

    def test_a_delayed_upload_cannot_restore_a_picture_after_a_later_removal(
        self, client, tester, gang, own_storage
    ):
        client.force_login(tester)
        at = edit_url(gang)
        start = client.get(at + "?tab=notes", headers=self.headers).json()
        uploaded = client.post(
            at,
            {
                "act": "picture",
                "image": png_upload(),
                "revision": start["revisions"]["picture"],
            },
            headers=self.headers,
        )
        assert uploaded.status_code == 200
        removed = client.post(
            at,
            {
                "act": "picture",
                "remove_image": "on",
                "revision": uploaded.json()["revision"],
            },
            headers=self.headers,
        )
        assert removed.status_code == 200
        rejected = client.post(
            at,
            {
                "act": "picture",
                "image": png_upload(),
                "revision": start["revisions"]["picture"],
            },
            headers=self.headers,
        )
        assert rejected.status_code == 409
        assert rejected.json()["imageUrl"] == ""
        assert rejected.json()["revision"] == removed.json()["revision"]
        gang.refresh_from_db()
        assert not gang.image
        assert (
            LedgerEvent.objects.filter(
                gang=gang, kind=LedgerEvent.Kind.IMAGE_SET
            ).count()
            == 1
        )


def test_edit_snapshot_keeps_model_and_gang_versions_independent(tester, worth_eighty):
    from n26.core.edit_revisions import edit_snapshot
    from n26.core.models import Miniature

    gang = worth_eighty
    miniature = Miniature.objects.get(membership__gang=gang)
    original_gang = edit_snapshot(gang)
    original_model = edit_snapshot(gang, miniature=miniature)
    with operation(gang, actor=tester) as op:
        op.edit_notes(miniature, "Model notes")

    model = edit_snapshot(gang, miniature=miniature)
    assert model.subject.notes == "Model notes"
    assert model.revisions["notes"] != original_model.revisions["notes"]
    assert model.revisions["lore"] == original_model.revisions["lore"]

    with operation(gang, actor=tester) as op:
        op.append_note(miniature, "<p>After battle</p>", note="Battle note")
    appended = edit_snapshot(gang, miniature=miniature)
    assert appended.subject.notes == "Model notes<p>After battle</p>"
    assert appended.revisions["notes"] != model.revisions["notes"]
    assert appended.revisions["lore"] == model.revisions["lore"]
    assert appended.revisions["picture"] == model.revisions["picture"]
    assert edit_snapshot(gang).revisions == original_gang.revisions
    assert (
        LedgerEvent.objects.filter(miniature=miniature, kind=LedgerEvent.Kind.NOTED)
        .order_by("-created")
        .first()
        .note
        == "Battle note"
    )


@pytest.mark.parametrize("transport", ["json", "html", "htmx"])
def test_gang_check_blocks_a_delayed_save_from_any_transport(
    client, tester, gang, transport, endpoint_result
):
    client.force_login(tester)
    at = edit_url(gang)
    accept = {"Accept": "application/json"}
    initial = client.get(at + "?tab=notes", headers=accept).json()
    version = initial["revisions"]["notes"]
    check = client.post(
        at,
        {"act": "check-edit", "field": "notes", "revision": version},
        headers=accept,
    )
    assert check.status_code == 200
    checked = endpoint_result(check)
    assert checked["unchanged"]
    assert checked["notes"] == initial["notes"]
    assert checked["revisions"]["notes"] != version
    assert checked["revisions"]["lore"] == initial["revisions"]["lore"]

    body = {"act": "notes", "notes": "<p>Late edit.</p>", "revision": version}
    headers = {"json": accept, "html": {}, "htmx": {"HX-Request": "true"}}[transport]
    response = client.post(at, body, headers=headers)
    assert response.status_code == {"json": 409, "html": 302, "htmx": 204}[transport]
    if transport != "json":
        unversioned = client.post(
            at, {"act": "notes", "notes": body["notes"]}, headers=headers
        )
        assert unversioned.status_code == response.status_code
    gang.refresh_from_db()
    assert gang.notes == initial["notes"]
    assert not LedgerEvent.objects.filter(
        gang=gang, kind=LedgerEvent.Kind.NOTED
    ).exists()


JSON = {"headers": {"Accept": "application/json"}}


def general_data(page, **changes):
    return {
        "act": "general",
        "revision": page["revision"],
        "name": page["name"],
        "starting_credits": page["budget"],
        "colour": page["colour"],
        **changes,
    }


def test_general_returns_current_credits_and_retries_once(
    client, tester, worth_eighty, endpoint_result
):
    from unittest.mock import patch

    gang = worth_eighty
    client.force_login(tester)
    at = edit_url(gang)
    page = island_props(client.get(at).content, "gang-edit")
    data = general_data(
        page, name="  Dockworkers ", starting_credits="120", colour="amber"
    )
    with patch("n26.core.views.gang_settings.record") as analytics:
        first = endpoint_result(client.post(at, data, **JSON))
        assert (
            first["previousRevision"] == page["revision"] != first["form"]["revision"]
        )
        assert first["form"]["name"] == "Dockworkers"
        assert first["form"]["colour"] == "amber"
        assert first["form"]["budget"] == "120"
        assert first["form"]["wealth"] == 120 and first["form"]["credits"] == 40
        again = endpoint_result(client.post(at, data, **JSON))
        assert again["form"]["revision"] == first["form"]["revision"]
        analytics.assert_called_once()
        before = LedgerEvent.objects.filter(gang=gang).count()
        stale = client.post(at, {**data, "name": "Lost edit"}, **JSON)
        assert (
            stale.status_code == 409
            and stale.json()["current"]["name"] == "Dockworkers"
        )
        assert LedgerEvent.objects.filter(gang=gang).count() == before
    cleared = endpoint_result(
        client.post(at, general_data(first["form"], starting_credits=""), **JSON)
    )
    assert cleared["form"]["credits"] is None and cleared["form"]["budget"] == ""
    gang.refresh_from_db()
    assert (
        gang.name == "Dockworkers"
        and gang.colour == "amber"
        and gang.starting_credits is None
    )
    assert_reconciled(gang)


def test_retry_after_a_lost_settlement_refusal_can_correct_the_budget(
    client, tester, gang
):
    # Credits spent without acquiring assets can exceed the current gang value.
    with operation(gang, actor=tester) as op:
        op.set_budget(1000)
        op.adjust_credits(-800)
    client.force_login(tester)
    at = edit_url(gang)
    page = client.get(at, **JSON).json()
    assert page["wealth"] == page["credits"] == 200
    data = general_data(page, name="The Locks", starting_credits="300")
    for _ in range(2):
        refusal = client.post(at, data, **JSON)
        assert refusal.status_code == 422
        assert refusal.json()["terminal"] is True
        assert refusal.json()["previousRevision"] == page["revision"]
        assert set(refusal.json()["errors"]) == {"starting_credits"}
    gang.refresh_from_db()
    assert gang.name == page["name"] and gang.starting_credits == 1000
    assert client.get(at, **JSON).json()["revision"] == page["revision"]
    fixed = client.post(at, {**data, "starting_credits": "950"}, **JSON)
    assert fixed.status_code == 200
    assert fixed.json()["form"]["credits"] == 150
    assert client.post(at, data, **JSON).status_code == 409
    gang.refresh_from_db()
    assert gang.starting_credits == 950
    assert_reconciled(gang)


@pytest.mark.parametrize("amount", ["-", "12e", "-1", "79", "2147483648"])
def test_rejected_general_values_do_not_touch_the_gang(
    client, tester, worth_eighty, amount
):
    gang = worth_eighty
    client.force_login(tester)
    at = edit_url(gang)
    before = client.get(at, **JSON)
    assert "no-store" in before["Cache-Control"] and "Accept" in before["Vary"]
    data = general_data(
        before.json(), name="", starting_credits=amount, colour="unknown"
    )
    response = client.post(at, data, **JSON)
    assert response.status_code == 422
    assert response.json()["previousRevision"] == data["revision"]
    assert response.json()["terminal"] is True
    assert set(response.json()["errors"]) == {"name", "starting_credits", "colour"}
    gang.refresh_from_db()
    assert gang.name == "The Ashen Choir" and gang.starting_credits is None
    assert client.get(at, **JSON).json()["revision"] == before.json()["revision"]
    assert_reconciled(gang)


def test_a_rejected_budget_cannot_apply_later_after_a_rating_change(
    client, tester, worth_eighty
):
    from n26.core.models import Miniature

    gang = worth_eighty
    at = edit_url(gang)
    client.force_login(tester)
    data = general_data(client.get(at, **JSON).json(), starting_credits="70")
    invalid = client.post(at, data, **JSON)
    assert invalid.status_code == 422
    assert invalid.json()["terminal"] is True
    with operation(gang, actor=tester) as op:
        op.set_base_rating(Miniature.objects.get(membership__gang=gang), 60)
    late = client.post(at, data, **JSON)
    assert late.status_code == 409
    assert late.json()["current"]["wealth"] == 60
    gang.refresh_from_db()
    assert gang.starting_credits is None
    assert_reconciled(gang)


def test_general_checks_a_changed_budget_without_invalidating_writing(
    client, tester, gang
):
    client.force_login(tester)
    at = edit_url(gang)
    page = client.get(at, **JSON).json()
    notes = client.get(at + "?tab=notes&panel=1", **JSON).json()
    assert (
        client.post(
            at,
            {
                "act": "lore",
                "revision": notes["revisions"]["lore"],
                "lore": "A new story.",
            },
            **JSON,
        ).status_code
        == 200
    )
    data = general_data(page, name="Canal")
    saved = client.post(at, data, **JSON)
    assert saved.status_code == 200
    with operation(gang, actor=tester) as op:
        op.set_budget(650)
    edit = general_data(saved.json()["form"], name="Later")
    refused = client.post(at, edit, **JSON)
    assert refused.status_code == 409 and refused.json()["current"]["budget"] == "650"
    assert client.post(at, edit).context["form"].non_field_errors()
    gang.refresh_from_db()
    assert (
        gang.starting_credits == 650 and gang.name == "Canal" and "story" in gang.lore
    )
    assert_reconciled(gang)


def test_expired_general_request_cannot_become_an_unversioned_write(
    client, tester, gang
):
    at = edit_url(gang)
    client.force_login(tester)
    before = client.get(at, **JSON).json()
    data = general_data(before, name="Unknown")
    assert client.post(at, {**data, "revision": ""}, **JSON).status_code == 422
    assert client.post(at, {**data, "act": ""}, **JSON).status_code == 422
    client.logout()
    assert client.post(at, data, **JSON).status_code == 401
    client.force_login(User.objects.create_user("elsewhere"))
    for suffix in ("", "?tab=notes&panel=1", "?tab=dismissed"):
        assert client.get(at + suffix, **JSON).status_code == 404
    assert client.post(at, data, **JSON).status_code == 404
    gang.refresh_from_db()
    assert gang.name == before["name"]


@pytest.mark.django_db(transaction=True)
def test_two_concurrent_general_saves_cannot_both_rename_a_gang(client, tester, gang):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import connections
    from django.test import Client

    client.force_login(tester)
    url = edit_url(gang)
    page = client.get(url, **JSON).json()
    ready = Barrier(2, timeout=30)

    def submit(name):
        try:
            other = Client()
            other.force_login(tester)
            ready.wait()
            return other.post(url, general_data(page, name=name), **JSON).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, ["Canal", "Towpath"]))
    assert sorted(results) == [200, 409]
    assert (
        LedgerEvent.objects.filter(gang=gang, kind=LedgerEvent.Kind.RENAMED).count()
        == 1
    )
    gang.refresh_from_db()
    assert gang.name in {"Canal", "Towpath"}
    assert_reconciled(gang)


def test_general_requires_the_editors_csrf_token(tester, gang, settings):
    from django.test import Client

    client = Client(enforce_csrf_checks=True)
    client.force_login(tester)
    at = edit_url(gang)
    page = island_props(client.get(at).content, "gang-edit")
    data = general_data(page, name="Riverside")
    assert client.post(at, data, **JSON).status_code == 403
    gang.refresh_from_db()
    assert gang.name == page["name"]
    result = client.post(
        at,
        data,
        HTTP_X_CSRFTOKEN=client.cookies[settings.CSRF_COOKIE_NAME].value,
        **JSON,
    )
    assert result.status_code == 200
    assert result.json()["form"]["name"] == "Riverside"

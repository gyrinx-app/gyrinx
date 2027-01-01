"""One model's own page: the card in edit mode, the notes box, and the
tabs that make Equip the same place's second face.

The page is the sheet's card over the same derivation — what it says
about a model is what the sheet says — plus the one thing a player
writes rather than earns: their notes, saved here and nowhere else.
"""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.models import Gang, LedgerEntry, LedgerEvent
from n26.core.operations import operation
from n26.tests.test_react_helpers import island_props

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


def edit_url(miniature):
    return reverse("n26-edit-fighter", args=[miniature.pk])


JSON = {"Accept": "application/json"}


def edit_props(response):
    return island_props(response, "fighter-edit")


class TestTheModelsOwnPage:
    """The Edit face: the card with its controls out, and the notes box."""

    def test_the_page_wears_the_shared_header(self, client, tester, gang, vex):
        """Name plain in the heading — the tabs say which face is open —
        and both faces addressed as tabs of one place."""
        client.force_login(tester)
        props = edit_props(client.get(edit_url(vex)))
        assert props["name"] == props["card"]["name"] == "Vex"
        assert props["tabs"][:2] == [
            {"label": "Edit", "href": edit_url(vex), "current": True},
            {
                "label": "Equip",
                "href": reverse("n26-equip", args=[vex.pk]),
                "current": False,
            },
        ]
        assert props["notes"]["label"] == "Notes"
        assert props["lore"]["label"] == "Lore"
        assert props["stats"]
        assert props["figures"]["roster"]["count"] == 1

    def test_the_equip_face_wears_it_too(self, client, tester, gang, vex):
        """The equip screen offers the way back to the Edit face, so the
        two screens read as tabs of one page."""
        client.force_login(tester)
        from n26.tests.test_react_helpers import equip_props

        props = equip_props(client.get(reverse("n26-equip", args=[vex.pk])))
        assert {"label": "Edit", "href": edit_url(vex), "current": False} in props[
            "model"
        ]["tabs"]

    def test_the_sheet_leads_here_and_offers_no_cards_item(
        self, client, tester, gang, vex
    ):
        """Each model links to Edit. The gang menu has no redundant Cards entry."""
        client.force_login(tester)
        props = island_props(
            client.get(reverse("n26-gang", args=[gang.pk])), "gang-sheet"
        )
        (member,) = props["members"]
        assert member["editHref"] == edit_url(vex)
        assert "Cards" not in [item["label"] for item in props["menu"]["items"]]

    def test_a_stranger_gets_a_404(self, client, gang, vex):
        client.force_login(User.objects.create_user("someone-else"))
        assert client.get(edit_url(vex)).status_code == 404

    def test_display_requests_use_the_page_contract(self, client, tester, vex):
        client.force_login(tester)
        url = f"{edit_url(vex)}?skills=all-sets&dismissed=show"
        initial = edit_props(client.get(url))
        fetched = client.get(url, headers=JSON).json()["page"]
        assert fetched["here"] == initial["here"] == url
        for name in ("stats", "activity", "picture", "owner", "tabs"):
            assert fetched[name] == initial[name]

    def test_the_notes_editor_is_short_and_what_is_written_is_not(
        self, client, tester, gang, vex
    ):
        """A tall editor pushed everything under it below the fold. The
        editor is capped and scrolls; the notes themselves have no limit."""
        from n26.core.forms import NOTES_EDITOR_HEIGHT

        client.force_login(tester)
        props = edit_props(client.get(edit_url(vex)))
        assert props["notes"]["config"]["height"] == NOTES_EDITOR_HEIGHT

        long = "<p>" + ("Owes Kaine a favour. " * 400) + "</p>"
        client.post(edit_url(vex), {"act": "notes", "notes": long})
        vex.refresh_from_db()
        assert vex.notes == long


class TestSavingNotes:
    """POST saves the notes; nothing about them touches the books."""

    def test_the_owner_saves_and_lands_back_here(self, client, tester, gang, vex):
        client.force_login(tester)
        response = client.post(
            edit_url(vex), {"act": "notes", "notes": "<p>Owes Kaine a favour.</p>"}
        )
        assert response.status_code == 302
        assert response.url == edit_url(vex)
        vex.refresh_from_db()
        assert vex.notes == "<p>Owes Kaine a favour.</p>"
        # And the page reads them back into the editor.
        assert "Owes Kaine a favour" in client.get(edit_url(vex)).content.decode()

    def test_notes_move_no_money(self, client, tester, gang, vex):
        client.force_login(tester)
        before = LedgerEntry.objects.count()
        client.post(edit_url(vex), {"act": "notes", "notes": "<p>New base needed.</p>"})
        assert LedgerEntry.objects.count() == before

    def test_an_emptied_box_clears_them(self, client, tester, gang, vex):
        vex.notes = "<p>Old words.</p>"
        vex.save(update_fields=["notes"])
        client.force_login(tester)
        client.post(edit_url(vex), {"act": "notes", "notes": ""})
        vex.refresh_from_db()
        assert vex.notes == ""

    def test_hostile_notes_never_reach_the_page_alive(self, client, tester, gang, vex):
        """Stored notes retain their text but remove unsafe tags when displayed."""
        client.force_login(tester)
        client.post(
            edit_url(vex),
            {"act": "notes", "notes": "<script>alert(1)</script><p>fine</p>"},
        )
        body = client.get(edit_url(vex)).content.decode()
        assert "<script>alert(1)</script>" not in body
        assert "fine" in body

    def test_a_stranger_saves_nothing(self, client, gang, vex):
        client.force_login(User.objects.create_user("someone-else"))
        response = client.post(
            edit_url(vex), {"act": "notes", "notes": "<p>mine now</p>"}
        )
        assert response.status_code == 404
        vex.refresh_from_db()
        assert vex.notes == ""


def png_upload(name="vex.png"):
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", (10, 8), "purple").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class TestSavingLore:
    """The lore box: its own form, its own act, its own journal verb."""

    def test_the_owner_saves_and_lands_back_here(self, client, tester, gang, vex):
        client.force_login(tester)
        response = client.post(
            edit_url(vex), {"act": "lore", "lore": "<p>Third dome, third life.</p>"}
        )
        assert response.status_code == 302
        assert response.url == edit_url(vex)
        vex.refresh_from_db()
        assert vex.lore == "<p>Third dome, third life.</p>"
        assert LedgerEvent.objects.filter(
            miniature=vex, kind=LedgerEvent.Kind.LORE_EDITED
        ).exists()

    def test_hostile_lore_never_reaches_the_page_alive(self, client, tester, gang, vex):
        client.force_login(tester)
        client.post(
            edit_url(vex),
            {"act": "lore", "lore": "<script>alert(1)</script><p>a story</p>"},
        )
        body = client.get(edit_url(vex)).content.decode()
        assert "<script>alert(1)</script>" not in body
        assert "a story" in body

    def test_a_stranger_saves_nothing(self, client, gang, vex):
        client.force_login(User.objects.create_user("someone-else"))
        assert (
            client.post(edit_url(vex), {"act": "lore", "lore": "<p>x</p>"}).status_code
            == 404
        )
        vex.refresh_from_db()
        assert vex.lore == ""


class TestSavingWithoutRebuildingThePage:
    """Notes and lore sit on the same screen. Rebuilding it when one
    saves throws away whatever is typed in the other box, so htmx
    answers with nothing to draw and a toast — TinyMCE stays put."""

    def asked(self, client, vex, **data):
        return client.post(edit_url(vex), data, headers={"HX-Request": "true"})

    def test_saving_notes_answers_with_a_toast_and_not_a_page(
        self, client, tester, gang, vex
    ):
        import json

        client.force_login(tester)
        response = self.asked(
            client, vex, act="notes", notes="<p>Owes Kaine a favour.</p>"
        )
        assert response.status_code == 204
        assert "<html" not in response.content.decode()
        said = json.loads(response["HX-Trigger"])["n26-toasts"]
        assert said[0]["variant"] == "success"
        assert said[0]["message"] == "Notes saved."
        vex.refresh_from_db()
        assert vex.notes == "<p>Owes Kaine a favour.</p>"

    def test_saving_lore_leaves_the_notes_alone(self, client, tester, gang, vex):
        vex.notes = "<p>Owes Kaine a favour.</p>"
        vex.save(update_fields=["notes"])
        client.force_login(tester)
        self.asked(client, vex, act="lore", lore="<p>Third dome, third life.</p>")
        vex.refresh_from_db()
        assert vex.lore == "<p>Third dome, third life.</p>"
        assert vex.notes == "<p>Owes Kaine a favour.</p>"

    def test_saving_notes_leaves_the_lore_alone(self, client, tester, gang, vex):
        vex.lore = "<p>Third dome, third life.</p>"
        vex.save(update_fields=["lore"])
        client.force_login(tester)
        self.asked(client, vex, act="notes", notes="<p>Owes Kaine a favour.</p>")
        vex.refresh_from_db()
        assert vex.notes == "<p>Owes Kaine a favour.</p>"
        assert vex.lore == "<p>Third dome, third life.</p>"

    def test_the_two_tabs_identify_the_same_owner_and_fighter(
        self, client, tester, vex
    ):
        client.force_login(tester)
        edit = client.get(edit_url(vex), headers=JSON).json()["page"]
        equip_url = reverse("n26-equip", args=[vex.pk])
        direct = client.get(equip_url)
        shown = edit_props(direct)
        fresh = client.get(shown["displayHref"], headers=JSON).json()["page"]
        assert edit["navigationKey"] == shown["navigationKey"] == fresh["navigationKey"]
        assert edit["id"] == fresh["model"]["card"]["stored"]["id"] == str(vex.pk)
        assert edit["recoveryKey"] != fresh["recoveryKey"]
        assert b"tinymce.min.js" in direct.content
        assert b"cropper.min.js" in direct.content
        assert {tab["href"] for tab in fresh["model"]["tabs"]} >= {
            edit_url(vex),
            equip_url,
        }

        client.force_login(User.objects.create_user("other"))
        for href in [edit_url(vex), fresh["displayHref"]]:
            assert client.get(href, headers=JSON).status_code == 404
        client.logout()
        for href in [edit_url(vex), fresh["displayHref"]]:
            assert client.get(href, headers=JSON).status_code == 401

    def test_a_different_models_draft_cannot_save_against_a_matching_revision(
        self, client, tester, vex, gang
    ):
        with operation(gang, actor=tester) as op:
            rook = op.hire(vex.membership.profile, "Rook")
        client.force_login(tester)
        first = client.get(edit_url(vex), headers=JSON).json()["page"]
        second = client.get(edit_url(rook), headers=JSON).json()["page"]
        assert first["editRevisions"]["notes"] == second["editRevisions"]["notes"]
        for key in (first["recoveryKey"], f"fighter-edit:someone-else:{rook.pk}"):
            refused = client.post(
                edit_url(rook),
                {
                    "act": "notes",
                    "notes": "Vex only",
                    "revision": first["editRevisions"]["notes"],
                    "recovery_key": key,
                },
                headers=JSON,
            )
            assert refused.status_code == 409
            assert refused.json()["errors"]["__all__"]
        rook.refresh_from_db()
        assert not rook.notes

    def test_the_editor_saves_text_and_checks_the_displayed_revision(
        self, client, tester, vex, endpoint_result
    ):
        client.force_login(tester)
        url = edit_url(vex)
        page = client.get(url, headers=JSON).json()["page"]
        for name in ("notes", "lore"):
            value = f"<p>Vex’s {name}.</p>"
            identity = {"recovery_key": page["recoveryKey"]}
            check = endpoint_result(
                client.post(
                    url,
                    {
                        **identity,
                        "act": "check-edit",
                        "field": name,
                        "revision": page["editRevisions"][name],
                    },
                    headers=JSON,
                )
            )
            assert check["unchanged"]
            saved = endpoint_result(
                client.post(
                    url,
                    {
                        **identity,
                        "act": name,
                        name: value,
                        "revision": check["revision"],
                    },
                    headers=JSON,
                )
            )
            assert saved["outcome"] == "completed"
            page = client.get(url, headers=JSON).json()["page"]
            assert page["editRevisions"][name] == saved["revision"] != check["revision"]
            assert page[name]["initialValue"] == value
        vex.refresh_from_db()
        assert (vex.notes, vex.lore) == ("<p>Vex’s notes.</p>", "<p>Vex’s lore.</p>")

    def test_characteristics_use_the_displayed_model_and_reject_a_late_save(
        self, client, tester, vex, endpoint_result
    ):
        client.force_login(tester)
        url = edit_url(vex)
        page = client.get(url, headers=JSON).json()["page"]
        body = {
            "act": "statline",
            "revision": page["editRevisions"]["details"],
            "recovery_key": page["recoveryKey"],
            "statline-weapon_skill": "2+",
        }
        saved = endpoint_result(client.post(url, body, headers=JSON))
        assert saved["outcome"] == "completed"
        late = client.post(url, {**body, "statline-weapon_skill": "4+"}, headers=JSON)
        assert late.status_code == 409
        fresh = client.get(url, headers=JSON).json()["page"]
        assert (
            fresh["editRevisions"]["details"]
            == saved["revision"]
            == late.json()["revision"]
        )
        assert {cell["name"]: cell["value"] for cell in fresh["stats"]}[
            "statline-weapon_skill"
        ] == "2+"

    def test_json_save_updates_one_editor_and_repeats_without_a_second_event(
        self, client, tester, vex
    ):
        client.force_login(tester)
        client.post(edit_url(vex), {"act": "lore", "lore": "<p>Third dome.</p>"})
        start = edit_props(client.get(edit_url(vex)))
        notes = {
            "act": "notes",
            "notes": "<p>New line.</p>",
            "revision": start["editRevisions"]["notes"],
        }
        for _ in range(2):
            response = client.post(edit_url(vex), notes, headers=JSON)
            assert response.status_code == 200
            payload = response.json()
            assert payload["outcome"] == "completed"
            assert payload["messages"] == [{"tone": "success", "text": "Notes saved."}]
            notes["revision"] = payload["revision"]
        assert (
            LedgerEvent.objects.filter(
                miniature=vex, kind=LedgerEvent.Kind.NOTED
            ).count()
            == 1
        )
        props = client.get(edit_url(vex), headers=JSON).json()["page"]
        assert props["notes"]["initialValue"] == notes["notes"]
        assert props["lore"]["initialValue"] == "<p>Third dome.</p>"

    @pytest.mark.parametrize("confirmed_text", ["", "<p>Newer notes.</p>"])
    def test_delayed_notes_cannot_overwrite_a_newer_save(
        self, client, tester, vex, confirmed_text
    ):
        client.force_login(tester)
        url = edit_url(vex)
        delayed = client.get(url, headers=JSON).json()["page"]["editRevisions"]["notes"]

        # The recovery read arrives before the disconnected POST does.
        snapshot = client.get(url, headers=JSON).json()["page"]
        assert snapshot["editRevisions"]["notes"] == delayed
        new_notes = {
            "act": "notes",
            "notes": confirmed_text,
            "revision": delayed,
        }
        assert client.post(url, new_notes, headers=JSON).status_code == 200
        late = client.post(
            url, {**new_notes, "notes": "<p>Older notes.</p>"}, headers=JSON
        )
        assert late.status_code == 409
        assert late.json()["revision"] != delayed
        assert late.json()["savedText"]["value"] == confirmed_text
        assert bool(late.json()["savedText"]["content"]) == bool(confirmed_text)
        vex.refresh_from_db()
        assert vex.notes == new_notes["notes"]

    def test_the_conflict_comparison_uses_the_safe_rendering_of_saved_lore(
        self, client, tester, vex
    ):
        client.force_login(tester)
        url = edit_url(vex)
        page = client.get(url, headers=JSON).json()["page"]
        value = '<p onclick="bad()">The <b>Hive</b>.</p>'
        client.post(url, {"act": "lore", "lore": value})
        conflict = client.post(
            url,
            {
                "act": "lore",
                "lore": "My draft",
                "revision": page["editRevisions"]["lore"],
            },
            headers=JSON,
        )
        assert conflict.status_code == 409
        saved = conflict.json()["savedText"]
        assert saved["value"] == value
        assert "Hive" in str(saved["content"])
        assert "onclick" not in str(saved["content"])

    def test_the_editor_copies_live_content_before_htmx_reads_the_form(self):
        """TinyMCE keeps what you type in an iframe. htmx serialises the
        textarea, so without copying first a save would store whatever
        was in the box when the page loaded."""
        from pathlib import Path

        import n26.core

        js = (
            Path(n26.core.__file__).parent / "static" / "n26" / "richtext.js"
        ).read_text()
        assert "tinymce.triggerSave()" in js
        assert 'addEventListener(\n        "submit"' in js


class TestThePicture:
    """The picture is an act of its own: a file replaces, the remove
    button clears, and the notes never ride along."""

    def test_an_upload_is_stored_and_recorded(
        self, client, tester, gang, vex, own_storage
    ):
        client.force_login(tester)
        client.post(edit_url(vex), {"act": "picture", "image": png_upload()})
        vex.refresh_from_db()
        assert vex.image.name.startswith("model-images/")
        assert LedgerEvent.objects.filter(
            miniature=vex, kind=LedgerEvent.Kind.IMAGE_SET
        ).exists()
        # The card's picture control appears with it.
        assert vex.image.url in client.get(edit_url(vex)).content.decode()

    def test_the_remove_button_clears_it(self, client, tester, gang, vex, own_storage):
        client.force_login(tester)
        client.post(edit_url(vex), {"act": "picture", "image": png_upload()})
        client.post(edit_url(vex), {"act": "picture", "remove_image": "on"})
        vex.refresh_from_db()
        assert not vex.image
        assert LedgerEvent.objects.filter(
            miniature=vex, kind=LedgerEvent.Kind.IMAGE_CLEARED
        ).exists()

    def test_saving_notes_leaves_the_picture_be(
        self, client, tester, gang, vex, own_storage
    ):
        client.force_login(tester)
        client.post(edit_url(vex), {"act": "picture", "image": png_upload()})
        vex.refresh_from_db()
        held = vex.image.name
        client.post(edit_url(vex), {"act": "notes", "notes": "<p>New base needed.</p>"})
        vex.refresh_from_db()
        assert vex.image.name == held

    def test_a_file_that_is_not_an_image_is_refused(
        self, client, tester, gang, vex, own_storage
    ):
        from django.core.files.uploadedfile import SimpleUploadedFile

        client.force_login(tester)
        response = client.post(
            edit_url(vex),
            {
                "act": "picture",
                "image": SimpleUploadedFile(
                    "story.txt", b"not a picture", content_type="text/plain"
                ),
            },
            follow=True,
        )
        vex.refresh_from_db()
        assert not vex.image
        # Refused with a reason on the page, never a server error.
        assert response.status_code == 200

    def test_a_refusal_says_which_level_it_is(
        self, client, tester, gang, vex, own_storage
    ):
        """Background crop responses identify alert levels so validation errors remain visible."""
        from django.core.files.uploadedfile import SimpleUploadedFile

        client.force_login(tester)
        body = client.post(
            edit_url(vex),
            {
                "act": "picture",
                "image": SimpleUploadedFile(
                    "story.txt", b"not a picture", content_type="text/plain"
                ),
            },
            follow=True,
        ).content.decode()

        assert 'data-message="error"' in body
        # And the reason is inside that alert, which is what gets read out.
        reason = body.split('data-message="error"', 1)[1]
        assert "valid image" in reason

    def test_a_save_that_landed_says_so_the_same_way(
        self, client, tester, gang, vex, own_storage
    ):
        """A background save leaves nothing on screen to say it worked, so
        the dialog reads the same alerts and repeats the success as a
        toast."""
        client.force_login(tester)
        body = client.post(
            edit_url(vex),
            {"act": "picture", "image": png_upload()},
            follow=True,
        ).content.decode()

        assert 'data-message="success"' in body
        assert "Picture saved." in body

    def test_json_carries_refusal_and_authoritative_picture(
        self, client, tester, vex, own_storage, endpoint_result
    ):
        from django.core.files.uploadedfile import SimpleUploadedFile

        client.force_login(tester)
        bad = client.post(
            edit_url(vex),
            {
                "act": "picture",
                "image": SimpleUploadedFile("notes.txt", b"not an image"),
            },
            headers=JSON,
        )
        assert bad.status_code == 422
        assert "valid image" in bad.json()["errors"]["image"][0]
        initial = client.get(edit_url(vex), headers=JSON).json()["page"]
        saved = client.post(
            edit_url(vex),
            {
                "act": "picture",
                "image": png_upload(),
                "revision": initial["editRevisions"]["picture"],
            },
            headers=JSON,
        )
        assert saved.status_code == 200
        url = endpoint_result(saved)["imageUrl"]
        assert url
        refresh = client.get(edit_url(vex), headers=JSON).json()["page"]
        assert (
            refresh["picture"]["imageUrl"]
            == refresh["card"]["stored"]["imageHref"]
            == url
        )

    def test_delayed_removal_leaves_the_new_picture_intact(
        self, client, tester, vex, own_storage
    ):
        client.force_login(tester)
        url = edit_url(vex)
        assert (
            client.post(
                url, {"act": "picture", "image": png_upload("old.png")}
            ).status_code
            == 302
        )
        initial = client.get(url, headers=JSON).json()["page"]
        revision = initial["editRevisions"]["picture"]
        saved = client.post(
            url,
            {"act": "picture", "image": png_upload("new.png"), "revision": revision},
            headers=JSON,
        )
        assert saved.status_code == 200
        late = client.post(
            url,
            {"act": "picture", "remove_image": "on", "revision": revision},
            headers=JSON,
        )
        assert late.status_code == 409
        assert late.json()["imageUrl"] == saved.json()["imageUrl"]
        vex.refresh_from_db()
        assert vex.image.url == saved.json()["imageUrl"]

    def test_the_crop_dialog_is_told_the_servers_own_shape(
        self, client, tester, gang, vex
    ):
        """The shape and cap on the file input are str() of the constants
        the server crops with, so the dialog and the store cannot come
        apart."""
        from n26.core.images import MAX_PX, PORTRAIT

        client.force_login(tester)
        props = edit_props(client.get(edit_url(vex)))
        assert props["picture"] == {
            "imageUrl": "",
            "ratio": str(PORTRAIT),
            "maxPx": MAX_PX,
        }


class TestRenamingFromHere:
    """The pencil on this page's card opens the dialog here, and the act
    comes back here — ?back=edit is a named place, never a URL."""

    def test_the_card_offers_the_rename(self, client, tester, gang, vex):
        client.force_login(tester)
        props = edit_props(client.get(edit_url(vex)))
        opened = client.get(props["card"]["stored"]["renameHref"])
        assert opened.status_code == 302
        assert opened.url == f"{edit_url(vex)}?rename={vex.pk}"

    def test_the_url_opens_the_dialog_on_this_page(self, client, tester, vex):
        client.force_login(tester)
        props = edit_props(client.get(f"{edit_url(vex)}?rename={vex.pk}"))
        dialog = props["renameDialog"]
        assert dialog["name"] == dialog["value"] == "Vex"
        assert dialog["actionUrl"].endswith("?back=edit")
        rejected = client.post(dialog["actionUrl"], {"name": ""}, headers=JSON)
        assert rejected.status_code == 422
        assert rejected.json()["errors"]["name"]
        saved = client.post(
            dialog["actionUrl"],
            {"name": "Karn", "revision": props["editRevisions"]["details"]},
            headers=JSON,
        )
        assert saved.json()["outcome"] == "completed"
        refreshed = client.get(edit_url(vex), headers=JSON).json()["page"]
        assert refreshed["card"]["name"] == refreshed["name"] == "Karn"

    def test_a_delayed_rename_cannot_overwrite_a_later_save(self, client, tester, vex):
        client.force_login(tester)
        initial = edit_props(client.get(f"{edit_url(vex)}?rename={vex.pk}"))
        url = initial["renameDialog"]["actionUrl"]
        prior = initial["editRevisions"]
        body = {"revision": prior["details"], "name": vex.name}
        first = client.post(url, body, headers=JSON)
        assert first.status_code == 200

        delayed = client.post(url, {**body, "name": "Late"}, headers=JSON)
        assert delayed.status_code == 409
        assert delayed.json()["revision"] == first.json()["revision"]
        refreshed = edit_props(client.get(edit_url(vex)))
        assert refreshed["name"] == "Vex"
        assert refreshed["editRevisions"]["details"] != prior["details"]
        assert refreshed["editRevisions"]["notes"] == prior["notes"]

    def test_checking_a_structural_edit_stops_a_late_rename(self, client, tester, vex):
        client.force_login(tester)
        at = edit_url(vex)
        initial = edit_props(client.get(f"{at}?rename={vex.pk}"))
        original = initial["editRevisions"]["details"]
        checked = client.post(
            at,
            {"act": "check-edit", "field": "details", "revision": original},
            headers=JSON,
        )
        assert checked.status_code == 200
        assert checked.json()["unchanged"]
        assert checked.json()["revision"] != original
        delayed = client.post(
            initial["renameDialog"]["actionUrl"],
            {"name": "Late", "revision": original},
            headers=JSON,
        )
        assert delayed.status_code == 409
        vex.refresh_from_db()
        assert vex.name == "Vex"

    def test_the_act_lands_back_on_the_edit_page(self, client, tester, gang, vex):
        client.force_login(tester)
        response = client.post(
            f"{reverse('n26-rename-fighter', args=[vex.pk])}?back=edit",
            {"name": "Karn"},
        )
        assert response.status_code == 302
        assert response.url == edit_url(vex)
        vex.refresh_from_db()
        assert vex.name == "Karn"

    def test_without_the_word_the_act_lands_on_the_sheet(
        self, client, tester, gang, vex
    ):
        client.force_login(tester)
        response = client.post(
            reverse("n26-rename-fighter", args=[vex.pk]), {"name": "Karn"}
        )
        assert response.url == reverse("n26-gang", args=[gang.pk])


class TestKitActionsOnTheCard:
    """Sell, refund, delete and Add accessory sit on the Edit card, so
    taking something off does not mean finding it on the Equip tab."""

    @pytest.fixture
    def sword(self, gang, vex, tester):
        from n26.library.authoring import create_wargear

        thing = create_wargear("Sword", price=20)
        with operation(gang, actor=tester) as op:
            return op.buy(vex, thing=thing, paid=20)

    @pytest.fixture
    def gun(self, gang, vex, tester):
        from n26.library.authoring import create_weapon

        weapon = create_weapon("Lasgun", price=15, profiles=[("", 0)])
        with operation(gang, actor=tester) as op:
            return op.buy(vex, thing=weapon, paid=15)

    def test_gear_offers_sell_and_the_rest_behind_one_menu(
        self, client, tester, vex, sword
    ):
        client.force_login(tester)
        body = client.get(edit_url(vex)).content.decode()
        at = edit_url(vex)
        assert f"{at}?sell={sword.pk}" in body
        assert f"{at}?refund={sword.pk}" in body
        assert f"{at}?remove={sword.pk}" in body
        assert f"{at}?reassign={sword.pk}" in body

    def test_a_weapon_offers_add_accessory(self, client, tester, vex, gun):
        client.force_login(tester)
        body = client.get(edit_url(vex)).content.decode()
        at = edit_url(vex)
        assert f"{at}?sell={gun.pk}" in body
        assert f"{at}?accessorise={gun.pk}" in body

    def test_the_url_opens_the_sell_dialog_on_this_page(
        self, client, tester, vex, sword
    ):
        client.force_login(tester)
        props = edit_props(client.get(f"{edit_url(vex)}?sell={sword.pk}"))
        dialog = props["equipmentDialog"]
        assert dialog["assignment"] == str(sword.pk)
        assert dialog["title"] == "Sell Sword?"
        assert dialog["action"] == reverse("n26-sell", args=[sword.pk])

    def test_a_bolted_accessory_offers_detach_and_not_fit_alone(
        self, client, tester, gang, vex, gun
    ):
        from n26.library.authoring import create_weapon_accessory

        sight = create_weapon_accessory("Telescopic sight", price=25)
        with operation(gang, actor=tester) as op:
            bolted = op.buy(gun, thing=sight)

        client.force_login(tester)
        body = client.get(edit_url(vex)).content.decode()
        at = edit_url(vex)

        assert "Detach" in body
        assert f"{at}?detach={bolted.pk}" in body
        assert f"{at}?remove={bolted.pk}" in body
        assert f"{at}?fit={bolted.pk}" not in body

    def test_a_second_gun_lets_the_accessory_be_fitted_to_it(
        self, client, tester, gang, vex, gun
    ):
        from n26.library.authoring import create_weapon, create_weapon_accessory

        sight = create_weapon_accessory("Telescopic sight", price=25)
        stub = create_weapon("Stub gun", price=5, profiles=[("", 0)])
        with operation(gang, actor=tester) as op:
            bolted = op.buy(gun, thing=sight)
            op.buy(vex, thing=stub, paid=5)

        client.force_login(tester)
        body = client.get(edit_url(vex)).content.decode()
        at = edit_url(vex)

        assert f"{at}?detach={bolted.pk}" in body
        assert f"{at}?fit={bolted.pk}" in body
        assert "Fit to a weapon" in body

    def test_the_url_opens_the_detach_dialog_on_this_page(
        self, client, tester, gang, vex, gun
    ):
        from n26.library.authoring import create_weapon_accessory

        sight = create_weapon_accessory("Telescopic sight", price=25)
        with operation(gang, actor=tester) as op:
            bolted = op.buy(gun, thing=sight)

        client.force_login(tester)
        props = edit_props(client.get(f"{edit_url(vex)}?detach={bolted.pk}"))
        dialog = props["equipmentDialog"]
        assert dialog["title"] == "Take Telescopic sight off Lasgun?"
        assert "The model keeps it." in dialog["lead"]
        assert dialog["action"] == reverse("n26-reassign", args=[bolted.pk])
        assert dialog["kind"] == "detach"

    def test_the_url_opens_the_accessory_dialog_on_this_page(
        self, client, tester, vex, gun
    ):
        from n26.library.authoring import create_weapon_accessory

        create_weapon_accessory("Telescopic sight", price=25)
        client.force_login(tester)
        body = client.get(f"{edit_url(vex)}?accessorise={gun.pk}").content.decode()
        assert "Add an accessory to Lasgun" in body
        assert "Telescopic sight" in body

    def test_card_menu_opens_typed_dialogs(self, client, tester, vex, sword):
        client.force_login(tester)
        response = client.get(edit_url(vex))
        assert 'id="n26-dialog-host"' not in response.content.decode()
        href = f"{edit_url(vex)}?sell={sword.pk}"
        assert f'hx-get="{href}"' not in response.content.decode()
        typed = client.get(href, headers=JSON).json()["page"]["equipmentDialog"]
        assert typed["assignment"] == str(sword.pk)
        assert typed["submit_label"] == "Sell"

    def test_equipment_command_replays_without_a_second_sale(
        self, client, tester, vex, sword
    ):
        from uuid import uuid4

        client.force_login(tester)
        body = {"act": "sell", "assignment": str(sword.pk), "request_key": str(uuid4())}
        for _ in range(2):
            saved = client.post(edit_url(vex), body, headers=JSON)
            assert saved.status_code == 200
            assert saved.json()["requestKey"] == body["request_key"]
        sword.refresh_from_db()
        assert sword.archived

    def test_a_sale_for_moved_equipment_cannot_run_if_it_returns(
        self, client, tester, gang, vex, sword
    ):
        from uuid import uuid4

        from n26.core.models import EquipReceipt

        client.force_login(tester)
        at = edit_url(vex)
        with operation(gang, actor=tester) as op:
            other = op.hire(vex.membership.profile, "Other model")
            op.move(sword, other)
        journal = LedgerEvent.objects.filter(gang=gang).count()
        payload = {
            "act": "sell",
            "assignment": str(sword.pk),
            "request_key": str(uuid4()),
        }

        first = client.post(at, payload, headers=JSON)
        assert first.status_code == 409
        message = (
            "That equipment is no longer on this model. This change was not saved."
        )
        terminal = {
            "code": "target_unavailable",
            "terminal": True,
            "requestKey": payload["request_key"],
            "errors": {"__all__": [message]},
        }
        assert first.json() == terminal
        receipt = EquipReceipt.objects.get(
            gang=gang, request_key=payload["request_key"]
        )
        assert receipt.result == {"outcome": "unavailable", "message": message}
        assert LedgerEvent.objects.filter(gang=gang).count() == journal

        with operation(gang, actor=tester) as op:
            op.move(sword, vex)
        journal = LedgerEvent.objects.filter(gang=gang).count()
        changed = client.post(at, {**payload, "accessories": "sell"}, headers=JSON)
        assert changed.status_code == 409
        assert "terminal" not in changed.json()
        retry = client.post(at, payload, headers=JSON)
        assert retry.status_code == 409
        assert retry.json() == terminal
        sword.refresh_from_db()
        assert sword.miniature_root_id == vex.pk and not sword.archived
        assert LedgerEvent.objects.filter(gang=gang).count() == journal

        deleted = client.post(reverse("n26-delete-fighter", args=[vex.pk]))
        assert deleted.status_code == 302
        journal = LedgerEvent.objects.filter(gang=gang).count()
        replay = client.post(at, payload, headers=JSON)
        sheet = reverse("n26-gang", args=[gang.pk])
        assert replay.status_code == 409
        assert replay.json() == {**terminal, "reviewHref": sheet}
        recovery = client.get(at + "?recover=" + payload["request_key"], follow=True)
        assert recovery.redirect_chain == [(sheet, 302)]
        assert message in recovery.content.decode()
        assert (
            "Your earlier change was saved before this model was removed."
            not in recovery.content.decode()
        )
        assert LedgerEvent.objects.filter(gang=gang).count() == journal
        assert EquipReceipt.objects.filter(gang=gang).count() == 1

    def test_sale_refused_after_the_model_is_archived_links_to_the_gang(
        self, client, tester, gang, vex, sword, monkeypatch
    ):
        from uuid import uuid4

        from n26.core import fighter_edit_commands

        original = fighter_edit_commands.change

        def archive_then_try(*args, **kwargs):
            vex.membership.archive()
            return original(*args, **kwargs)

        monkeypatch.setattr(fighter_edit_commands, "change", archive_then_try)
        client.force_login(tester)
        key = str(uuid4())
        response = client.post(
            edit_url(vex),
            {"act": "sell", "assignment": str(sword.pk), "request_key": key},
            headers=JSON,
        )
        assert response.status_code == 409
        assert response.json()["terminal"]
        assert response.json()["requestKey"] == key
        assert response.json()["reviewHref"] == reverse("n26-gang", args=[gang.pk])
        sword.refresh_from_db()
        assert not sword.archived

    @pytest.mark.parametrize("act", ["sell", "counter-amount"])
    def test_first_save_after_model_removal_stays_refused(
        self, client, tester, gang, vex, sword, act
    ):
        from uuid import uuid4

        from n26.core.models import EquipReceipt
        from n26.tests.sandbox.actions import assign, create_counter

        client.force_login(tester)
        target = sword
        payload = {"act": act, "request_key": str(uuid4())}
        if act == "counter-amount":
            target = assign(create_counter("Kill Count"), miniature=vex)
            payload["change"] = "2"
        payload["assignment"] = str(target.pk)
        page = edit_url(vex)
        sheet = reverse("n26-gang", args=[gang.pk])
        recover = page + "?recover=" + payload["request_key"]
        assert (
            client.post(reverse("n26-delete-fighter", args=[vex.pk])).status_code == 302
        )
        journal = LedgerEvent.objects.filter(gang=gang).count()
        assert client.get(page).status_code == 404
        assert client.get(page, headers=JSON).status_code == 404

        back = client.get(recover, follow=True)
        assert back.redirect_chain == [(sheet, 302)]
        assert (
            b"This model was removed before its change could be confirmed."
            in back.content
        )
        assert not EquipReceipt.objects.filter(gang=gang).exists()

        response = client.post(page, payload, headers=JSON)
        message = "This model was removed before the change could be saved."
        expected = {
            "code": "target_unavailable",
            "terminal": True,
            "requestKey": payload["request_key"],
            "reviewHref": sheet,
            "errors": {"__all__": [message]},
        }
        assert response.status_code == 409
        assert response.json() == expected
        assert client.post(page, payload, headers=JSON).json() == expected
        assert message.encode() in client.get(recover, follow=True).content
        receipt = EquipReceipt.objects.get(gang=gang)
        assert receipt.result == {"outcome": "unavailable", "message": message}
        assert LedgerEvent.objects.filter(gang=gang).count() == journal

        client.force_login(User.objects.create_user("unrelated-player"))
        assert client.get(recover).status_code == 404
        assert client.post(page, payload, headers=JSON).status_code == 404

    def test_a_removed_model_recalls_its_sale_only_for_the_original_owner(
        self, client, tester, gang, vex, sword
    ):
        from uuid import uuid4

        from n26.core.models import EquipReceipt

        client.force_login(tester)
        page = edit_url(vex)
        payload = {
            "act": "sell",
            "assignment": str(sword.pk),
            "request_key": str(uuid4()),
        }
        assert client.post(page, payload, headers=JSON).status_code == 200
        deleted = client.post(reverse("n26-delete-fighter", args=[vex.pk]))
        assert deleted.status_code == 302
        journal = LedgerEvent.objects.filter(gang=gang).count()
        receipts = EquipReceipt.objects.filter(gang=gang).count()
        assert client.get(page).status_code == 404
        assert client.get(page, headers=JSON).status_code == 404

        same = client.post(page, payload, headers=JSON)
        sheet = reverse("n26-gang", args=[gang.pk])
        notice = "Your earlier change was saved before this model was removed."
        assert same.status_code == 200
        assert same.json()["outcome"] == "completed"
        assert same.json()["requestKey"] == payload["request_key"]
        assert same.json()["reviewHref"] == sheet
        assert {"text": notice, "tone": "success"} in same.json()["messages"]
        assert notice in client.get(sheet).content.decode()

        changed = client.post(page, {**payload, "accessories": "sell"}, headers=JSON)
        assert changed.status_code == 404
        assert (
            client.post(
                page,
                {**payload, "assignment": "invalid", "request_key": str(uuid4())},
                headers=JSON,
            ).status_code
            == 404
        )
        recovery = page + "?recover=" + payload["request_key"]
        assert client.get(recovery)["Location"] == sheet
        assert notice in client.get(sheet).content.decode()

        wrong_model = edit_url(vex.membership) + "?recover=" + payload["request_key"]
        assert client.get(wrong_model).status_code == 404
        stranger = User.objects.create_user("another-owner")
        client.force_login(stranger)
        assert client.get(recovery).status_code == 404
        assert client.post(page, payload, headers=JSON).status_code == 404

        gang.owner = stranger
        gang.save(update_fields=["owner"])
        assert client.get(recovery).status_code == 404
        assert client.post(page, payload, headers=JSON).status_code == 404
        client.force_login(tester)
        assert client.get(recovery).status_code == 404
        assert client.post(page, payload, headers=JSON).status_code == 404
        assert LedgerEvent.objects.filter(gang=gang).count() == journal
        assert EquipReceipt.objects.filter(gang=gang).count() == receipts

    def test_the_page_asked_for_whole_is_drawn_whole(self, client, tester, vex, sword):
        """Only a click that named a panel gets the panel."""
        client.force_login(tester)
        body = client.get(
            edit_url(vex), headers={"HX-Request": "true"}
        ).content.decode()

        assert "<html" in body
        assert 'data-react-name="fighter-edit"' in body

    def test_a_click_with_script_is_answered_with_the_panel_alone(
        self, client, tester, vex, sword
    ):
        """The question is about one thing the model holds, so the card,
        the edit boxes and the roster are not drawn to ask it. The panel
        replaces the host by id and corrects the address to the one that
        draws it on a plain visit."""
        client.force_login(tester)
        response = client.get(
            f"{edit_url(vex)}?sell={sword.pk}", headers={"HX-Request": "true"}
        )
        body = response.content.decode()

        assert response["HX-Replace-Url"] == f"{edit_url(vex)}?sell={sword.pk}"
        assert 'id="n26-dialog-host" hx-swap-oob="true"' in body
        assert "<dialog" in body
        assert reverse("n26-sell", args=[sword.pk]) in body
        assert "Characteristics" not in body
        # The panel's own submit is not partial here (see panel_response).
        assert "hx-post" not in body

    def test_the_accessory_question_is_answered_the_same_way(
        self, client, tester, vex, gun
    ):
        from n26.library.authoring import create_weapon_accessory

        create_weapon_accessory("Telescopic sight", price=25)
        client.force_login(tester)
        response = client.get(
            f"{edit_url(vex)}?accessorise={gun.pk}", headers={"HX-Request": "true"}
        )
        body = response.content.decode()

        assert 'id="n26-dialog-host" hx-swap-oob="true"' in body
        assert "Add an accessory to Lasgun" in body
        assert "Telescopic sight" in body

    def test_the_panel_alone_costs_fewer_queries_than_the_page(
        self, client, tester, vex, sword
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(tester)
        with CaptureQueriesContext(connection) as whole:
            client.get(f"{edit_url(vex)}?sell={sword.pk}")
        with CaptureQueriesContext(connection) as panel:
            client.get(
                f"{edit_url(vex)}?sell={sword.pk}", headers={"HX-Request": "true"}
            )

        assert len(panel) < len(whole)

    def test_a_click_naming_nothing_closes_the_panel(self, client, tester, vex):
        """An address naming a dialog for something that is not there
        answers with an empty host, which closes whatever was open."""
        client.force_login(tester)
        response = client.get(
            f"{edit_url(vex)}?sell=nothing", headers={"HX-Request": "true"}
        )
        body = response.content.decode()

        assert 'id="n26-dialog-host" hx-swap-oob="true"' in body
        assert "<dialog" not in body

    def test_selling_lands_back_on_the_edit_page(
        self, client, tester, gang, vex, sword
    ):
        client.force_login(tester)
        response = client.post(
            reverse("n26-sell", args=[sword.pk]),
            {"return": edit_url(vex)},
        )
        assert response.status_code == 302
        assert response.url == edit_url(vex)
        sword.refresh_from_db()
        assert sword.archived is True
        gang.refresh_from_db()
        from n26.core.reconcile import assert_reconciled

        assert_reconciled(gang)

    def test_the_sheet_does_not_offer_them(self, client, tester, gang, vex, sword):
        """The gang sheet is mid-game reading. Taking kit off is the
        model's own page, and a card on the sheet that offered Sell
        would be offering it next to every other fighter too."""
        client.force_login(tester)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert f"sell={sword.pk}" not in body
        assert "More for Sword" not in body


class TestTheQueryBudget:
    """One model's page asks about one model.

    The count is pinned so it changes deliberately, and measured against
    a roster to hold the shape of it: what this page draws is a fact
    about the model in the address, so the rest of the gang costs
    nothing. A page that walks the roster to find one card reads the
    same and passes every other test here.

    Measured after one warm request. The first request of a session
    writes its own row and reads the site, which would pin the session
    machinery alongside the page.
    """

    def measure(self, client, url, *, headers=None):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        assert client.get(url, headers=headers).status_code == 200
        with CaptureQueriesContext(connection) as captured:
            assert client.get(url, headers=headers).status_code == 200
        return len(captured.captured_queries)

    def crowd(self, gang, tester, make_profile, make_statline, how_many):
        """Fill the gang out, so a count that follows the roster shows."""
        from n26.core.operations import operation

        profile = make_profile("Juve", price=0)
        make_statline(profile)
        for n in range(how_many):
            with operation(gang, actor=tester) as op:
                op.hire(profile, f"Extra {n}")

    def test_the_page_costs_a_fixed_number(self, client, tester, gang, vex):
        client.force_login(tester)
        # One query checks the staged-content flag, taken once for the page
        # rather than once per model, so the count below still holds however
        # large the gang grows. One more reads
        # which offers the owner has dismissed — the whole gang's in one
        # query, whether any are or not. One more reads the n26 write-pause
        # state for the page notice.
        # One reads whether counter tracking is active. Earned action uses,
        # active drafts and completed history are three bounded reads.
        # Rank history reads the fighter's earned rank allowances once.
        # Historical table results are one additional bounded read.
        # One read checks the built-in visit's default visibility.
        # Notes, lore, picture and their revisions share one bounded snapshot.
        # An unchanged client updates its session's last seen in one query.
        # A fighter without a role can still carry a protected companion.
        # One existence check skips the departure graph on ordinary rosters.
        assert self.measure(client, edit_url(vex)) == 42

    def test_the_rest_of_the_gang_costs_nothing(
        self, client, tester, gang, vex, make_profile, make_statline
    ):
        client.force_login(tester)
        alone = self.measure(client, edit_url(vex))
        display = reverse("n26-equip-fighter-display", args=[vex.pk])
        reads = [edit_url(vex), display]
        counts = [self.measure(client, href, headers=JSON) for href in reads]
        self.crowd(gang, tester, make_profile, make_statline, 12)
        assert self.measure(client, edit_url(vex)) == alone
        assert [self.measure(client, href, headers=JSON) for href in reads] == counts

    def test_the_kit_costs_nothing_per_copy(self, client, tester, gang, vex):
        """Each piece of kit now carries Sell and the rest, and saying
        what a copy was bought with must come off the card already built,
        never from a query per copy."""
        from n26.library.authoring import create_wargear, create_weapon

        sword = create_wargear("Sword", price=20)
        gun = create_weapon("Lasgun", price=15, profiles=[("", 0)])
        with operation(gang, actor=tester) as op:
            op.buy(vex, thing=sword, paid=20)
            op.buy(vex, thing=gun, paid=15)
        client.force_login(tester)
        one_each = self.measure(client, edit_url(vex))
        with operation(gang, actor=tester) as op:
            for _ in range(4):
                op.buy(vex, thing=sword, paid=20)
                op.buy(vex, thing=gun, paid=15)
        assert self.measure(client, edit_url(vex)) == one_each

"""Verify ingest pages around n26.library.ingest: retain uploaded sheets per author,
preview without content writes, apply valid plans and block invalid imports. Direct
planning and write behaviour is covered by test_ingest.py.
"""

import re

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile

from n26.library.models import Profile, UploadedSheet, Wargear, Weapon
from n26.library.models.collection import Collection
from n26.library.standard_content import STANDARD_CONTENT
from n26.tests.sandbox.test_ingest import (
    EQUIPMENT_CSV,
    EQUIPMENT_LISTS_CSV,
    PROFILES_CSV,
    WEAPON_PROFILES_CSV,
)
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db

URL = "/n26/authoring/ingest/"
PREVIEW_URL = "/n26/authoring/ingest/preview/"


def sheet_url(sheet):
    return f"/n26/authoring/ingest/sheet/{sheet}/"


@pytest.fixture
def author(client):
    user = User.objects.create_user("author", is_staff=True)
    client.force_login(user)
    return user


@pytest.fixture
def foundation(default_pack):
    for item in STANDARD_CONTENT.values():
        item.create()


def upload(text, name):
    """Create a named UTF-8 CSV upload matching the browser file field."""
    return SimpleUploadedFile(name, text.strip().encode("utf-8"), "text/csv")


#: Supported sheet identifiers and their CSV upload fixtures.
SHEETS = {
    "equipment": (EQUIPMENT_CSV, "equipment.csv"),
    "weapon_profiles": (WEAPON_PROFILES_CSV, "profiles.csv"),
    "equipment_lists": (EQUIPMENT_LISTS_CSV, "lists.csv"),
    "profiles": (PROFILES_CSV, "fighters.csv"),
}


def hold(client, sheet, text=None, name=None):

    default_text, default_name = SHEETS.get(sheet, (None, f"{sheet}.csv"))
    return client.post(
        sheet_url(sheet),
        {"file": upload(text or default_text, name or default_name)},
        follow=True,
    )


def hold_all(client):
    for sheet in SHEETS:
        hold(client, sheet)


def share_held_file(held, owner):
    """Create a second row in the legacy shape where two authors share one key."""
    return UploadedSheet.objects.create(
        owner=owner,
        sheet=held.sheet,
        filename=held.filename,
        file=held.file.name,
        lines=held.lines,
    )


class TestHoldingTheSheets:
    """Retain each author's upload until it is replaced or removed."""

    def test_the_page_offers_every_sheet_its_own_upload(self, author, client):
        from n26.library.sheets import SHEET_NAMES

        response = client.get(URL)
        props = island_props(response, "authoring-ingest")
        body = response.content.decode()
        assert SHEET_NAMES
        assert [row["sheet"] for row in props["rows"]] == list(SHEET_NAMES)
        for sheet in SHEET_NAMES:
            assert sheet_url(sheet) in body

        assert "All Profiles" in body
        assert "Equipment lists" in body
        assert all(row["upload"] is None for row in props["rows"])
        assert props["heldCount"] == 0
        assert props["emptyNext"] == (
            "No sheets uploaded yet. Upload a CSV file to preview it."
        )

    def test_a_sheets_page_takes_one_file(self, author, client):
        response = client.get(sheet_url("profiles"))
        props = island_props(response, "authoring-ingest-sheet")
        body = response.content.decode()

        assert props["action"] == sheet_url("profiles")
        assert props["cancelUrl"] == URL
        assert props["file"]["htmlName"] == "file"
        assert props["file"]["id"] == "id_file"
        assert props["file"]["accept"] == ".csv,text/csv"
        assert props["file"]["required"] is True
        assert props["upload"] is None
        assert "Upload a UTF-8 CSV export. This replaces the previous file" in body
        assert "All Profiles" in body
        assert 'data-react-name="file-input"' not in body

    def test_an_upload_is_held_and_said_so(self, author, client):
        body = hold(client, "equipment").content.decode()

        held = UploadedSheet.objects.get(owner=author)
        assert held.sheet == "equipment"
        assert held.filename == "equipment.csv"
        assert held.lines > 0
        # Show the stored filename so authors can identify their export.
        assert "equipment.csv" in body
        props = island_props(client.get(URL), "authoring-ingest")
        equipment = next(row for row in props["rows"] if row["sheet"] == "equipment")
        assert equipment["upload"]["filename"] == "equipment.csv"
        assert equipment["upload"]["lines"] == held.lines
        assert equipment["uploadLabel"] == "Replace"
        assert props["heldCount"] == 1
        assert props["previewLabel"] == "Preview 1 sheet"

    def test_holding_a_sheet_writes_no_content(self, author, client):
        hold_all(client)

        assert Weapon.objects.count() == 0
        assert Profile.objects.count() == 0

    def test_uploading_the_same_sheet_again_replaces_it(
        self, author, client, django_capture_on_commit_callbacks
    ):
        hold(client, "equipment")
        first = UploadedSheet.objects.get(owner=author)

        with django_capture_on_commit_callbacks(execute=True):
            hold(client, "equipment", name="corrected.csv")

        assert UploadedSheet.objects.filter(owner=author).count() == 1
        held = UploadedSheet.objects.get(owner=author)
        assert held.filename == "corrected.csv"
        assert not held.file.storage.exists(first.file.name)

    def test_a_refused_replacement_leaves_the_held_sheet_standing(self, author, client):
        """Keep the previous valid upload when replacement validation fails."""
        hold(client, "equipment")
        standing = UploadedSheet.objects.get(owner=author)

        client.post(
            sheet_url("equipment"),
            {"file": SimpleUploadedFile("notes.png", b"\x89PNG\r\n\x1a\n\x00\x01")},
        )

        held = UploadedSheet.objects.get(owner=author)
        assert held.pk == standing.pk
        assert held.filename == "equipment.csv"
        assert held.file.storage.exists(held.file.name)

    def test_removing_a_sheet_nothing_is_held_for_says_so(self, author, client):
        body = client.post(URL, {"remove": "equipment"}, follow=True).content.decode()
        assert "No Equipment sheet was uploaded" in body

    def test_a_held_sheet_can_be_removed(
        self, author, client, django_capture_on_commit_callbacks
    ):
        hold(client, "equipment")
        stored = UploadedSheet.objects.get(owner=author).file.name

        with django_capture_on_commit_callbacks(execute=True):
            body = client.post(
                URL, {"remove": "equipment"}, follow=True
            ).content.decode()

        assert not UploadedSheet.objects.filter(owner=author).exists()
        assert "Removed the Equipment sheet" in body

        from django.core.files.storage import default_storage

        assert not default_storage.exists(stored)

    def test_everything_held_can_go_at_once(self, author, client):
        hold_all(client)

        client.post(URL, {"remove": "everything"}, follow=True)

        assert not UploadedSheet.objects.filter(owner=author).exists()

    def test_a_file_that_cannot_be_read_is_refused_beside_the_picker(
        self, author, client
    ):
        """Report unreadable input on the upload form without storing an empty sheet."""
        response = client.post(
            sheet_url("equipment"),
            {"file": SimpleUploadedFile("notes.png", b"\x89PNG\r\n\x1a\n\x00\x01")},
        )
        body = response.content.decode()

        assert not UploadedSheet.objects.exists()
        assert "not UTF-8 text" in body
        props = island_props(response, "authoring-ingest-sheet")
        assert props["file"]["errors"]
        assert any("not UTF-8 text" in error for error in props["file"]["errors"])

    def test_a_sheet_with_no_lines_under_its_heading_is_refused(self, author, client):
        body = client.post(
            sheet_url("equipment"),
            {"file": upload("Assignable,Section,Category,Name", "empty.csv")},
        ).content.decode()

        assert not UploadedSheet.objects.exists()
        assert "No data rows found" in body

    def test_a_sheet_nobody_reads_is_not_a_page(self, author, client):
        assert client.get(sheet_url("invented")).status_code == 404

    def test_one_authors_sheets_are_not_anothers(self, author, client):
        """Keep uploaded sheets private to the author who submitted them."""
        hold(client, "equipment")
        other = User.objects.create_user("other", is_staff=True)
        client.force_login(other)

        body = client.get(URL).content.decode()

        assert "equipment.csv" not in body
        assert client.get(PREVIEW_URL, follow=True).request["PATH_INFO"] == URL

    def test_two_authors_uploading_the_same_sheet_keep_separate_bytes(
        self, author, client
    ):
        """Give every upload its own unpredictable storage object."""
        hold(client, "equipment")
        first = UploadedSheet.objects.get(owner=author)

        other = User.objects.create_user("other", is_staff=True)
        client.force_login(other)
        other_csv = EQUIPMENT_CSV.replace("Respirator", "Photo-goggles")
        hold(client, "equipment", text=other_csv)
        second = UploadedSheet.objects.get(owner=other)

        assert re.fullmatch(
            r"ingest-sheets/equipment/[0-9a-f]{32}\.csv",
            first.file.name,
        )
        assert re.fullmatch(
            r"ingest-sheets/equipment/[0-9a-f]{32}\.csv",
            second.file.name,
        )
        assert first.file.name != second.file.name
        assert first.text() == EQUIPMENT_CSV.strip()
        assert second.text() == other_csv.strip()

    def test_replacing_one_legacy_reference_leaves_the_other_importable(
        self,
        author,
        client,
        foundation,
        django_capture_on_commit_callbacks,
    ):
        """Preserve shared legacy bytes while another author's row still names them."""
        hold(client, "equipment")
        first = UploadedSheet.objects.get(owner=author)
        other = User.objects.create_user("other", is_staff=True)
        remaining = share_held_file(first, other)

        with django_capture_on_commit_callbacks(execute=True):
            hold(
                client,
                "equipment",
                text=EQUIPMENT_CSV.replace("Respirator", "Bio-scanner"),
            )

        assert remaining.file.storage.exists(remaining.file.name)
        client.force_login(other)
        response = client.post(PREVIEW_URL, follow=True)

        assert response.status_code == 200
        assert Wargear.objects.filter(name="Respirator").exists()

    def test_discarding_one_legacy_reference_leaves_the_other_previewable(
        self,
        author,
        client,
        foundation,
        django_capture_on_commit_callbacks,
    ):
        """Keep a shared legacy object when one author discards their row."""
        hold(client, "equipment")
        first = UploadedSheet.objects.get(owner=author)
        other = User.objects.create_user("other", is_staff=True)
        remaining = share_held_file(first, other)

        with django_capture_on_commit_callbacks(execute=True):
            client.post(URL, {"remove": "equipment"})

        assert remaining.file.storage.exists(remaining.file.name)
        client.force_login(other)
        response = client.get(PREVIEW_URL)

        assert response.status_code == 200
        props = island_props(response, "authoring-ingest-preview")
        assert props["held"][0]["filename"] == "equipment.csv"
        assert "to create" in props["actionsSaid"]


class TestPreviewing:
    def test_repeated_previews_name_the_sheets_and_problems_without_writing(
        self, author, client, foundation
    ):
        """Reuse stored uploads for repeated read-only previews."""
        hold_all(client)

        first = island_props(client.get(PREVIEW_URL), "authoring-ingest-preview")
        second = island_props(client.get(PREVIEW_URL), "authoring-ingest-preview")

        for props in (first, second):
            assert any(row["kind"] == "Weapon" for row in props["counts"])
            assert "to create" in props["actionsSaid"]
        assert Weapon.objects.count() == 0
        assert Profile.objects.count() == 0
        filenames = {entry["filename"] for entry in first["held"]}
        assert "equipment.csv" in filenames
        assert "fighters.csv" in filenames
        # Report per-gang pet limits separately from usability restrictions.
        assert any(
            "not a restriction on use" in example["message"]
            for shape in first["shapes"]
            for example in shape["examples"]
        )
        assert first["notesLabel"].startswith("Notes:")

    def test_a_preview_names_a_sheet_that_is_not_held(self, author, client, foundation):
        """Identify omitted sheets explicitly in the preview."""
        for sheet in SHEETS:
            if sheet != "profiles":
                hold(client, sheet)

        props = island_props(client.get(PREVIEW_URL), "authoring-ingest-preview")

        assert "Not uploaded: All Profiles" in props["missingSaid"]

    def test_previewing_nothing_says_to_upload_first(self, author, client):
        body = client.get(PREVIEW_URL, follow=True).content.decode()
        assert "No sheets uploaded yet" in body

    def test_the_preview_embeds_held_sheets_and_the_import_form(
        self, author, client, foundation
    ):
        hold_all(client)

        response = client.get(PREVIEW_URL)
        props = island_props(response, "authoring-ingest-preview")
        body = response.content.decode()

        assert props["action"] == PREVIEW_URL
        assert props["cancelUrl"] == URL
        assert props["ok"] is True
        assert props["staged"]["htmlName"] == "staged"
        assert props["staged"]["checked"] is True
        assert [entry["filename"] for entry in props["held"]] == [
            "equipment.csv",
            "profiles.csv",
            "lists.csv",
            "fighters.csv",
        ]
        assert 'data-react-name="authoring-ingest-preview"' in body
        assert "Import preview" in body


class TestImporting:
    def test_a_partial_equipment_list_preview_and_import_preserve_omitted_entries(
        self, author, client, foundation
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.library import authoring

        hold_all(client)
        client.post(PREVIEW_URL)
        collection = Collection.objects.get(name="Escher Equipment List")
        before = dict(collection.entries.values_list("pk", "position"))
        client.post(URL, {"remove": "everything"})
        hold(
            client,
            "equipment_lists",
            text="""
Collection,Title,Section,Category,Name,Profile,Credits,Restrictions
Equipment List,Escher,Wargear,Personal equipment,Respirator,,12,
""",
        )
        client.get(PREVIEW_URL)
        with CaptureQueriesContext(connection) as small:
            preview = client.get(PREVIEW_URL)
        props = island_props(preview, "authoring-ingest-preview")
        preview_text = str(props)
        assert "keeps entries omitted from this upload" in preview_text
        assert "Autogun" in preview_text
        assert "Remove entries on the collection page." in preview_text
        for number in range(10):
            kit = authoring.create_wargear(f"Local kit {number}", price=10)
            authoring.add_entry(collection, kit)
        with CaptureQueriesContext(connection) as large:
            preview = client.get(PREVIEW_URL)
        assert preview.status_code == 200
        assert len(large) <= len(small)
        assert "Local kit 9" in str(island_props(preview, "authoring-ingest-preview"))
        response = client.post(PREVIEW_URL, follow=True)
        assert response.status_code == 200
        assert {pk: collection.entries.get(pk=pk).position for pk in before} == before
        assert collection.entries.get(wargear__name="Respirator").price_override == 12
        assert collection.entries.count() == len(before) + 10

    def test_importing_lands_the_preview_then_reloads_and_repeats_without_duplicates(
        self, author, client, foundation
    ):
        initial_wargear = Wargear.objects.count()
        hold_all(client)
        client.get(PREVIEW_URL)

        response = client.post(PREVIEW_URL, follow=True)
        body = response.content.decode()

        assert Weapon.objects.count() == 6
        assert Wargear.objects.count() == initial_wargear + 2
        assert Profile.objects.count() == 3
        assert Collection.objects.filter(name="Escher Equipment List").exists()
        assert "Created" in body
        assert response.redirect_chain[-1][0] == PREVIEW_URL
        props = island_props(response, "authoring-ingest-preview")
        assert props["actionsSaid"].startswith("0 to create")
        assert UploadedSheet.objects.filter(owner=author).count() == len(SHEETS)
        weapons = Weapon.objects.count()

        client.post(PREVIEW_URL, follow=True)

        assert Weapon.objects.count() == weapons
        assert Wargear.objects.count() == initial_wargear + 2

    def test_a_stale_append_returns_to_the_preview_without_reporting_success(
        self, author, client, foundation, monkeypatch
    ):
        from n26.library import ingest

        hold_all(client)

        def stale_import(*args, **kwargs):
            raise ingest.StaleAppendPlan(
                "Escher Equipment List changed during import. Nothing was imported. "
                "Review the updated preview and try again."
            )

        monkeypatch.setattr(ingest, "perform", stale_import)
        response = client.post(PREVIEW_URL, follow=True)
        body = response.content.decode()
        assert response.redirect_chain[-1][0] == PREVIEW_URL
        assert "Review the updated preview and try again" in body
        assert "Import complete" not in body
        assert not Weapon.objects.exists()

    def test_a_blocking_problem_writes_nothing(self, author, client, foundation):
        """A priced weapon-profile row without a profile identifier cannot preserve its
        price, so block the whole import.
        """
        equipment = """
Assignable,Section,Category,Name,Profile,Cost,TP,ID
Weapon,Close combat weapons,Lances,Frag lance,,-,E,x
Weapon Profile,Close combat weapons,Lances,Frag lance,,45,E,y
"""
        hold(client, "equipment", text=equipment)

        preview = client.get(PREVIEW_URL)
        props = island_props(preview, "authoring-ingest-preview")
        assert props["ok"] is False
        assert props["blockedTitle"] == "Import blocked"
        assert props["submitLabel"] == "Import"

        blocked = client.post(PREVIEW_URL, follow=True)
        body = blocked.content.decode()
        blocked_props = island_props(blocked, "authoring-ingest-preview")

        assert Weapon.objects.count() == 0
        assert "Import blocked" in body
        assert blocked_props["ok"] is False
        assert any(
            "needs a Profile value" in example["message"]
            for shape in blocked_props["shapes"]
            for example in shape["examples"]
        )

    def test_a_list_line_nothing_defines_is_left_off_not_refused(
        self, author, client, foundation
    ):
        """Report unresolved collection entries as skipped without blocking the rest of the
        upload.
        """
        lists = """
Collection,Title,Section,Category,Name,Profile,Credits,Restrictions,ID
Equipment List,Escher,Ranged weapons,Web weapons,Web pisol,,90,,x
"""
        hold(client, "equipment_lists", text=lists)

        response = client.post(PREVIEW_URL, follow=True)
        props = island_props(response, "authoring-ingest-preview")
        preview_text = str(props)

        assert "Web pisol" in preview_text
        assert "This entry will be skipped" in preview_text
        assert props["ok"] is True


class TestItIsStaffOnly:
    def test_a_signed_out_visitor_cannot_reach_it(self, client):
        assert client.get(URL).status_code in (302, 404)

    def test_a_signed_out_visitor_cannot_upload_a_sheet(self, client):
        assert client.get(sheet_url("equipment")).status_code in (302, 404)

    def test_a_signed_out_visitor_cannot_preview(self, client):
        assert client.get(PREVIEW_URL).status_code in (302, 404)

    def test_a_signed_in_non_staff_user_cannot_open_ingest(self, client):
        user = User.objects.create_user("player")
        client.force_login(user)
        assert client.get(URL).status_code in (302, 403, 404)
        assert client.get(sheet_url("equipment")).status_code in (302, 403, 404)

"""Staging controls across authoring forms, detail pages, listings, bulk release and
import. Player visibility is covered in test_staged_content.py.
"""

import json
import re

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from n26.library.authoring import (
    create_category,
    create_gang_type,
    create_weapon,
    stage,
)
from n26.library.models import GangType, Weapon, WeaponProfile

pytestmark = pytest.mark.django_db

STAGED_URL = "/n26/authoring/staged/"
PUT_LIVE_URL = "/n26/authoring/staged/put-live/"


def staged_props(response):
    soup = BeautifulSoup(response.content, "html.parser")
    host = soup.select_one('[data-react-name="authoring-staged"]')
    return json.loads(soup.find(id=host["data-react-props"]).string)


def badges(body):
    """Extract badge text without surrounding markup whitespace."""
    return re.findall(r"<span[^>]*>\s*(Staged|Live)\s*</span>", body)


@pytest.fixture
def author(client):
    user = User.objects.create_user("author", is_staff=True)
    client.force_login(user)
    return user


def gang_type_form(name, **extra):
    """Gang-type create payload as posted by the browser."""
    return {"name": name, "foundable": "on", **extra}


class TestTheSwitchBesideACreatingForm:
    def test_a_kind_players_are_offered_carries_the_switch(self, client, author):
        from n26.tests.fixtures import authoring_form_field, island_props

        body = client.get("/n26/authoring/gang-type/new/").content
        assert authoring_form_field(body, "staged")["kind"] == "checkbox"
        props = island_props(body, "authoring-form")
        assert any(
            section["title"] == "Who can see it" for section in props["sections"]
        )

    def test_a_kind_reached_only_through_others_does_not(self, client, author):
        from n26.tests.fixtures import authoring_form_fields

        body = client.get("/n26/authoring/category/new/").content
        assert all(field["name"] != "staged" for field in authoring_form_fields(body))

    def test_the_switch_starts_on_in_the_markup_itself(self, client, author):
        """The server renders checked so submission before scripts run still stages the
        row.
        """
        from n26.tests.fixtures import authoring_form_field

        body = client.get("/n26/authoring/gang-type/new/").content
        assert authoring_form_field(body, "staged")["checked"] is True

    def test_a_switch_that_starts_off_carries_no_checked_attribute(
        self, client, author
    ):
        """An unchecked checkbox must omit checked so the browser posts no value."""
        from n26.tests.fixtures import authoring_form_field

        body = client.get("/n26/authoring/weapon/new/").content
        assert authoring_form_field(body, "is_exclusive")["checked"] is False

    def test_created_with_the_switch_on_the_row_is_staged(
        self, client, author, default_pack
    ):
        response = client.post(
            "/n26/authoring/gang-type/new/",
            gang_type_form("Ash Wastes Nomads", staged="on"),
            follow=True,
        )
        made = GangType.objects.get(name="Ash Wastes Nomads")
        assert made.staged is True
        assert "It is staged" in response.content.decode()

    def test_created_with_the_switch_off_the_row_is_live(
        self, client, author, default_pack
    ):
        response = client.post(
            "/n26/authoring/gang-type/new/",
            gang_type_form("Ash Wastes Nomads"),
            follow=True,
        )
        assert GangType.objects.get(name="Ash Wastes Nomads").staged is False
        assert "It is staged" not in response.content.decode()


class TestARowsOwnPage:
    @pytest.fixture
    def nomads(self, default_pack):
        return stage(create_gang_type("Ash Wastes Nomads"))

    def url(self, thing):
        return f"/n26/authoring/gang-type/{thing.pk}/"

    def test_a_staged_row_wears_the_badge_and_offers_to_put_it_live(
        self, client, author, nomads
    ):
        from n26.tests.fixtures import island_props

        props = island_props(
            client.get(self.url(nomads)).content, "authoring-detail-overview"
        )
        assert props["staging"]["badge"] == "Staged"
        assert props["staging"]["act"] == "put_live"
        assert props["staging"]["submitLabel"] == "Put live"

    def test_putting_it_live(self, client, author, nomads):
        from n26.tests.fixtures import island_props

        response = client.post(self.url(nomads), {"act": "put_live"}, follow=True)
        assert GangType.objects.get(pk=nomads.pk).staged is False
        body = response.content.decode()
        assert "Ash Wastes Nomads is live." in body
        props = island_props(response.content, "authoring-detail-overview")
        assert props["staging"]["badge"] == "Live"
        assert props["staging"]["act"] == "stage"

    def test_staging_it_again(self, client, author, nomads):
        client.post(self.url(nomads), {"act": "put_live"})
        response = client.post(self.url(nomads), {"act": "stage"}, follow=True)
        assert GangType.objects.get(pk=nomads.pk).staged is True
        assert "Staged Ash Wastes Nomads." in response.content.decode()

    def test_a_kind_that_cannot_be_staged_offers_neither(
        self, client, author, default_pack
    ):
        from n26.tests.fixtures import island_props

        combat = create_category("Skills", "Combat")
        props = island_props(
            client.get(f"/n26/authoring/category/{combat.pk}/").content,
            "authoring-detail-overview",
        )
        assert props["staging"] is None


class TestAWeaponProfilesOwnPages:
    """Weapon-profile create and edit pages expose staging controls."""

    @pytest.fixture
    def lasgun(self, default_pack):
        return create_weapon("Lasgun")

    def test_adding_a_line_offers_the_switch_and_stages_the_line(
        self, client, author, lasgun
    ):
        url = f"/n26/authoring/weapons/{lasgun.pk}/add-profile/"
        soup = BeautifulSoup(client.get(url).content, "html.parser")
        host = soup.select_one('[data-react-name="weapon-profile"]')
        props = json.loads(soup.find(id=host["data-react-props"]).string)
        assert props["staged"]["name"] == "staged"
        assert props["staged"]["checked"] is True

        response = client.post(
            url, {"name": "Hotshot", "price": "5", "staged": "on"}, follow=True
        )

        line = WeaponProfile.objects.get(weapon=lasgun, name="Hotshot")
        assert line.staged is True
        assert "It is staged" in response.content.decode()

    def test_a_lines_own_page_puts_it_live_and_stages_it_again(
        self, client, author, lasgun
    ):
        from n26.library.authoring import add_weapon_profile

        line = stage(add_weapon_profile(lasgun, name="Hotshot", price=5))
        url = f"/n26/authoring/weapon-profiles/{line.pk}/"
        body = client.get(url).content.decode()
        assert badges(body) == ["Staged"]
        assert 'value="put_live"' in body

        client.post(url, {"act": "put_live"})
        assert WeaponProfile.objects.get(pk=line.pk).staged is False
        client.post(url, {"act": "stage"})
        assert WeaponProfile.objects.get(pk=line.pk).staged is True


class TestTheListing:
    def test_a_staged_row_is_badged_and_found_by_the_word(
        self, client, author, default_pack
    ):
        stage(create_weapon("Plasma caliver"))
        create_weapon("Lasgun")
        body = client.get("/n26/authoring/weapon/").content.decode()
        soup = BeautifulSoup(body, "html.parser")
        host = soup.select_one(
            "[data-react-module]:not([data-react-name='quick-switcher']):not([data-react-name='account-menu'])"
        )
        rows = json.loads(soup.find(id=host["data-react-props"]).string)["rows"]
        staged = [row for row in rows if row["staged"]]
        assert [row["label"] for row in staged] == ["Plasma caliver"]
        assert staged[0]["search"] == "plasma caliver staged"
        assert len([row for row in rows if "staged" in row["search"]]) == 1


class TestTheStagedContentPage:
    @pytest.fixture
    def held(self, default_pack):
        return {
            "nomads": stage(create_gang_type("Ash Wastes Nomads")),
            "caliver": stage(create_weapon("Plasma caliver")),
            "lasgun": create_weapon("Lasgun"),
        }

    def test_it_lists_what_is_staged_by_kind(self, client, author, held):
        body = client.get(STAGED_URL).content.decode()
        assert "Gang types" in body
        assert "Weapons" in body
        assert "Ash Wastes Nomads" in body
        assert "Plasma caliver" in body
        assert "Lasgun" not in body
        props = staged_props(client.get(STAGED_URL))
        assert sum(len(group["rows"]) for group in props["groups"]) == 2
        assert props["selected"] == []
        assert "Put everything live" not in body

    def test_each_row_leads_to_its_own_page(self, client, author, held):
        body = client.get(STAGED_URL).content.decode()
        assert f"/n26/authoring/gang-type/{held['nomads'].pk}/" in body

    def test_one_row_can_be_put_live_from_here(self, client, author, held):
        response = client.post(
            STAGED_URL,
            {"act": "put_live", "model": "weapon", "pk": str(held["caliver"].pk)},
            follow=True,
        )
        assert Weapon.objects.get(pk=held["caliver"].pk).staged is False
        assert GangType.objects.get(pk=held["nomads"].pk).staged is True
        body = response.content.decode()
        assert "Plasma caliver is live." in body
        assert "Plasma caliver" not in body.split("is live.", 1)[1]

    def test_a_kind_that_is_not_content_is_refused(self, client, author, held):
        assert (
            client.post(
                STAGED_URL, {"act": "put_live", "model": "contentpack", "pk": "x"}
            ).status_code
            == 404
        )
        assert (
            client.post(
                STAGED_URL, {"act": "put_live", "model": "nonsense", "pk": "x"}
            ).status_code
            == 404
        )

    def test_a_pk_that_names_nothing_staged_is_refused(self, client, author, held):
        """Missing and live rows cannot be released from the staged-content page."""
        for pk in ("x", str(held["lasgun"].pk)):
            response = client.post(
                STAGED_URL, {"act": "put_live", "model": "weapon", "pk": pk}
            )
            assert response.status_code == 404, pk

    def test_with_nothing_staged_it_says_so(self, client, author, default_pack):
        create_weapon("Lasgun")
        body = client.get(STAGED_URL).content.decode()
        assert staged_props(client.get(STAGED_URL))["groups"] == []
        assert "Put everything live" not in body

    def test_it_is_for_staff(self, client, db):
        client.force_login(User.objects.create_user("player"))
        assert client.get(STAGED_URL).status_code == 302
        assert client.get(PUT_LIVE_URL).status_code == 302
        assert client.post(PUT_LIVE_URL, {"selection": ["weapon:x"]}).status_code == 302


class TestPuttingSelectedContentLive:
    @pytest.fixture
    def held(self, default_pack):
        return {
            "nomads": stage(create_gang_type("Ash Wastes Nomads")),
            "caliver": stage(create_weapon("Plasma caliver")),
            "spear": stage(create_weapon("Spear")),
        }

    def test_only_the_selected_content_goes_live(self, client, author, held):
        response = client.post(
            PUT_LIVE_URL,
            {
                "selection": json.dumps(
                    [
                        f"gangtype:{held['nomads'].pk}",
                        f"weapon:{held['caliver'].pk}",
                    ]
                )
            },
            follow=True,
        )
        assert GangType.objects.get(pk=held["nomads"].pk).staged is False
        assert Weapon.objects.get(pk=held["caliver"].pk).staged is False
        assert Weapon.objects.get(pk=held["spear"].pk).staged is True
        body = response.content.decode()
        assert "Put 2 things live." in body

    def test_empty_submission_does_not_release_everything(self, client, author, held):
        response = client.post(PUT_LIVE_URL)
        assert response.status_code == 400
        assert staged_props(response)["errors"] == ["Select content to put live."]
        assert GangType.objects.get(pk=held["nomads"].pk).staged is True
        assert Weapon.objects.filter(staged=True).count() == 2

    def test_errors_keep_valid_selections_and_release_nothing(
        self, client, author, held
    ):
        selected = f"weapon:{held['caliver'].pk}"
        response = client.post(
            PUT_LIVE_URL, {"selection": json.dumps([selected, "weapon:missing"])}
        )
        assert response.status_code == 400
        assert staged_props(response)["selected"] == [selected, "weapon:missing"]
        assert Weapon.objects.filter(staged=True).count() == 2

    def test_get_cannot_release_content(self, client, author, held):
        assert client.get(PUT_LIVE_URL).status_code == 405
        assert Weapon.objects.filter(staged=True).count() == 2

    @pytest.mark.parametrize(
        "selection", ["null", "{}", '"all"', "[1]", "[null]", "not-json"]
    )
    def test_malformed_selection_releases_nothing(
        self, client, author, held, selection
    ):
        response = client.post(PUT_LIVE_URL, {"selection": selection})
        assert response.status_code == 400
        assert Weapon.objects.filter(staged=True).count() == 2

    def test_more_than_a_thousand_entries_fit_in_one_form_field(
        self, client, author, held
    ):
        weapons = [
            create_weapon(f"Bulk weapon {index}", staged=True) for index in range(1001)
        ]
        response = client.post(
            PUT_LIVE_URL,
            {
                "csrfmiddlewaretoken": "token",
                "selection": json.dumps([f"weapon:{weapon.pk}" for weapon in weapons]),
            },
        )
        assert response.status_code == 302
        assert Weapon.objects.filter(staged=True).count() == 2
        assert not Weapon.objects.filter(
            pk__in=[weapon.pk for weapon in weapons], staged=True
        ).exists()

    def test_more_staged_entries_do_not_add_queries(self, client, author, held):
        client.get(STAGED_URL)
        with CaptureQueriesContext(connection) as small:
            client.get(STAGED_URL)
        for index in range(10):
            stage(create_weapon(f"Preview weapon {index}"))
        with CaptureQueriesContext(connection) as large:
            response = client.get(STAGED_URL)
        assert len(large) <= len(small)
        assert (
            sum(len(group["rows"]) for group in staged_props(response)["groups"]) == 13
        )


class TestTheDocumentationPage:
    def test_it_is_listed_and_renders(self, client, author):
        assert (
            "/n26/authoring/docs/staged/"
            in client.get("/n26/authoring/docs/").content.decode()
        )
        body = client.get("/n26/authoring/docs/staged/").content.decode()
        assert "Staging holds back new things" in body
        assert "## What you can stage" not in body
        assert 'data-react-name="authoring-doc"' in body


class TestTheIndex:
    """The library index links to staged content and shows its count."""

    @staticmethod
    def words(body):
        from django.utils.html import strip_tags

        return " ".join(strip_tags(body).split())

    def test_it_counts_what_is_staged(self, client, author, default_pack):
        stage(create_weapon("Plasma caliver"))
        stage(create_weapon("Spear"))
        response = client.get("/n26/authoring/")
        soup = BeautifulSoup(response.content, "html.parser")
        host = soup.find(attrs={"data-react-name": "authoring-index"})
        props = json.loads(soup.find(id=host["data-react-props"]).string)
        assert props["stagedCount"] == 2
        assert any(item["label"] == "Staged content" for item in props["destinations"])
        assert STAGED_URL in response.content.decode()

    def test_with_nothing_staged_it_says_so(self, client, author, default_pack):
        response = client.get("/n26/authoring/")
        soup = BeautifulSoup(response.content, "html.parser")
        host = soup.find(attrs={"data-react-name": "authoring-index"})
        props = json.loads(soup.find(id=host["data-react-props"]).string)
        assert props["stagedCount"] == 0


class TestTheImportPage:
    def test_the_preview_offers_to_stage_what_it_creates_and_does(
        self, client, author, default_pack
    ):
        from n26.library.models import Profile
        from n26.library.standard_content import STANDARD_CONTENT
        from n26.tests.sandbox.test_ingest_page import (
            PREVIEW_URL,
            SHEETS,
            sheet_url,
            upload,
        )

        for item in STANDARD_CONTENT.values():
            item.create()
        for sheet, (text, name) in SHEETS.items():
            client.post(sheet_url(sheet), {"file": upload(text, name)})

        from n26.tests.test_react_helpers import island_props

        props = island_props(client.get(PREVIEW_URL), "authoring-ingest-preview")
        assert props["staged"]["htmlName"] == "staged"
        assert props["staged"]["label"] == "Stage new content"
        assert props["staged"]["checked"] is True

        response = client.post(PREVIEW_URL, {"staged": "on"}, follow=True)

        assert Profile.objects.exists()
        assert not Profile.objects.filter(staged=False).exists()
        assert "New content is staged" in response.content.decode()

    def test_with_the_switch_off_the_import_makes_live_rows(
        self, client, author, default_pack
    ):
        from n26.library.models import Profile
        from n26.library.standard_content import STANDARD_CONTENT
        from n26.tests.sandbox.test_ingest_page import (
            PREVIEW_URL,
            SHEETS,
            sheet_url,
            upload,
        )

        for item in STANDARD_CONTENT.values():
            item.create()
        for sheet, (text, name) in SHEETS.items():
            client.post(sheet_url(sheet), {"file": upload(text, name)})

        client.post(PREVIEW_URL, {})

        assert Profile.objects.exists()
        assert not Profile.objects.filter(staged=True).exists()

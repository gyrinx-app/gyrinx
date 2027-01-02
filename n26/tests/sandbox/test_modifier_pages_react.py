"""Modifier edit and bulk attach pages mount React islands with staff-only props."""

import pytest
from django.contrib.auth.models import User

from n26.library.authoring import (
    attach_modifiers_to,
    create_gang_type,
    create_rule,
    create_subtype,
    ef_adds,
    modifier,
    targets_every_model,
    targets_model,
)
from n26.tests.fixtures import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(client):
    person = User.objects.create_user("author", is_staff=True)
    client.force_login(person)
    return person


class TestModifierEditIsland:
    def test_staff_see_carriers_and_the_settled_composer(
        self, author, client, default_pack
    ):
        mounted = create_subtype("Mounted")
        made = modifier("Grants Mounted", targets_model(), ef_adds(mounted))
        attach_modifiers_to(create_rule("Beast Handler"), [made])
        response = client.get(f"/n26/authoring/modifiers/{made.pk}/")
        props = island_props(response.content, "modifier-edit")
        assert props["submitLabel"] == "Save changes"
        assert props["name"]["value"] == "Grants Mounted"
        assert props["carriers"][0]["label"] == "Beast Handler"
        assert props["whoCard"]["label"] == "The model carrying it"
        assert props["action"] == f"/n26/authoring/modifiers/{made.pk}/"

    def test_a_failed_save_keeps_the_condition_query(
        self, author, client, default_pack
    ):
        mounted = create_subtype("Mounted")
        made = modifier("Grants Mounted", targets_model(), ef_adds(mounted))
        address = f"/n26/authoring/modifiers/{made.pk}/?chips=1"
        page = client.get(address)
        props = island_props(page.content, "modifier-edit")
        assert props["action"] == address
        modifier("Taken", targets_model(), ef_adds(mounted))
        response = client.post(
            address,
            {
                "name": "Taken",
                "what-thing_kind": "subtype",
                "what-thing_subtype": str(mounted.pk),
                "conditions-TOTAL_FORMS": "1",
                "conditions-INITIAL_FORMS": "0",
                "conditions-MIN_NUM_FORMS": "0",
                "conditions-MAX_NUM_FORMS": "1000",
                "conditions-0-kind": "has_subtypes",
            },
        )
        assert response.status_code == 200
        failed = island_props(response.content, "modifier-edit")
        assert failed["action"] == address
        assert "chips=2" in failed["addConditionHref"]

    def test_a_player_cannot_open_the_edit_page(self, client, default_pack):
        made = modifier(
            "Grants Mounted", targets_model(), ef_adds(create_subtype("Mounted"))
        )
        client.force_login(User.objects.create_user("player"))
        assert client.get(f"/n26/authoring/modifiers/{made.pk}/").status_code == 302

    def test_an_invalid_edit_returns_the_name_error(self, author, client, default_pack):
        mounted = create_subtype("Mounted")
        made = modifier("Grants Mounted", targets_model(), ef_adds(mounted))
        modifier("Taken", targets_model(), ef_adds(mounted))
        response = client.post(
            f"/n26/authoring/modifiers/{made.pk}/",
            {
                "name": "Taken",
                "what-thing_kind": "subtype",
                "what-thing_subtype": str(mounted.pk),
                "conditions-TOTAL_FORMS": "0",
                "conditions-INITIAL_FORMS": "0",
                "conditions-MIN_NUM_FORMS": "0",
                "conditions-MAX_NUM_FORMS": "1000",
            },
        )
        assert response.status_code == 200
        props = island_props(response.content, "modifier-edit")
        assert props["name"]["errors"]
        made.refresh_from_db()
        assert made.name == "Grants Mounted"


class TestAttachModifierIsland:
    def test_staff_see_the_selection_and_every_modifier(
        self, author, client, default_pack
    ):
        grant = modifier(
            "Everyone is Agile",
            targets_every_model(),
            ef_adds(create_subtype("Agile")),
        )
        escher = create_gang_type("Escher")
        goliath = create_gang_type("Goliath")
        response = client.get(
            "/n26/authoring/gang-type/attach-modifier/",
            {"pk": [str(escher.pk), str(goliath.pk)]},
        )
        props = island_props(response.content, "attach-modifier")
        assert props["submitLabel"] == "Attach to 2 gang types"
        assert {row["label"] for row in props["rows"]} == {"Escher", "Goliath"}
        assert any(modifier["pk"] == str(grant.pk) for modifier in props["modifiers"])
        assert props["pks"] == [str(escher.pk), str(goliath.pk)] or set(
            props["pks"]
        ) == {str(escher.pk), str(goliath.pk)}

    def test_a_player_cannot_open_the_attach_page(self, client, default_pack):
        create_gang_type("Escher")
        client.force_login(User.objects.create_user("player"))
        assert (
            client.get("/n26/authoring/gang-type/attach-modifier/").status_code == 302
        )

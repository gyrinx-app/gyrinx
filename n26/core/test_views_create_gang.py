"""Gang founding type cards retain the selected type and optional artwork.

The create page posts the selected type ID. The island receives the same
choices the form will accept.
"""

import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse

from n26.core.models import Gang
from n26.library.models import GangType
from n26.tests.test_react_helpers import founding_key, island_props

pytestmark = pytest.mark.django_db

#: Stand-in artwork, the shape of a file an author uploads: one <svg> drawn in
#: a single colour. The path is distinctive so a test can look for it.
ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12">'
    '<path d="M2 2h8v8H2Z"/></svg>'
)


#: What <c-n26.flair-link> wraps a badge in. Counting these counts the badges
#: actually drawn, which is the only way to tell "no artwork" from "an empty
#: box where the artwork would go".
_FLAIR_WRAPPER = 'class="ml-[0.25em] n26-icon-inline'


def _types(response):
    """Gang-type cards embedded for the create-gang island."""
    return island_props(response, "create-gang")["gangTypes"]


def _checked(response, pk):
    """Whether the card for ``pk`` is the one the form will submit."""
    return next(
        card["checked"] for card in _types(response) if card["value"] == str(pk)
    )


def _paths(node):
    """Path data in an allowlisted artwork tree."""
    if not isinstance(node, dict):
        return []
    found = []
    drawn = node.get("props", {}).get("d")
    if drawn:
        found.append(drawn)
    for child in node.get("children") or []:
        found.extend(_paths(child))
    return found


@pytest.fixture
def tester(db):
    """The signed-in person these tests look at the app as."""
    return User.objects.create_user("player")


@pytest.fixture(autouse=True)
def clean_artwork_cache():
    """Artwork is cached twice over — the source against the object it
    was read from, the cleaned markup against a hash of that source —
    and the cache outlives a test. Two tests using the same drawing
    would otherwise share an entry and the second would prove nothing."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def drawn(db, store_artwork):
    return GangType.objects.create(
        name="Goliath",
        icon_url=store_artwork(ICON, "goliath.svg"),
        starting_credits=1000,
    )


@pytest.fixture
def undrawn(db):
    return GangType.objects.create(name="Underhive Outcasts")


class TestPickingATypeFromTheGrid:
    """One radio per type, sharing a name, submitting with the form."""

    def test_the_island_carries_the_form_the_page_posts(self, client, tester, drawn):
        client.force_login(tester)
        props = island_props(client.get(reverse("n26-create-gang")), "create-gang")

        assert props["action"] == reverse("n26-create-gang")
        assert props["submitLabel"] == "Create gang"
        assert props["csrfToken"]
        assert props["name"] == {
            "label": "Gang name",
            "description": "You can change this later.",
            "errors": [],
            "value": "",
        }
        assert props["startingCredits"]["value"] == ""
        assert (
            props["startingCredits"]["description"]
            == "Choose a gang type to see its budget."
        )
        assert props["colour"]["description"] == (
            "Shown next to the gang's name wherever it is listed."
        )
        assert props["gangType"]["label"] == "Gang type"
        assert props["gangType"]["errors"] == []

    def test_every_type_is_a_radio_on_the_page(self, client, tester, drawn, undrawn):
        client.force_login(tester)
        response = client.get(reverse("n26-create-gang"))
        offered = {card["value"] for card in _types(response)}

        assert str(drawn.pk) in offered
        assert str(undrawn.pk) in offered
        assert '<select id="gang-type"' not in response.content.decode()

    def test_no_dropdown_is_left_behind(self, client, tester, drawn):
        """The select the grid replaced would still submit if it were
        drawn as well, and two controls for one field is how a form comes
        to disagree with itself."""
        client.force_login(tester)
        body = client.get(reverse("n26-create-gang")).content.decode()
        assert '<select id="gang-type"' not in body

    def test_clicking_create_founds_a_gang_of_the_type_that_was_ticked(
        self, client, tester, drawn, undrawn
    ):
        client.force_login(tester)
        response = client.post(
            reverse("n26-create-gang"),
            {
                "request_key": founding_key(client),
                "name": "Rust in Peace",
                "gang_type": str(undrawn.pk),
                "starting_credits": "",
                "colour": "",
            },
        )

        assert response.status_code == 302
        gang = Gang.objects.get(name="Rust in Peace")
        assert gang.gang_type == undrawn

    def test_a_type_that_is_not_offered_is_refused(self, client, tester, drawn):
        """The grid is drawn from the field's own queryset, so a value
        posted from anywhere else is a validation error and not a gang."""
        client.force_login(tester)
        response = client.post(
            reverse("n26-create-gang"),
            {
                "request_key": founding_key(client),
                "name": "Nowhere Gang",
                "gang_type": "01JQZ0000000000000000000000",
                "starting_credits": "",
                "colour": "",
            },
        )

        assert response.status_code == 200
        assert not Gang.objects.filter(name="Nowhere Gang").exists()

    def test_a_colour_outside_the_palette_is_refused(self, client, tester, drawn):
        """The picker offers only the palette, so only a hand-made request
        can send anything else. It founds no gang."""
        client.force_login(tester)
        response = client.post(
            reverse("n26-create-gang"),
            {
                "request_key": founding_key(client),
                "name": "Poisoned Paint",
                "gang_type": str(drawn.pk),
                "starting_credits": "",
                "colour": "red; background-image: url(x)",
            },
        )

        assert response.status_code == 200
        assert "colour" in response.context["form"].errors
        props = island_props(response, "create-gang")
        assert props["colour"]["errors"] == ["Choose one of the colours shown."]
        assert props["name"]["value"] == "Poisoned Paint"
        assert not Gang.objects.filter(name="Poisoned Paint").exists()

    def test_a_failed_submit_comes_back_with_the_pick_still_made(
        self, client, tester, drawn, undrawn
    ):
        """The name is required; getting it wrong must not also cost the
        reader the choice they had already made."""
        client.force_login(tester)
        response = client.post(
            reverse("n26-create-gang"),
            {
                "request_key": founding_key(client),
                "name": "",
                "gang_type": str(drawn.pk),
                "starting_credits": "425",
                "colour": "",
            },
        )

        assert _checked(response, drawn.pk)
        assert not _checked(response, undrawn.pk)
        assert (
            island_props(response, "create-gang")["startingCredits"]["value"] == "425"
        )

    def test_the_budget_a_type_founds_with_is_on_its_card(
        self, client, tester, drawn, undrawn
    ):
        """And a type that states no budget says nothing, rather than
        claiming a number it does not have."""
        zero = GangType.objects.create(name="Scavengers", starting_credits=0)
        client.force_login(tester)
        cards = {
            card["value"]: card
            for card in _types(client.get(reverse("n26-create-gang")))
        }
        assert cards[str(drawn.pk)]["description"] == "Founding budget 1,000¢"
        assert cards[str(drawn.pk)]["foundingBudget"] == 1000
        assert cards[str(zero.pk)]["foundingBudget"] == 0
        assert cards[str(undrawn.pk)]["description"] == ""
        assert cards[str(undrawn.pk)]["foundingBudget"] is None

    @pytest.mark.parametrize(
        "default, submitted, expected",
        [
            (1000, "", 1000),
            (0, "", 0),
            (None, "", None),
            (1000, "0", 0),
            (1000, "425", 425),
        ],
    )
    def test_only_a_blank_budget_uses_the_type_default(
        self, client, tester, default, submitted, expected
    ):
        gang_type = GangType.objects.create(name="Scavengers", starting_credits=default)
        client.force_login(tester)
        response = client.post(
            reverse("n26-create-gang"),
            {
                "request_key": founding_key(client),
                "name": "Rust in Peace",
                "gang_type": str(gang_type.pk),
                "starting_credits": submitted,
            },
        )

        assert response.status_code == 302
        gang = Gang.objects.get(owner=tester, name="Rust in Peace")
        assert gang.starting_credits == expected
        assert gang.credits == (expected or 0)


class TestATypeAnAuthorHasTurnedOff:
    """``foundable`` narrows the create screen and nothing else.

    A gang type exists for two reasons that are not the same: a player picks
    it when founding, and a gang already carries it. An author who decides
    nobody should found one of these is answering only the first.
    """

    @pytest.fixture
    def shut(self, db):
        return GangType.objects.create(name="Brutes", foundable=False)

    def test_a_type_says_nothing_and_is_foundable(self, drawn, undrawn):
        """The switch has to be thrown deliberately: every type written
        before anyone could turn one off stays on the screen."""
        assert drawn.foundable is True
        assert undrawn.foundable is True

    def test_it_is_not_one_of_the_cards(self, client, tester, undrawn, shut):
        client.force_login(tester)
        response = client.get(reverse("n26-create-gang"))
        offered = {card["value"] for card in _types(response)}

        assert str(undrawn.pk) in offered
        assert str(shut.pk) not in offered
        assert "Brutes" not in response.content.decode()

    def test_an_archived_type_is_not_offered_either(self, client, tester, undrawn):
        """Archiving is an author's soft delete: it takes nothing back from
        a gang that already has the type, and it stops offering the type to
        a new one — the same narrowing as the foundable switch, and the
        same refusal if the id is typed."""
        gone = GangType.objects.create(name="Corpse Grinder Cults")
        gone.archive()
        client.force_login(tester)
        response = client.get(reverse("n26-create-gang"))
        offered = {card["value"] for card in _types(response)}
        assert str(undrawn.pk) in offered
        assert "Corpse Grinder Cults" not in response.content.decode()

        response = client.post(
            reverse("n26-create-gang"),
            {
                "request_key": founding_key(client),
                "name": "Meat Market",
                "gang_type": str(gone.pk),
                "starting_credits": "",
                "colour": "",
            },
        )

        assert response.status_code == 200
        assert not Gang.objects.filter(name="Meat Market").exists()

    def test_posting_its_id_founds_nothing(self, client, tester, undrawn, shut):
        """A card that is not drawn is still an id someone can type, so
        the refusal has to be in the form and not only in the grid."""
        client.force_login(tester)
        response = client.post(
            reverse("n26-create-gang"),
            {
                "request_key": founding_key(client),
                "name": "Meat Market",
                "gang_type": str(shut.pk),
                "starting_credits": "",
                "colour": "",
            },
        )

        assert response.status_code == 200
        assert not Gang.objects.filter(name="Meat Market").exists()
        assert "not a gang type you can found" in response.content.decode()

    def test_a_gang_that_is_already_one_carries_on(self, client, tester, store_artwork):
        """Turning a type off takes it off one screen. A gang founded
        while it was on keeps its sheet, its name and its badge."""
        shut = GangType.objects.create(
            name="Brutes",
            foundable=False,
            icon_url=store_artwork(ICON, "brutes.svg"),
        )
        gang = Gang.objects.create(
            name="Rust in Peace",
            owner=tester,
            gang_type=shut,
            starting_credits=1000,
            credits=1000,
        )

        client.force_login(tester)
        sheet = client.get(reverse("n26-gang", args=[gang.pk]))
        listing = client.get(reverse("n26-gangs")).content.decode()

        assert sheet.status_code == 200
        body = sheet.content.decode()
        assert "Brutes" in body
        assert 'd="M2 2h8v8H2Z"' in body
        assert "Brutes" in listing


class TestTheBadgeOnTheGrid:
    def test_a_type_with_artwork_draws_it(self, client, tester, drawn):
        client.force_login(tester)
        card = next(
            card
            for card in _types(client.get(reverse("n26-create-gang")))
            if card["value"] == str(drawn.pk)
        )
        assert _paths(card["icon"]) == ["M2 2h8v8H2Z"]

    def test_a_type_without_artwork_holds_no_space(
        self, client, tester, drawn, undrawn
    ):
        """A type with no artwork gets no icon, so its name keeps the same
        left edge as the names that do have a mark."""
        client.force_login(tester)
        cards = {
            card["value"]: card
            for card in _types(client.get(reverse("n26-create-gang")))
        }
        assert cards[str(drawn.pk)]["icon"] is not None
        assert cards[str(undrawn.pk)]["icon"] is None

    def test_hostile_artwork_never_reaches_the_page(
        self, client, tester, store_artwork
    ):
        """Artwork is a file an author uploaded and storage handed back.
        It is cleaned where it is drawn, so a page cannot forget to."""
        trouble = GangType.objects.create(
            name="Trouble",
            icon_url=store_artwork(
                '<svg viewBox="0 0 8 8"><script>fetch("//evil.example")</script>'
                '<path d="M0 0" onclick="steal()"/></svg>',
                "trouble.svg",
            ),
        )
        client.force_login(tester)
        response = client.get(reverse("n26-create-gang"))
        body = response.content.decode()

        assert "evil.example" not in body
        assert "steal()" not in body
        assert "onclick" not in body
        # The drawing itself still arrives — cleaning is not refusing.
        card = next(
            card for card in _types(response) if card["value"] == str(trouble.pk)
        )
        assert _paths(card["icon"]) == ["M0 0"]


class TestTheBadgeEverywhereElse:
    """The same drawing, wherever a gang type is named."""

    @pytest.fixture
    def gangs(self, tester, drawn, undrawn):
        for name, type_ in (("Rust in Peace", drawn), ("Sump City Rats", undrawn)):
            Gang.objects.create(
                name=name,
                owner=tester,
                gang_type=type_,
                starting_credits=1000,
                credits=1000,
            )

    def test_on_the_gangs_page(self, client, tester, gangs):
        client.force_login(tester)
        response = client.get(reverse("n26-gangs"))
        body = response.content.decode()
        assert body.count('d="M2 2h8v8H2Z"') == 1
        assert body.count(_FLAIR_WRAPPER) == 1
        rows = {
            row["name"]: row for row in island_props(response, "gang-index")["rows"]
        }
        assert _paths(rows["Rust in Peace"]["artwork"]) == ["M2 2h8v8H2Z"]
        assert rows["Sump City Rats"]["artwork"] is None

    def test_on_the_dashboard(self, client, tester, gangs):
        client.force_login(tester)
        body = client.get(reverse("n26-dashboard")).content.decode()
        assert 'd="M2 2h8v8H2Z"' in body

    def test_on_the_gang_sheet(self, client, tester, drawn, undrawn):
        """The sheet's lead is the type, so the badge sits there. The gang
        with no artwork gets a lead that is the bare name, not a gap."""
        with_art = Gang.objects.create(
            name="Rust in Peace",
            owner=tester,
            gang_type=drawn,
            starting_credits=1000,
            credits=1000,
        )
        without = Gang.objects.create(
            name="Sump City Rats",
            owner=tester,
            gang_type=undrawn,
            starting_credits=1000,
            credits=1000,
        )

        client.force_login(tester)
        drawn_body = client.get(
            reverse("n26-gang", args=[with_art.pk])
        ).content.decode()
        plain_body = client.get(reverse("n26-gang", args=[without.pk])).content.decode()

        # The drawer lists both gangs on either page, so it draws the badge
        # once whichever sheet is open. The lead is the second one.
        assert drawn_body.count('d="M2 2h8v8H2Z"') == 2
        assert plain_body.count('d="M2 2h8v8H2Z"') == 1
        assert "Underhive Outcasts" in plain_body

    def test_and_in_the_navigation_drawer(self, client, tester, gangs):
        """The drawer is on every page of the edition, so the count is
        two on a page that also lists the gang: once in the drawer, once
        in the row."""
        client.force_login(tester)
        body = client.get(reverse("n26-gangs")).content.decode()
        assert body.count("Rust in Peace") >= 2

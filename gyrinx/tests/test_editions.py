"""Edition cookies, root redirects and navigation on shared pages."""

from datetime import date

import pytest

from gyrinx.editions import COOKIE_NAME
from gyrinx.site.models import ChangelogEntry

pytestmark = pytest.mark.django_db


def remembered(response):
    """The edition the response asks the browser to remember, if it asks."""
    morsel = response.cookies.get(COOKIE_NAME)
    return morsel.value if morsel else None


@pytest.mark.parametrize("edition", [None, "n23", "n26"])
def test_logged_out_home_always_uses_n26(client, edition):
    if edition:
        client.cookies[COOKIE_NAME] = edition
    response = client.get("/")
    assert response.status_code == 200
    templates = {template.name for template in response.templates}
    assert "n26/layouts/base.html" in templates
    assert "core/index.html" not in templates
    assert "core/layouts/base.html" not in templates
    assert remembered(response) is None
    assert b"n26-bevelled-card" in response.content
    assert b"Build and manage your gangs" in response.content


def test_public_home_shows_three_latest_live_updates(client):
    for day in range(1, 6):
        ChangelogEntry.objects.create(
            date=date(2026, 1, day), title=f"Release {day}", archived=day == 5
        )
    html = client.get("/").content.decode()
    assert html.index("Release 4") < html.index("Release 3") < html.index("Release 2")
    assert "Release 1" not in html
    assert "Release 5" not in html


def test_a_classic_address_is_remembered(client, user):
    client.force_login(user)
    assert remembered(client.get("/n23/lists/")) == "n23"


def test_an_n26_address_is_remembered(client, user):
    client.force_login(user)
    assert remembered(client.get("/n26/")) == "n26"


def test_a_shared_page_leaves_the_memory_alone(client, user):
    """Shared pages preserve the remembered edition."""
    client.force_login(user)
    client.cookies[COOKIE_NAME] = "n26"
    response = client.get("/notifications/")
    assert response.status_code == 200
    assert COOKIE_NAME not in response.cookies


def test_the_memory_is_not_rewritten_when_it_already_says_so(client, user):
    """Avoid redundant Set-Cookie headers when the edition already matches."""
    client.force_login(user)
    client.cookies[COOKIE_NAME] = "n23"
    assert COOKIE_NAME not in client.get("/").cookies


def test_the_root_sends_an_n26_reader_back_to_n26(client, user):
    client.force_login(user)
    client.cookies[COOKIE_NAME] = "n26"
    response = client.get("/")
    assert response.status_code == 302
    assert response["Location"] == "/n26/"
    # Root responses depend on the edition cookie.
    assert "Cookie" in response.get("Vary", "")


def test_the_root_stays_put_for_a_classic_reader(client, user):
    client.force_login(user)
    client.cookies[COOKIE_NAME] = "n23"
    assert client.get("/").status_code == 200


def test_a_reader_with_no_memory_is_sent_to_n26(client, user):
    """Signup and login land on `/` with no edition cookie."""
    client.force_login(user)
    response = client.get("/")
    assert response.status_code == 302
    assert response["Location"] == "/n26/"
    assert "Cookie" in response.get("Vary", "")


def test_a_cookie_naming_no_edition_is_ignored(client, user):
    """Ignore unknown edition cookies when choosing the root destination."""
    client.force_login(user)
    client.cookies[COOKIE_NAME] = "n99"
    response = client.get("/")
    assert response.status_code == 302
    assert response["Location"] == "/n26/"


def test_saying_so_explicitly_is_how_a_reader_leaves_n26(client, user):
    """Use an explicit root choice to return from N26 to N23."""
    client.force_login(user)
    client.cookies[COOKIE_NAME] = "n26"
    response = client.get("/?edition=n23")
    assert response.status_code == 302
    assert remembered(response) == "n23"
    assert client.get("/").status_code == 200


def test_the_choice_does_not_stay_in_the_address(client, user):
    """Remove the edition instruction before the URL can be bookmarked or shared."""
    client.force_login(user)
    client.cookies[COOKIE_NAME] = "n26"
    response = client.get("/?edition=n23")
    assert response.status_code == 302
    assert response["Location"] == "/"


def test_the_rest_of_the_address_survives_the_choice_being_taken_out(client, user):
    client.force_login(user)
    response = client.get("/?edition=n23&q=ashen")
    assert response.status_code == 302
    assert response["Location"] == "/?q=ashen"


def test_the_word_edition_is_only_the_sites_at_the_root(client, user):
    """Interpret the edition parameter only at the site root, preserving page-specific uses elsewhere."""
    client.force_login(user)
    client.cookies[COOKIE_NAME] = "n26"
    response = client.get("/notifications/?edition=n23")
    assert response.status_code == 200
    assert COOKIE_NAME not in response.cookies


def test_the_choice_lands_somewhere_rather_than_bouncing_for_ever(client, user):
    """An explicit edition choice must resolve without a redirect loop."""
    client.force_login(user)
    client.cookies[COOKIE_NAME] = "n26"
    assert client.get("/?edition=n23", follow=True).status_code == 200


def test_a_visitor_is_neither_remembered_nor_redirected(client):
    """Anonymous readers receive neither an edition cookie nor an edition redirect."""
    client.cookies[COOKIE_NAME] = "n26"
    response = client.get("/")
    assert response.status_code == 200
    assert COOKIE_NAME not in response.cookies


@pytest.mark.parametrize(
    ("cookie", "edition", "classic_override"),
    [("n26", "n26", True), (None, "n26", True), ("n23", "n23", False)],
)
def test_a_shared_page_follows_the_remembered_edition(
    client, user, cookie, edition, classic_override
):
    """The classic link names n23 only when the shared page is remembering n26.

    Without that parameter the root sends the reader straight back.
    """
    client.force_login(user)
    if cookie:
        client.cookies[COOKIE_NAME] = cookie
    response = client.get("/notifications/")
    body = response.content.decode()
    assert response.context["request"].edition == edition
    assert 'aria-label="Edition"' in body
    assert ('href="/?edition=n23"' in body) is classic_override
    if edition == "n26":
        assert 'href="/n26/"' in body


TELEPORT = '<template x-teleport="body">'


def nav_drawer(body):
    """The site navigation drawer, excluding the noscript fallback links."""
    header = body[body.index("<header") : body.index("</header>")]
    start = header.index(TELEPORT)
    return header[start : header.index("</template>", start)]


@pytest.mark.parametrize(
    ("edition", "expected", "unexpected"),
    [
        (
            "n26",
            ('href="/n26/gangs/"', "Scenario generator"),
            ('href="/n23/lists/"', "Customisation"),
        ),
        (
            "n23",
            ('href="/n23/lists/"', 'href="/n23/campaigns/"', "Customisation"),
            ("Scenario generator", 'href="/n26/gangs/"'),
        ),
    ],
)
def test_a_shared_page_drawer_matches_the_selected_edition_homepage(
    client, user, edition, expected, unexpected
):
    """Notifications and other shared pages use the selected edition's home menu."""
    client.force_login(user)
    client.cookies[COOKIE_NAME] = edition
    drawer = nav_drawer(client.get("/notifications/").content.decode())
    for marker in expected:
        assert marker in drawer
    for marker in unexpected:
        assert marker not in drawer

"""The Share button on the gang sheet.

<c-n26.share> is a link to the page itself, so it works with no script.
React takes the click once it has mounted. The edit page carries none.
"""

import json

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.template import Context, Template
from django.urls import reverse
from django_cotton.compiler_regex import CottonCompiler

from n26.core.models import Gang
from n26.core.templatetags.share import share_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(db):
    return User.objects.create_user("player")


@pytest.fixture
def gang(gang_type, owner):
    return Gang.objects.create(
        name="The Ashen Choir",
        owner=owner,
        gang_type=gang_type,
        starting_credits=1000,
        credits=340,
    )


def share_host(body, url):
    """Return the host, props and fallback link sharing url, or None."""
    soup = BeautifulSoup(body, "html.parser")
    for host in soup.select("[data-react-fallback]"):
        props_tag = soup.find(id=host.get("data-react-props"))
        if props_tag is None or not props_tag.string:
            continue
        props = json.loads(props_tag.string)
        link = host.find("a", href=url)
        if props.get("url") == url and link is not None:
            return host, props, link
    return None


def render_share(source: str, **context) -> str:
    return Template(CottonCompiler().process(source)).render(Context(context))


def test_share_props_keep_the_link_and_known_button_shape():
    assert share_props(url="/sheet/", message="Copied.", size="sm", variant="text") == {
        "url": "/sheet/",
        "label": "Share",
        "compact": True,
        "message": "Copied.",
        "size": "sm",
        "variant": "text",
    }
    assert share_props(url=None, message=None, size="huge", variant="nope") == {
        "url": "",
        "label": "Share",
        "compact": True,
        "message": "Link copied.",
        "size": "xs",
        "variant": "ghost",
    }


def test_an_interpolated_query_string_reaches_the_island_and_the_link():
    html = render_share(
        '<c-n26.share url="{{ share_url }}" message="{{ note }}" label="{{ label }}" />',
        share_url="/n26/scenarios/?crew=1&pets=2",
        note="Copied & sent.",
        label="Share O'Brien",
    )
    soup = BeautifulSoup(html, "html.parser")
    host = soup.select_one("[data-react-name='share']")
    assert host is not None
    props = json.loads(soup.find(id=host["data-react-props"]).string)
    assert props["url"] == "/n26/scenarios/?crew=1&pets=2"
    assert props["message"] == "Copied & sent."
    assert props["label"] == "Share O'Brien"
    assert host.find("a")["href"] == "/n26/scenarios/?crew=1&pets=2"


def test_a_bound_query_string_is_not_decoded_twice():
    html = render_share(
        '<c-n26.share :url="share_url" :query_keys="keys" />',
        share_url="/n26/scenarios/?label=rock&amp;roll&pets=2",
        keys=["pets"],
    )
    soup = BeautifulSoup(html, "html.parser")
    host = soup.select_one("[data-react-name='share']")
    assert host is not None
    props = json.loads(soup.find(id=host["data-react-props"]).string)
    assert props["queryKeys"] == ["pets"]
    assert props["url"] == "/n26/scenarios/?label=rock&amp;roll&pets=2"
    assert host.find("a")["href"] == "/n26/scenarios/?label=rock&amp;roll&pets=2"


def test_a_visitor_gets_a_share_link_to_the_sheet(client, gang):
    url = reverse("n26-gang", args=[gang.pk])

    body = client.get(url).content.decode()
    found = share_host(body, url)

    assert found is not None
    _, _, link = found
    assert link["aria-label"] == "Share"


def test_the_edit_page_has_no_share_button(client, owner, gang):
    client.force_login(owner)

    body = client.get(reverse("n26-edit-gang", args=[gang.pk])).content.decode()

    assert 'data-react-name="share"' not in body

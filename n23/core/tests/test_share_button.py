"""The Share button on the gang and campaign pages.

The control is a link to the page itself, so it works with no script; the
[data-share-url] hook is what index.js takes over. Edit and print pages
carry none. An unlisted gang uses a different copied message from a public
one.
"""

import re

import pytest
from django.urls import reverse


def share_link(body, url):
    """The <a> carrying data-share-url for `url`, or None."""
    match = re.search(rf'<a\s[^>]*data-share-url="{re.escape(url)}"[^>]*>', body)
    return match.group(0) if match else None


def share_message(body):
    """Text shown after the link is copied, from the share control."""
    match = re.search(r"data-share-message[^>]*>([^<]*)</span>", body)
    return match.group(1).strip() if match else None


def assert_share_points_at(body, url):
    link = share_link(body, url)
    assert link is not None
    assert f'href="{url}"' in link


@pytest.mark.django_db
def test_public_gang_share_points_at_the_gang(client, user, make_list):
    lst = make_list("Sump Rats", public=True)
    url = reverse("core:list", args=[lst.id])

    visitor = client.get(url).content.decode()
    client.force_login(user)
    owner = client.get(url).content.decode()

    assert_share_points_at(visitor, url)
    assert_share_points_at(owner, url)


@pytest.mark.django_db
def test_unlisted_gang_share_message_differs_from_public(client, user, make_list):
    public = make_list("Sump Rats", public=True)
    unlisted = make_list("Pit Kings", public=False)
    client.force_login(user)

    public_body = client.get(reverse("core:list", args=[public.id])).content.decode()
    unlisted_url = reverse("core:list", args=[unlisted.id])
    unlisted_body = client.get(unlisted_url).content.decode()

    assert_share_points_at(unlisted_body, unlisted_url)
    public_message = share_message(public_body)
    unlisted_message = share_message(unlisted_body)
    assert public_message
    assert unlisted_message
    assert unlisted_message != public_message


@pytest.mark.django_db
def test_gang_edit_page_has_no_share_button(client, user, make_list):
    lst = make_list("Sump Rats", public=True)
    client.force_login(user)

    body = client.get(reverse("core:list-edit", args=[lst.id])).content.decode()

    assert "data-share-url" not in body


@pytest.mark.django_db
def test_gang_share_link_carries_a_card_override(
    client, user, make_list, make_list_fighter
):
    """A ?set_<fighter_id>= address shows a particular card for that fighter
    and is meant to be passed around, so the share link keeps it."""
    lst = make_list("Sump Rats", public=True)
    fighter = make_list_fighter(lst, "Vex")
    client.force_login(user)
    url = reverse("core:list", args=[lst.id])
    shared = f"{url}?set_{fighter.id}=default"

    body = client.get(shared).content.decode()

    assert_share_points_at(body, shared)


@pytest.mark.django_db
def test_gang_share_link_drops_other_query_noise(client, user, make_list):
    """Only the card overrides travel; a flash marker or an unknown key
    is not part of the share link."""
    lst = make_list("Sump Rats", public=True)
    client.force_login(user)
    url = reverse("core:list", args=[lst.id])

    body = client.get(f"{url}?flash=abc&set_nonsense=1").content.decode()

    assert_share_points_at(body, url)


@pytest.mark.django_db
def test_gang_print_page_has_no_share_button(client, user, make_list):
    """The printable sheet renders the same include with print set, and a
    share link on paper is a link to nowhere."""
    lst = make_list("Sump Rats", public=True)
    client.force_login(user)

    body = client.get(reverse("core:list-print", args=[lst.id])).content.decode()

    assert "data-share-url" not in body


@pytest.mark.django_db
def test_public_campaign_share_points_at_the_campaign(client, user, make_campaign):
    campaign = make_campaign("Dust Falls", public=True)
    url = reverse("core:campaign", args=[campaign.id])

    visitor = client.get(url).content.decode()
    client.force_login(user)
    owner = client.get(url).content.decode()

    assert_share_points_at(visitor, url)
    assert_share_points_at(owner, url)


@pytest.mark.django_db
def test_campaign_edit_page_has_no_share_button(client, user, make_campaign):
    campaign = make_campaign("Dust Falls", public=True)
    client.force_login(user)

    body = client.get(
        reverse("core:campaign-edit", args=[campaign.id])
    ).content.decode()

    assert "data-share-url" not in body

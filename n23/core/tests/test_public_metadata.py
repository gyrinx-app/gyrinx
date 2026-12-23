"""Search and link previews on the public N23 detail pages."""

import json

import pytest
from bs4 import BeautifulSoup
from django.db import connection
from django.test.utils import CaptureQueriesContext

from gyrinx.pages.models import PublicPageSnapshot
from n23.core.models import List

pytestmark = pytest.mark.django_db
ORIGIN = "https://gyrinx.example.org"


@pytest.fixture(autouse=True)
def canonical_origin(settings):
    settings.BASE_URL = ORIGIN


def head(response):
    assert response.status_code == 200
    return BeautifulSoup(response.content, "html.parser").head


def public_metadata(response, page):
    tags = head(response)
    assert not tags.select('meta[name="robots"]')
    [canonical] = tags.select('link[rel="canonical"]')
    [description] = tags.select('meta[name="description"]')
    [script] = tags.select('script[type="application/ld+json"]')
    data = json.loads(script.string)
    og = {tag["property"]: tag["content"] for tag in tags.select("meta[property]")}
    assert data["@type"] == "WebPage"
    assert (
        data["url"]
        == canonical["href"]
        == og["og:url"]
        == ORIGIN + page.get_absolute_url()
    )
    assert data["name"] == og["og:title"]
    assert tags.title.get_text(strip=True) == data["name"] + " | Gyrinx"
    assert data["description"] == description["content"] == og["og:description"]
    assert tags.select_one('meta[name="twitter:card"]')["content"] == "summary"
    return data


@pytest.mark.parametrize("kind", ["gang", "campaign"])
def test_detail_metadata_matches_on_first_and_cached_visits_and_variants(
    kind, client, make_campaign, make_list, user
):
    name = 'Ash & "Dust" </script><script>test()</script>'
    if kind == "gang":
        page = make_list(name, notes="Private scratchpad", narrative="Long gang lore")
    else:
        page = make_campaign(name, narrative="Long campaign narrative")
    url = page.get_absolute_url()
    first = public_metadata(client.get(url), page)
    assert name in first["name"] and f"Necromunda {kind}" in first["name"]
    assert PublicPageSnapshot.objects.filter(object_id=page.pk).exists()
    with CaptureQueriesContext(connection) as queries:
        cached = client.get(url)
    assert public_metadata(cached, page) == first
    assert not any('FROM "content_contenthouse"' in q["sql"] for q in queries)
    variant = client.get(url, {"sort": "name", "group": "0"})
    assert public_metadata(variant, page) == first
    client.force_login(user)
    signed_in = client.get(url)
    assert public_metadata(signed_in, page) == first
    for text in (
        user.username,
        "Private scratchpad",
        "Long gang lore",
        "Long campaign narrative",
    ):
        assert text not in json.dumps(first)


def test_gang_description_tracks_house_and_rating(client, make_list):
    gang = make_list("Ash hounds")
    url = gang.get_absolute_url()
    first = public_metadata(client.get(url), gang)
    assert gang.content_house.name in first["description"]
    gang.content_house.name = "House Escher"
    gang.content_house.save()
    List.objects.filter(pk=gang.pk).update(rating_current=975)
    for _ in range(2):
        current = public_metadata(client.get(url), gang)
        assert "House Escher" in current["description"]
        assert "975¢" in current["description"]


def test_campaign_uses_plain_text_summary_and_falls_back_when_empty(
    client, make_campaign
):
    campaign = make_campaign(
        "Dust falls",
        summary="<p>Fight for <strong>water</strong> &amp; fuel.</p>",
    )
    url = campaign.get_absolute_url()
    assert (
        public_metadata(client.get(url), campaign)["description"]
        == "Fight for water & fuel."
    )
    campaign.summary = "<p>&nbsp;</p>"
    campaign.save()
    fallback = public_metadata(client.get(url), campaign)["description"]
    assert campaign.name in fallback and "Necromunda" in fallback


def test_long_campaign_summary_is_bounded_and_stays_in_the_description(
    client, make_campaign
):
    campaign = make_campaign(
        "Sump wars",
        summary="<p>&quot;Ash&quot; &amp; &lt;/script&gt; " + "Dust " * 48 + "</p>",
    )
    data = public_metadata(client.get(campaign.get_absolute_url()), campaign)
    assert data["description"].startswith('"Ash" & </script> Dust')
    assert len(data["description"]) <= 160


@pytest.mark.parametrize("kind", ["gang", "campaign"])
@pytest.mark.parametrize("flag", ["public", "archived"])
def test_withdrawn_page_loses_discovery_tags_even_after_a_cache_fill(
    client, kind, flag, make_campaign, make_list
):
    page = (make_list if kind == "gang" else make_campaign)("Underhive")
    url = page.get_absolute_url()
    assert head(client.get(url)).select('meta[property="og:url"]')
    type(page).objects.filter(pk=page.pk).update(**{flag: flag == "archived"})
    for logged_in in (False, True):
        if logged_in:
            client.force_login(page.owner)
        tags = head(client.get(url))
        assert tags.select_one('meta[name="robots"]')["content"] == "noindex"
        assert not tags.select(
            'link[rel="canonical"], meta[property^="og:"], meta[name^="twitter:"], '
            'script[type="application/ld+json"], meta[name="description"]'
        )


def test_campaign_template_is_not_a_public_campaign(client, make_campaign):
    template = make_campaign("Starter", public=True, template=True)
    tags = head(client.get(template.get_absolute_url()))
    assert tags.select_one('meta[name="robots"]')["content"] == "noindex"
    assert not tags.select('meta[property="og:url"]')

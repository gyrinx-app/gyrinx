"""Exercise discovery as an anonymous reader, including links emitted by the indexes."""

import json
import re
from datetime import date
from urllib.parse import urlsplit

import pytest
from bs4 import BeautifulSoup
from defusedxml import ElementTree
from django.contrib.flatpages.models import FlatPage
from django.contrib.sites.models import Site
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from gyrinx.pages.models import FlatPageOptions, FlatPageVisibility
from gyrinx.site.models import ChangelogEntry

pytestmark = pytest.mark.django_db
ORIGIN = "https://gyrinx.app"


@pytest.fixture(autouse=True)
def canonical_site(settings):
    settings.BASE_URL = ORIGIN + "/"


@pytest.fixture
def publish(site):
    def create(url, title="New guide", **kwargs):
        page = FlatPage.objects.create(url=url, title=title, **kwargs)
        page.sites.add(site)
        return page

    return create


def sitemap(client):
    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/xml")
    root = ElementTree.fromstring(response.content)
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    assert root.tag == ns + "urlset"
    return [item.findtext(ns + "loc") for item in root.findall(ns + "url")]


def agents(client):
    response = client.get("/llms.txt")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    return response.content.decode()


def document(client, path):
    response = client.get(path)
    assert response.status_code == 200
    return BeautifulSoup(response.content, "html.parser")


def assert_metadata(html, url):
    assert [link["href"] for link in html.select('link[rel="canonical"]')] == [url]
    assert html.select_one('meta[property="og:url"]')["content"] == url
    [description] = html.select('meta[name="description"]')
    assert (
        html.select_one('meta[property="og:description"]')["content"]
        == description["content"]
    )
    data = json.loads(html.select_one('script[type="application/ld+json"]').string)
    assert data["@context"] == "https://schema.org"
    assert data["url"] == url
    assert data["description"] == description["content"]
    return data


def test_public_indexes_follow_publication_and_withdrawal(client, publish):
    assert (
        "Sitemap: https://gyrinx.app/sitemap.xml"
        in client.get("/robots.txt").content.decode()
    )
    assert sitemap(client) == [ORIGIN + "/", ORIGIN + "/changelog/"]
    assert "New guide" not in agents(client)
    page = publish("/help/n26/new/")
    entry = ChangelogEntry.objects.create(date=date.today(), title="New update")
    path = reverse("changelog-entry", args=[entry.pk])
    urls = sitemap(client)
    assert set(urls) == {ORIGIN + p for p in ("/", "/changelog/", page.url, path)}
    links = agents(client)
    assert links.startswith("# Gyrinx")
    assert "Necromunda" in links
    assert "New guide" in links and "New update" in links
    assert set(re.findall(r"\]\((https://[^)]+)\)", links)) == {
        url + "index.md" if url.endswith(page.url) else url for url in urls
    }
    for url in urls:
        assert_metadata(document(client, urlsplit(url).path), url)

    page.registration_required = True
    page.save()
    entry.archive()
    assert ORIGIN + page.url not in sitemap(client)
    assert ORIGIN + path not in sitemap(client)
    assert "New update" not in agents(client)
    assert "New guide" not in agents(client)


def test_indexes_never_use_the_callers_permissions(client, user, publish):
    group = user.groups.create(name="Reviewers")
    page = publish("/draft/", "Restricted")
    FlatPageVisibility.objects.create(page=page).groups.add(group)
    publish("/login-only/", "Restricted", registration_required=True)
    other = publish("/another-site/", "Restricted")
    other.sites.set([Site.objects.create(domain="other.example")])
    for url in (
        "/",
        "/changelog/",
        "/accounts/login/",
        "/admin/unknown/",
        "/lists/",
        "//evil.example/",
        "/help/../draft/",
        "/bad",
        "/query?key=x/",
    ):
        publish(url, "Restricted")
    client.force_login(user)
    assert sitemap(client) == [ORIGIN + "/", ORIGIN + "/changelog/"]
    assert "Restricted" not in agents(client)
    html = document(client, page.url)
    assert html.select_one('meta[name="robots"]')["content"] == "noindex"
    assert not html.select('link[rel="canonical"], script[type="application/ld+json"]')


def test_home_describes_product_without_query_parameters(client):
    html = document(client, "/?utm_source=example")
    data = assert_metadata(html, ORIGIN + "/")
    assert data["@type"] == "WebSite"
    assert data["name"] == "Gyrinx"
    assert "Necromunda" in html.title.text
    assert "gang" in html.title.text.lower() and "campaign" in html.title.text.lower()
    assert html.select_one("h1")
    assert "utm_source" not in str(data)


def test_guide_uses_introduction_then_body_and_escapes_markup(client, publish):
    page = publish(
        "/help/n23/guide/",
        'Gangs & "</script><script>bad()</script>',
        content="<script>hidden()</script><p>Build a <b>gang</b> &amp; play.</p>",
    )
    html = document(client, page.url + "?ref=share")
    data = assert_metadata(html, ORIGIN + page.url)
    assert data["name"] == page.title
    assert data["description"] == "Build a gang & play."
    assert not html.find("script", string="bad()")
    FlatPageOptions.objects.create(page=page, introduction="<p>First steps.</p>")
    assert (
        assert_metadata(document(client, page.url), ORIGIN + page.url)["description"]
        == "First steps."
    )


def test_changelog_links_and_body_are_readable_before_javascript(client):
    entry = ChangelogEntry.objects.create(
        date=date.today(),
        title="Vehicles",
        body="<p>Add a <b>vehicle</b>.</p><script>hidden()</script>",
    )
    path = reverse("changelog-entry", args=[entry.pk])
    index = document(client, "/changelog/")
    assert index.find("a", href=path).get_text(strip=True) == entry.title
    html = document(client, path + "?tag=N26")
    data = assert_metadata(html, ORIGIN + path)
    assert data["datePublished"] == entry.date.isoformat()
    assert data["description"] == "Add a vehicle."
    host = html.select_one('[data-react-name="changelog"]')
    assert "Add a vehicle." in host.get_text()
    assert "hidden()" not in str(host)


@pytest.mark.parametrize("path", ["/sitemap.xml", "/llms.txt", "/help/index.md"])
def test_discovery_query_count_is_constant(client, publish, path):
    def measure():
        with CaptureQueriesContext(connection) as queries:
            assert client.get(path).status_code == 200
        return len(queries)

    publish("/help/")
    ChangelogEntry.objects.create(date=date.today(), title="One")
    measure()
    baseline = measure()
    for n in range(12):
        publish(f"/help/{n}/")
        ChangelogEntry.objects.create(date=date.today(), title=str(n))
    assert measure() == baseline


def test_markdown_preserves_structure_and_links_without_site_chrome(client, publish):
    page = publish(
        "/help/n26/crew/",
        "Crew [guide]",
        content=(
            '<h2>Choose fighters</h2><ul><li>Check the <a href="../rules/">rules</a>.</li></ul>'
            '<a href="/files/Gang Sheet.pdf?edition=N26#page=2">Sheet</a>'
            '<img src="/files/Crew%20photo (1).jpg" alt="Crew">'
            '<script>hidden()</script><iframe src="/private/"></iframe>'
        ),
    )
    FlatPageOptions.objects.create(page=page, introduction="<p>First steps.</p>")
    publish("/help/n26/crew/setup/", "Set up")
    publish("/help/n26/crew/private/", "Private", registration_required=True)
    html = document(client, page.url)
    path = page.url + "index.md"
    assert html.select_one('link[type="text/markdown"]')["href"] == ORIGIN + path
    assert html.select_one('link[rel="describedby"]')["href"] == ORIGIN + "/llms.txt"
    response = client.get(path)
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/markdown")
    assert response["X-Robots-Tag"] == "noindex"
    assert f'<{ORIGIN}{page.url}>; rel="canonical"' in response["Link"]
    body = response.content.decode()
    assert body.startswith(r"# Crew \[guide\]")
    assert body.index("First steps.") < body.index("## Choose fighters")
    assert "- Check the [rules](https://gyrinx.app/help/n26/rules/)." in body
    assert (
        "[Sheet](https://gyrinx.app/files/Gang%20Sheet.pdf?edition=N26#page=2)" in body
    )
    assert "![Crew](https://gyrinx.app/files/Crew%20photo%20%281%29.jpg)" in body
    assert "[Set up](https://gyrinx.app/help/n26/crew/setup/index.md)" in body
    assert "hidden()" not in body and "private" not in body.lower()
    assert "Sign in" not in body
    page.content = "<p>Updated.</p>"
    page.save()
    assert b"Updated." in client.get(path).content
    group = FlatPageVisibility.objects.create(page=page)
    assert client.get(path).status_code == 404
    group.delete()
    page.delete()
    assert client.get(path).status_code == 404


def test_markdown_refuses_shadowed_custom_and_group_pages_even_when_signed_in(
    client, publish, user
):
    publish("/changelog/", "Old feed")
    publish("/custom/", "Custom", template_name="custom.html")
    page = publish("/limited/", "Limited")
    FlatPageVisibility.objects.create(page=page).groups.add(
        user.groups.create(name="Team")
    )
    client.force_login(user)
    for path in ("/changelog/", "/custom/", page.url):
        assert client.get(path + "index.md").status_code == 404
        assert path + "index.md" not in agents(client)


def test_breadcrumb_and_title_follow_the_public_page_tree(client, publish, user):
    publish("/help/", "Help")
    parent = publish("/help/n26/", "N26 Help")
    guide = publish(
        "/help/n26/printing/", "Printing", content="<h2>Cards</h2><p>Print a card.</p>"
    )
    html = document(client, guide.url)
    assert "Printing – N26 Help" in html.title.text
    data = assert_metadata(html, ORIGIN + guide.url)
    assert "#" not in data["description"]
    items = data["breadcrumb"]["itemListElement"]
    assert [item["position"] for item in items] == [1, 2, 3]
    assert [item["item"] for item in items] == [
        ORIGIN + path for path in ("/help/", parent.url, guide.url)
    ]
    FlatPageVisibility.objects.create(page=parent).groups.add(
        user.groups.create(name="Staff")
    )
    for signed_in in (False, True):
        if signed_in:
            client.force_login(user)
        html = document(client, guide.url)
        assert "N26 Help" not in str(html.head)
        assert "breadcrumb" not in assert_metadata(html, ORIGIN + guide.url)


def test_unicode_and_markdown_punctuation_do_not_break_discovery(client, publish):
    publish("/help/café/", "A [title](https://other.example/)\n## Injected")
    url = ORIGIN + "/help/caf%C3%A9/"
    assert url in sitemap(client)
    directory = agents(client)
    assert "\n## Injected" not in directory
    assert r"A \[title\]" in directory
    assert url + "index.md" in directory
    assert_metadata(document(client, "/help/caf%C3%A9/"), url)
    assert client.get("/help/caf%C3%A9/index.md").status_code == 200


def test_directory_uses_html_if_markdown_path_is_a_legacy_profile(client, publish):
    page = publish("/user/", "User guide")
    assert ORIGIN + page.url in sitemap(client)
    assert "[User guide](https://gyrinx.app/user/)" in agents(client)
    assert not document(client, page.url).select('link[type="text/markdown"]')

import pytest
from bs4 import BeautifulSoup
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.flatpages.models import FlatPage

from gyrinx.pages.admin import FlatPageOptionsInline
from gyrinx.pages.models import FlatPageOptions
from gyrinx.widgets import TinyMCEWithUpload

pytestmark = pytest.mark.django_db

User = get_user_model()


def make_page(site, url, title, content="<p>Body.</p>"):
    page = FlatPage.objects.create(url=url, title=title, content=content)
    page.sites.add(site)
    return page


def document_for(client, page):
    response = client.get(page.url)
    assert response.status_code == 200
    return BeautifulSoup(response.content, "html.parser")


def child_hrefs(document):
    nav = document.select_one("nav.flatpage-children")
    if nav is None:
        return None
    return [link["href"] for link in nav.select("a")]


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        username="admin", email="admin@test.com", password="testpass"
    )


def test_duplicate_headings_render_one_id_each(client, site):
    page = make_page(site, "/guide/", "Guide", "<h2>Setup</h2><h2>Setup</h2>")

    document = document_for(client, page)
    prose = document.select_one(".flatpage-prose")

    assert [heading.get("id") for heading in prose.find_all("h2")] == [
        "setup",
        "setup-2",
    ]
    assert len(document.find_all(id="setup")) == 1
    assert len(document.find_all(id="setup-2")) == 1


def test_a_flat_page_lists_only_its_direct_children(client, site):
    help_page = make_page(site, "/help/", "Help")
    make_page(site, "/help/n23/", "N23")
    make_page(site, "/help/n23/gangs/", "N23 gangs")
    make_page(site, "/help/n26/", "N26")

    assert child_hrefs(document_for(client, help_page)) == [
        "/help/n23/",
        "/help/n26/",
    ]


def test_a_leaf_flat_page_has_no_child_list(client, site):
    make_page(site, "/help/", "Help")
    leaf = make_page(site, "/help/n23/", "N23")

    assert child_hrefs(document_for(client, leaf)) is None


def test_a_page_without_options_has_no_introduction(client, site):
    page = make_page(site, "/guide/", "Guide")

    assert document_for(client, page).select_one(".flatpage-introduction") is None


def test_introduction_is_sanitised_and_shown_above_the_body(client, site):
    page = make_page(site, "/guide/", "Guide", "<h2>Intro</h2><h2>Outro</h2>")
    FlatPageOptions.objects.create(
        page=page,
        introduction="<p>Read this <em>first</em>.</p><script>alert(1)</script>",
        show_contents=False,
    )

    document = document_for(client, page)
    article = document.select_one("article.flatpage-main")
    intro = article.select_one(".flatpage-introduction")
    article_html = str(article)

    assert intro is not None
    assert intro.find("p").get_text() == "Read this first."
    assert intro.find("em").get_text() == "first"
    assert intro.find("script") is None
    assert "alert(1)" not in str(intro)
    assert article_html.index("flatpage-introduction") < article_html.index(
        "flatpage-prose"
    )


def test_change_page_offers_introduction_and_hides_show_contents(
    client, site, admin_user
):
    page = make_page(site, "/guide/", "Guide")
    client.force_login(admin_user)

    html = client.get(f"/admin/flatpages/flatpage/{page.pk}/change/").content.decode()

    assert 'name="options-0-introduction"' in html
    assert 'name="options-0-show_contents"' not in html


def test_introduction_field_uses_the_rich_text_editor():
    inline = FlatPageOptionsInline(FlatPage, admin.site)
    formfield = inline.formfield_for_dbfield(
        FlatPageOptions._meta.get_field("introduction")
    )

    assert isinstance(formfield.widget, TinyMCEWithUpload)


def test_other_option_fields_accept_a_missing_request():
    inline = FlatPageOptionsInline(FlatPage, admin.site)
    formfield = inline.formfield_for_dbfield(
        FlatPageOptions._meta.get_field("show_contents")
    )

    assert formfield is not None


def test_change_page_saves_the_introduction(client, site, admin_user):
    page = make_page(site, "/guide/", "Guide", "<h2>Intro</h2>")
    client.force_login(admin_user)

    data = {
        "url": page.url,
        "title": page.title,
        "content": page.content,
        "sites": [str(site.pk)],
        "template_name": "",
        "options-TOTAL_FORMS": "1",
        "options-INITIAL_FORMS": "0",
        "options-MIN_NUM_FORMS": "0",
        "options-MAX_NUM_FORMS": "1",
        "options-0-page": str(page.pk),
        "options-0-introduction": "<p>Read this first.</p>",
        "flatpagevisibility_set-TOTAL_FORMS": "0",
        "flatpagevisibility_set-INITIAL_FORMS": "0",
        "flatpagevisibility_set-MIN_NUM_FORMS": "0",
        "flatpagevisibility_set-MAX_NUM_FORMS": "1000",
    }
    response = client.post(f"/admin/flatpages/flatpage/{page.pk}/change/", data)

    assert response.status_code == 302, response.content.decode()[:2000]
    options = FlatPageOptions.objects.get(page=page)
    assert options.introduction == "<p>Read this first.</p>"
    assert options.show_contents is False
    assert "Read this first." in client.get(page.url).content.decode()

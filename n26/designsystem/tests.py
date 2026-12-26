import json
import re
from html import unescape
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from n26.core.forms import EditCampaignForm
from n26.core.listing_display import artwork_node
from n26.designsystem import catalog, introspect, sampledata
from n26.designsystem.catalog import COMPONENTS, FAMILIES, LEVELS
from n26.designsystem.demos import REACT_ROOT


@pytest.fixture
def reader(client, db):
    user = get_user_model().objects.create_user(
        "gallery-reader", "gallery-reader@example.com", "password", is_staff=True
    )
    client.force_login(user)
    return client


def test_each_component_has_its_own_address():
    slugs = [component.slug for component in COMPONENTS]
    assert slugs
    assert len(slugs) == len(set(slugs))
    anchors = [item.anchor for item in (*LEVELS, *FAMILIES)]
    assert len(anchors) == len(set(anchors))


@pytest.mark.parametrize("component", COMPONENTS, ids=lambda component: component.slug)
def test_component_pages_render_their_registered_demos(reader, component):
    response = reader.get(f"/n26/design/c/{component.slug}/")
    assert response.status_code == 200
    page = BeautifulSoup(response.content, "html.parser")
    demos = component.demos
    assert demos
    assert len(page.select(".demo-canvas")) == len(demos)
    comparison = page.select_one(
        'nav[aria-label="Implementation"] a[href*="compare=1"]'
    )
    assert bool(comparison) == bool(component.paired_demos)
    for demo in demos:
        sections = page.find_all(id=demo.dom_id)
        assert len(sections) == 1, demo.template_name
        canvas = sections[0].select_one(".demo-canvas")
        assert canvas is not None, demo.template_name
        if (component.slug, demo.slug) == ("post-cycle-summary", "empty"):
            assert not canvas.decode_contents().strip()
        else:
            assert canvas.find() is not None, demo.template_name
        if demo.template_name:
            assert demo.source, demo.template_name
        if demo.react_example:
            assert demo.react_source, demo.react_example
        assert sections[0].select_one("code.highlight").get_text().strip() == (
            demo.react_source or demo.source
        )


def test_model_edit_and_print_previews_render(reader):
    for path in (
        "/n26/design/view/view-model-edit/",
        "/n26/design/print/sheet/?specimen=cards",
    ):
        assert reader.get(path).status_code == 200, path


def test_the_states_demo_renders_a_disabled_button(reader):
    page = BeautifulSoup(
        reader.get("/n26/design/c/button/?cotton=states").content, "html.parser"
    )
    demo = page.select_one("#demo-states")
    assert demo is not None
    assert demo.select_one("button[disabled]") is not None


def test_the_stored_picture_can_be_removed_and_replaced(reader):
    page = BeautifulSoup(
        reader.get("/n26/design/c/picture-box/").content, "html.parser"
    )
    empty = page.select_one("#demo-empty")
    stored = page.select_one("#demo-with-picture")
    assert empty is not None and stored is not None
    assert empty.select_one("img[src]") is None
    assert empty.select_one('input[name="remove_image"]') is None
    assert empty.select_one('input[type="file"][name="image"]') is not None
    assert stored.select_one("img[src]") is not None
    assert stored.select_one('input[name="remove_image"][value="on"]') is not None
    assert stored.select_one('input[type="file"][name="image"]') is not None


def test_rich_text_demo_links_widget_to_help(reader):
    response = reader.get("/n26/design/c/rich-text/")
    assert response.status_code == 200
    page = BeautifulSoup(response.content, "html.parser")
    widget = page.select_one("textarea[aria-describedby]")
    assert widget is not None
    help_id = widget["aria-describedby"]
    assert page.find(id=help_id).get_text(strip=True)


def test_gang_form_preview_skips_the_rich_text_editor(reader):
    page = reader.get("/n26/design/view/form-page/?form=gang")
    assert page.status_code == 200
    assert b"richtext.js" not in page.content
    assert b"tinymce.min.js" not in page.content


def test_campaign_form_preview_keeps_campaign_editor_controls(reader):
    response = reader.get("/n26/design/view/form-page/?form=campaign")
    assert response.status_code == 200
    page = BeautifulSoup(response.content, "html.parser")
    config = json.loads(page.select_one('textarea[name="summary"]')["data-mce-conf"])
    assert {"image", "table"} <= set(config["plugins"].split())
    assert {"image", "table"} <= set(config["toolbar"].split())
    assert config["automatic_uploads"] is False
    assert "images_upload_handler" not in config

    campaign_widget = EditCampaignForm().fields["summary"].widget
    assert campaign_widget.mce_attrs["automatic_uploads"] is True
    assert campaign_widget.mce_attrs["images_upload_handler"]


class TestTheReactMarks:
    """Distinguish mounted interactions from components available to React developers."""

    def test_components_are_marked_from_their_templates(self):
        react = {c.slug for c in COMPONENTS if c.react_mounts}
        # Detect islands mounted through component parts, including switch/impl.html.
        assert {
            "action-menu",
            "checkbox-card",
            "filter-select",
            "pick-list",
            "quick-switcher",
            "filter-menu",
            "help-popover",
            "share",
            "switch",
        } <= react
        assert "tab-links" not in react
        assert "model-header" not in react

    def test_radio_pages_document_their_react_adapters(self, reader):
        for slug in ("radio", "radio-option", "radio-cards"):
            response = reader.get(f"/n26/design/c/{slug}/")
            heading = BeautifulSoup(response.content, "html.parser").h1
            assert "React adapters" in heading.get_text(" ", strip=True)

    @pytest.mark.parametrize(
        "path,variants",
        [
            ("/n26/design/c/radio/", ["basic", "cards"]),
            ("/n26/design/view/radio/", ["basic"]),
        ],
    )
    def test_radio_examples_mount_the_shared_adapters(self, reader, path, variants):
        response = reader.get(path)
        page = BeautifulSoup(response.content, "html.parser")
        hosts = page.select('[data-react-name="radio-demo"]')
        props = [
            json.loads(page.find(id=host["data-react-props"]).string) for host in hosts
        ]
        assert [demo["variant"] for demo in props] == variants
        assert all(demo["options"] for demo in props)

    def test_a_sub_template_in_the_components_own_folder_counts(
        self, tmp_path, monkeypatch
    ):
        (tmp_path / "widget").mkdir()
        (tmp_path / "widget" / "index.html").write_text("<c-ui.widget.impl />")
        (tmp_path / "widget" / "impl.html").write_text(
            '{% react_host "widget" props %}{% endreact_host %}'
        )
        (tmp_path / "plain.html").write_text("<c-ui.widget.impl />")
        monkeypatch.setattr(introspect, "ROOTS", (tmp_path,))
        introspect._react_mounts.cache_clear()
        try:
            assert introspect.react_mounts(("widget/index.html",)) == ("widget",)

            assert not introspect.react_mounts(("plain.html",))
        finally:
            introspect._react_mounts.cache_clear()

    def test_the_sidebar_and_title_distinguish_react_implementations(self, reader):
        for slug, label in (
            ("pick-list", "Mounts React"),
            ("button", "React adapters"),
            ("picture-input", "React alternative"),
            ("progress", ""),
        ):
            page = BeautifulSoup(
                reader.get(f"/n26/design/c/{slug}/").content, "html.parser"
            )
            active = page.select_one(
                '[data-react-name="gallery-nav"] a[aria-current="page"]'
            )
            heading = page.h1
            if label:
                assert label in heading.get_text()
                assert active.find("svg")["aria-label"] == label
            else:
                assert not active.find("svg")
                assert "React" not in heading.get_text()
                assert not page.select_one("#react-api")

    def test_every_implementation_resolves_to_real_source(self):
        apis = introspect.react_apis()
        assert apis
        assert catalog.REACT_COMPONENTS.keys() <= apis.keys()
        assert catalog.REACT_COMPONENTS["Die"].slug == "roll-result"
        assert catalog.REACT_COMPONENTS["DateInput"].slug == "datepicker"
        for component in COMPONENTS:
            for name in component.react_mounts:
                entry = (
                    Path(settings.BASE_DIR)
                    / "n26/frontend/islands"
                    / name
                    / "entry.tsx"
                )
                assert entry.is_file(), (component.slug, entry)
            if component.react_demos:
                assert component.react_names, component.slug
        for name, api in apis.items():
            source = (Path(settings.BASE_DIR) / api["source"]).read_text()
            assert api["signature"] in source, name

    def test_react_index_links_to_declarations_and_includes_unpaired_exports(
        self, reader
    ):
        page = BeautifulSoup(reader.get("/n26/design/react/ui/").content, "html.parser")
        links = page.select('[aria-labelledby="shared-heading"] a')
        assert len(links) == len(catalog.REACT_COMPONENTS)
        for link in links:
            name = link.code.get_text()
            component = catalog.REACT_COMPONENTS[name]
            assert link["id"] == name
            assert link["href"] == f"/n26/design/c/{component.slug}/#{name}"
        assert page.select_one("#ReorderItem")
        assert set(catalog.standalone_react_names()) == {
            box["id"] for box in page.select("#standalone details > [id]")
        }
        assert '"../../ui/reorder"' in page.select_one("#ReorderItem").get_text()

    def test_component_props_are_from_the_react_implementation(self, reader):
        page = BeautifulSoup(reader.get("/n26/design/c/button/").content, "html.parser")
        api = page.select_one("#react-api #Button")
        assert 'import { Button } from "../../ui";' in api.get_text()
        button = introspect.react_apis()["Button"]
        assert button["signature"] in api.get_text()
        assert api.parent.name == "details"
        assert api.a["href"] == (
            f"https://github.com/gyrinx-app/gyrinx/blob/main/{button['source']}#L{button['line']}"
        )
        assert str(button["line"]) in api.get_text()

    def test_examples_come_before_usage_with_a_jump_to_the_notes(self, reader):
        page = BeautifulSoup(reader.get("/n26/design/c/button/").content, "html.parser")
        assert page.h1.get_text(strip=True).startswith("Button")
        props = [
            a["href"]
            for a in page.select('nav[aria-label="Implementation"] a')
            if a["href"] in {"#api", "#react-api"}
        ]
        assert props == ["#react-api", "#api"]
        assert "<c-ui.button>" in page.select_one("#api").get_text()
        assert page.select_one('nav[aria-label="Implementation"] a[href="#usage"]')
        usage = page.select_one("#usage")
        assert catalog.BY_SLUG["button"].notes in usage.get_text()
        for demo in catalog.BY_SLUG["button"].demos:
            assert usage.find_previous(id=demo.dom_id)
        assert usage.find_next(id="react-api")

    def test_sidebar_search_finds_exports_and_adapters(self, reader):
        page = BeautifulSoup(reader.get("/n26/design/c/button/").content, "html.parser")
        nav = page.select_one('[data-react-name="gallery-nav"]')
        props = json.loads(page.find(id=nav["data-react-props"]).string)
        assert [link["label"] for link in props["standalone"]] == (
            catalog.standalone_react_names()
        )
        button = next(
            item
            for level in props["levels"]
            for family in level["families"]
            for item in family["components"]
            if item["slug"] == "button"
        )
        assert "ButtonLink" in button["reactNames"]
        assert "buttonlink" in catalog.BY_SLUG["button"].search_term


def test_site_nav_examples_use_the_example_identity_even_for_a_staff_reader(reader):
    page = BeautifulSoup(reader.get("/n26/design/c/site-nav/").content, "html.parser")
    guest = page.select_one("#demo-signed-out .n26-site-nav")
    links = {link["href"] for link in guest.select("a[href]")}
    assert reverse("n26-campaigns") in links
    assert reverse("account_login") in links
    assert reverse("account_signup") in links

    bars = page.select(".demo-canvas .n26-site-nav")
    assert len(bars) > 1
    for bar in bars:
        home = reverse("core:index" if bar is guest else "n26-dashboard")
        anchors = bar.select("a[href]")
        destinations = {a.get_text(strip=True): a["href"] for a in anchors}
        assert destinations["Gyrinx"] == destinations["Home"] == home
        assert reverse("authoring-index") not in [a["href"] for a in anchors]


class TestHelpPopoverGallery:
    @pytest.mark.parametrize("slug", ["help-popover", "section"])
    def test_heading_help_mounts_with_its_accessible_label_and_explanation(
        self, reader, slug
    ):
        response = reader.get(f"/n26/design/c/{slug}/")
        assert response.status_code == 200
        page = BeautifulSoup(response.content, "html.parser")
        host = page.select_one('[data-react-name="help"]')
        assert host is not None
        props = json.loads(page.find(id=host["data-react-props"]).string)
        assert isinstance(props["label"], str) and props["label"]
        assert props["paragraphs"]
        assert all(
            isinstance(paragraph, str) and paragraph
            for paragraph in props["paragraphs"]
        )


class TestReactDemo:
    @pytest.mark.parametrize(
        "url", ["/n26/design/react/", "/n26/design/view/view-dashboard/"]
    )
    def test_standalone_layouts_include_section_recovery_controls(self, reader, url):
        soup = BeautifulSoup(reader.get(url).content, "html.parser")
        recovery = soup.find("template", id="n26-react-error")
        assert recovery is not None
        assert recovery.select_one("button[data-react-retry]") is not None
        assert recovery.select_one("a[data-react-reload]") is not None

    def test_sample_comparison_and_source_render_without_library_content(self, reader):
        import json

        from bs4 import BeautifulSoup

        response = reader.get("/n26/design/react/")
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        assert len(soup.select("table tr")) == 3
        host = soup.select_one("[data-react-name='authoring-list']")
        props = json.loads(soup.find(id=host["data-react-props"]).string)
        assert len(props["rows"]) == 3
        assert props["bulkActionUrl"] is None
        assert 'react_island "authoring-list" demo' in soup.get_text()
        assert "mountRoot" in soup.get_text()

    @pytest.mark.django_db
    def test_gallery_requires_staff(self, client):
        assert client.get("/n26/design/react/").status_code == 302


class TestModelPreviewGallery:
    def test_both_renderers_receive_the_same_three_unstored_cards(self, reader):
        from n26.designsystem import sampledata

        response = reader.get("/n26/design/react/model-preview/")
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        cards = sampledata.model_preview_cards()
        hosts = soup.select('[data-react-name="model-preview"]')
        references = soup.select("[data-preview-reference]")
        assert len(hosts) == len(cards) == 3
        for card, host, reference in zip(
            cards, hosts, references[: len(cards)], strict=True
        ):
            props = json.loads(soup.find(id=host["data-react-props"]).string)
            assert props["name"] == card.name
            assert props["rating"] == card.rating
            assert card.name in reference.get_text()
            assert "id" not in props

        examples = soup.select("[data-stored-example]")
        assert len(examples) == 2
        for example in examples:
            reference = example.select_one("[data-preview-reference]")
            host = example.select_one('[data-react-name="model-card-demo"]')
            card_props = json.loads(soup.find(id=host["data-react-props"]).string)[
                "card"
            ]
            assert example["data-stored-example"] == card_props["stored"]["id"]
            assert card_props["weapons"]
            rename = card_props["stored"]["renameHref"]
            assert reference.select_one(f'a[href="{rename}"]') is not None
            status = card_props["stored"].get("statusLabel") or ""
            if status:
                assert status in reference.get_text()

    @pytest.mark.django_db
    def test_the_comparison_requires_staff(self, client):
        assert client.get("/n26/design/react/model-preview/").status_code == 302


class TestTheSidebar:
    def _nav(self, reader, address):
        import json

        soup = BeautifulSoup(reader.get(address).content, "html.parser")
        host = soup.select_one("[data-react-name='gallery-nav']")
        return host, json.loads(soup.find(id=host["data-react-props"]).string)

    def _entries(self, props):
        return [
            entry
            for level in props["levels"]
            for family in level["families"]
            for entry in family["components"]
        ]

    def test_every_component_is_listed_with_its_filter_term(self, reader):
        _, props = self._nav(reader, "/n26/design/")
        entries = self._entries(props)
        assert [c["slug"] for c in entries] == [c.slug for c in COMPONENTS]
        assert [level["name"] for level in props["levels"]] == [
            level.name for level in LEVELS
        ]
        button = next(c for c in entries if c["slug"] == "button")
        assert "button c-ui.button primitives actions and labels" in button["term"]
        assert button["href"] == "/n26/design/c/button/"
        owned = next(c for c in entries if c["slug"] == "owned-actions")
        assert "compositions controls actions and filters" in owned["term"]
        assert "sell" in owned["term"]
        assert props["shell"]["href"] == "/n26/design/shell/"

    def test_sidebar_examples_link_to_the_source_shown_by_default(self, reader):
        _, props = self._nav(reader, "/n26/design/")
        for entry in self._entries(props):
            component = catalog.BY_SLUG[entry["slug"]]
            assert entry["examples"] == [
                {
                    "title": demo.title,
                    "href": demo.detail_url(component.slug, code=True),
                    "react": bool(demo.react_example),
                }
                for demo in component.demos
            ]

    def test_the_page_or_component_being_read_is_current(self, reader):
        host, props = self._nav(reader, "/n26/design/tokens/")
        assert [p["label"] for p in props["pages"] if p["current"]] == ["Tokens"]
        assert not any(level["current"] for level in props["levels"])
        assert not any(c["current"] for c in self._entries(props))
        (marked,) = host.select("[aria-current='page']")
        assert marked["href"] == "/n26/design/tokens/"

        host, props = self._nav(reader, "/n26/design/c/button/")
        assert not any(p["current"] for p in props["pages"])
        assert [level["name"] for level in props["levels"] if level["current"]] == [
            "Primitives"
        ]
        assert [c["slug"] for c in self._entries(props) if c["current"]] == ["button"]
        (marked,) = host.select("details[open] [aria-current='page']")
        assert marked["href"] == "/n26/design/c/button/"

    def test_the_fallback_has_the_links_and_no_alpine(self, reader):
        host, props = self._nav(reader, "/n26/design/")
        hrefs = {a["href"] for a in host.select("a")}
        assert {p["href"] for p in props["pages"]} <= hrefs
        assert {c["href"] for c in self._entries(props)} <= hrefs
        assert host.select_one("#component-filter") is not None
        assert not host.select("[x-data], [x-model], [x-show], [x-text], [x-cloak]")

    def test_overview_has_all_sidebar_destinations_and_original_bookmarks(self, reader):
        page = BeautifulSoup(reader.get("/n26/design/").content, "html.parser")
        actual = [a["href"] for a in page.select('main a[href^="/n26/design/c/"]')]
        assert actual == [f"/n26/design/c/{entry.slug}/" for entry in COMPONENTS]
        anchors = {
            a["href"].split("#")[1] for a in page.select('aside nav a[href*="#"]')
        }
        assert {
            "actions",
            "forms",
            "data-display",
            "feedback",
            "navigation",
            "disclosure",
            "overlays",
            "theming",
            "compositions",
            "print",
            "site-chrome",
            "views",
        } <= anchors
        for anchor in anchors:
            assert len(page.find_all(id=anchor)) == 1, anchor
        assert [h.get_text(strip=True) for h in page.select("#compositions h3")] == [
            "Controls",
            "Summaries",
            "Panels",
        ]
        assert all(
            f.scope and f.name for f in FAMILIES if f.level.name == "Compositions"
        )

    @pytest.mark.parametrize(
        "slug",
        ["form-page", "view-model-edit", "view-gang-sheet", "campaign-description"],
    )
    def test_full_width_previews_still_link_from_pages(self, reader, slug):
        page = BeautifulSoup(
            reader.get(f"/n26/design/c/{slug}/").content, "html.parser"
        )
        assert page.select_one(f'main a[href="/n26/design/view/{slug}/"]')


class TestTheFilterMenuPage:
    def test_the_demos_render_the_island_outside_the_listener(self, reader):
        import json

        soup = BeautifulSoup(
            reader.get("/n26/design/c/filter-menu/").content, "html.parser"
        )
        hosts = soup.select("[data-react-name='filter-menu']")
        assert len(hosts) >= 4
        labels = set()
        for host in hosts:
            assert host.select("[x-data], [x-show], [x-model]") == []
            props = json.loads(soup.find(id=host["data-react-props"]).string)
            assert props["options"]
            labels.add((props.get("cancelLabel"), props.get("applyLabel")))
        assert (None, None) in labels
        assert ("Discard", "Update") in labels
        apply = soup.find(attrs={"@filter-apply": True})
        assert apply is not None
        assert apply.select_one("[data-react-name='filter-menu']") is not None


class TestTheActivitiesSquarePage:
    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/activities-square/").content.decode()
        assert "About Spend founding TP" in page
        assert "Nothing open" in page
        assert "The founding open" in page
        assert "A visit open" in page
        assert "Both open" in page
        assert "Nothing done yet" in page
        assert "No action is open." in page
        assert "Trading Post visit open" in page
        assert "Complete action" in page
        assert "Recent history" not in page
        assert "History" in page
        assert "hired Yolanda, a Ganger" not in page
        assert "No history for this gang yet." not in page
        start = page.index("Spend founding TP")
        form = page.rindex("<form", 0, start)
        assert 'method="post"' in page[form:start]

    def test_post_battle_uses_the_shared_steps_with_and_without_other_actions(
        self, reader
    ):
        from bs4 import BeautifulSoup

        from n26.core.activities import POST_BATTLE_HELP

        page = BeautifulSoup(
            reader.get("/n26/design/c/activities-square/").content, "html.parser"
        )
        squares = [
            square
            for square in page.select('[role="region"][aria-label="Actions"]')
            if square.find("a", href="#post-battle")
        ]
        assert len(squares) == 3
        combined, standalone, no_history = squares
        for square in squares:
            assert POST_BATTLE_HELP in square.get_text()
            history = [
                link
                for link in square.find_all("a")
                if link.get_text(strip=True) == "History"
            ]
            assert len(history) == 1
            assert "Recent history" not in square.get_text()
        assert combined.find("summary", attrs={"aria-label": "About Spend founding TP"})
        assert "Pay ransom" in combined.get_text()
        assert "Clean House" in combined.get_text()
        for square in (standalone, no_history):
            assert not square.find(
                "summary", attrs={"aria-label": "About Spend founding TP"}
            )
            assert square.find("form") is None
        assert "No history for this gang yet." not in no_history.get_text()


class TestTheCountOnAModelCardLine:
    def test_separate_copies_stay_on_separate_lines(self):
        from n26.designsystem import sampledata

        lines = [
            line
            for line in sampledata.model_card_editable().equipment
            if line.name == "Stimm-slug (25¢)"
        ]
        assert [(line.count, bool(line.sell)) for line in lines] == [
            (1, True),
            (1, True),
        ]


class TestThePetOnAModelCard:
    @pytest.mark.parametrize(
        "url, at_least",
        [
            ("/n26/design/c/model-card/", 8),
            ("/n26/design/c/view-gang-sheet/", 5),
            ("/n26/design/shell/gang/", 5),
        ],
    )
    def test_every_card_on_the_page_has_an_anchor_of_its_own(
        self, reader, url, at_least
    ):
        import re

        page = reader.get(url).content.decode()
        anchors = re.findall(r'id="(model-[^"]+)"', page)
        assert len(anchors) >= at_least
        assert sorted(anchors) == sorted(set(anchors))


def test_model_card_ratings_use_the_help_cursor(reader):
    page = BeautifulSoup(reader.get("/n26/design/c/model-card/").content, "html.parser")
    ratings = page.select("[id^=n26-model-rating-]")
    assert ratings
    for rating in ratings:
        trigger = rating.select_one(".cursor-help")
        assert trigger is not None, rating.get("id")
        assert "¢" in trigger.get_text()


class TestTheHeaderBandSpecimens:
    def test_the_specimens_carry_nothing_below_the_statline(self):
        from n26.core.status import Status, label_for
        from n26.designsystem import sampledata

        short = sampledata.model_card_header_short()
        assert short.id == ""
        assert short.image_url
        assert short.owned_by
        assert short.founding_budget
        assert short.trade_points_left is not None
        assert short.rating
        assert short.profile_name

        badged = sampledata.model_card_header_badged()
        assert badged.status == Status.CRITICAL
        assert badged.status_label == label_for(Status.CRITICAL)

        for build in (
            sampledata.model_card_header_short,
            sampledata.model_card_header_long_name,
            sampledata.model_card_header_long_owner,
            sampledata.model_card_header_long_both,
        ):
            card = build()
            assert card.statline.cells
            assert not card.weapons
            assert not card.equipment
            assert not card.skills


class TestTheActionFactsPage:
    def test_action_facts_examples_mount_with_their_stage_options(self, reader):
        page = reader.get("/n26/design/c/action-facts/")
        assert page.status_code == 200
        rendered = BeautifulSoup(page.content, "html.parser")
        hosts = rendered.select('[data-react-name="action-facts-demo"]')
        assert [
            json.loads(rendered.find(id=host["data-react-props"]).string)
            for host in hosts
        ] == [None, {"undo": True}]
        assert rendered.select_one('[data-action-part="cancel"]')
        assert "Did you apply this result to Mara outside Gyrinx?" in rendered.get_text(
            " ", strip=True
        )
        assert "The earned use is on hold." in rendered.get_text(" ", strip=True)


class TestHireDialogFocus:
    def test_inline_examples_leave_focus_with_the_gallery_reader(self, reader):
        page = reader.get("/n26/design/c/hire-dialog/")
        soup = BeautifulSoup(page.content, "html.parser")
        names = soup.select(".demo-canvas input[name=name]")
        assert len(names) == 3
        assert not any(field.has_attr("autofocus") for field in names)

    def test_opening_a_modal_still_focuses_the_fighters_name(self):
        from django.template import Context, Template
        from django_cotton.compiler_regex import CottonCompiler

        source = '<c-n26.hire-dialog profile="Ganger" price="55" />'
        dialog = Template(CottonCompiler().process(source)).render(Context())
        soup = BeautifulSoup(dialog, "html.parser")
        assert soup.select_one("dialog input[name=name][autofocus]")


class TestTheOwnedDialogsPage:
    def test_the_change_options_example_has_live_preview_props(self, reader):
        import json

        page = reader.get("/n26/design/c/owned-dialog/")
        soup = BeautifulSoup(page.content, "html.parser")
        host = soup.select_one('[data-react-name="equip-price"]')
        props = json.loads(soup.find(id=host["data-react-props"]).string)
        assert props["changing"]
        assert props["before"] == 35
        assert props["held"] == ["Ridge-runner harpoon", "Ridge-runner spikes"]
        assert props["choices"][0]["options"][1]["checked"]
        assert props["choices"][1]["options"][0]["checked"]


class TestProseInsideCVarsIsNotAPropList:
    def test_only_the_declared_props_are_listed(self):
        from n26.designsystem.introspect import api_for

        api = api_for("n26/profile_picker/index.html")

        assert [prop.name for prop in api.props] == [
            "categories",
            "sections",
            "tabs",
            "price_floor",
            "price_ceiling",
            "noun",
            "class",
        ]

    def test_a_slot_named_by_the_prose_is_still_documented(self):
        from n26.designsystem.introspect import api_for

        api = api_for("n26/profile_picker/index.html")

        assert "empty" in api.slots

    def test_there_is_something_to_check(self):
        import re

        from n26.designsystem.introspect import _CVARS, api_for

        raw = api_for("n26/profile_picker/index.html").path.read_text()
        assert re.search(r"\{%\s*comment\s*%\}", _CVARS.search(raw).group(1))


class TestTheIconPage:
    def test_the_patreon_mark_is_drawn_on_the_canvas_it_ships_with(self, reader):
        from n26.core import icons

        page = reader.get("/n26/design/c/icon/?q=patreon").content.decode()
        assert "patreon" in page
        assert str(icons.resolve("patreon").body) in page
        assert 'viewBox="0 0 1080 1080"' in page

    def test_a_search_returns_a_lucide_icon_by_its_canonical_name(self, reader):
        from n26.core import icons

        page = reader.get("/n26/design/c/icon/?q=zoom-out").content.decode()
        assert "zoom-out" in page
        assert str(icons.resolve("zoom-out").body) in page
        assert "1 of" in page

    def test_a_later_page_of_the_library_is_available(self, reader):
        from n26.core import icons
        from n26.designsystem.views import ICON_PAGE_SIZE

        expected = icons.names()[ICON_PAGE_SIZE]
        page = reader.get("/n26/design/c/icon/?page=2").content.decode()
        assert expected in page
        assert "page=1" in page

    def test_an_empty_search_explains_itself(self, reader):
        page = reader.get(
            "/n26/design/c/icon/?q=definitely-not-an-icon"
        ).content.decode()
        assert "No icons match" in page
        assert "Clear search" in page


class TestTheShellStillDraws:
    def test_the_home_shell_lists_its_gangs(self, reader):
        page = reader.get("/n26/design/shell/").content.decode()
        assert "The Ashen Choir" in page
        assert "Goliath (HoC)" in page

    def test_the_gang_shell_draws_the_activities_square(self, reader):
        response = reader.get("/n26/design/shell/gang/")
        page = BeautifulSoup(response.content, "html.parser")
        sections = page.select_one('nav[aria-label="Gang sections"]')
        assert list(sections.stripped_strings) == [
            "Roster",
            "Info",
            "Stash",
            "Actions",
            "Campaign",
        ]
        management = page.select_one('aside[aria-label="Gang management"]')
        labels = list(management.stripped_strings)
        assert "Complete action" in labels
        assert labels.index("Stash") < labels.index("Spend founding TP")

    def test_a_range_menu_with_two_thumbs_binds_both(self, reader):
        page = reader.get("/n26/design/c/range-menu/").content.decode()
        assert 'aria-label="Minimum"' in page and 'aria-label="Maximum"' in page
        assert ':value="lowCost"' in page and ':value="highCost"' in page
        assert "{% if" not in page

    def test_the_campaign_shell_draws_the_tables(self, reader):
        page = reader.get("/n26/design/shell/campaign/").content.decode()
        assert "Territory campaign" in page
        assert "Gravebolt Kin" in page
        from n26.tests.fixtures import island_props

        rows = island_props(page, "campaign-gangs")["gangs"]
        for gang_type, owner in [("Goliath (HoC)", "marta"), ("Escher (HoB)", "tom")]:
            row = next(row for row in rows if row["type"] == gang_type)
            assert row["owner"]["name"] == owner
            assert row["owner"]["badge"] is None
        assert re.search(r"<td[^>]*>\s*<span[^>]*>vey<", page)
        assert re.search(r"<span[^>]*font-medium[^>]*>ossian<", page)
        assert ">You</span>" in page
        assert "Old Ruins by the sump" in page
        assert "Reputation" in page
        assert any(
            not entry["held"]
            for entry in island_props(page, "campaign-assets")["entries"]
        )
        assert "Record a battle" in page
        assert "Old Ruins went to The Ashen Choir" in page

    def test_the_new_gang_shell_offers_its_types(self, reader):
        page = reader.get("/n26/design/shell/new-gang/").content.decode()
        assert 'name="gang_type"' in page
        assert "Escher (HoB)" in page

    def test_the_sample_banner_draws_a_button_that_answers(self, reader):
        page = reader.get("/n26/design/shell/").content.decode()
        start = page.index("n26-announcement")
        bar = page[start : page.index("</aside>", start)]

        assert "n26-announcement-cta" in bar
        href = bar.split('href="')[1].split('"')[0]

        assert reader.get(href).status_code == 404

    def test_the_equip_shell_draws_a_listing_with_a_group_of_options(self, reader):
        page = reader.get("/n26/design/shell/shop/").content.decode()
        assert "Grav-cutter plasma guns" in page
        assert "+15¢" in page
        assert "Choose one, or none" in page


class TestTheViewPreview:
    def test_react_only_preview_runs_the_first_example(self, reader):
        response = reader.get("/n26/design/view/filter-form/")
        assert response.status_code == 200
        page = BeautifulSoup(response.content, "html.parser")
        (host,) = page.select('[data-react-name="gallery-examples"]')
        assert json.loads(page.find(id=host["data-react-props"]).string) == {
            "example": "filter-form/10-search-and-filter"
        }

    def test_it_loads_the_menu_placement_script(self, reader):
        page = reader.get("/n26/design/view/view-dashboard/").content.decode()
        assert "n26/menu-position.js" in page


def test_the_gang_sheet_example_includes_stashed_equipment_in_wealth():
    from n26.designsystem import sampledata

    sheet = sampledata.gang_sheet()
    assert sheet.wealth == sheet.rating + sheet.credits + sheet.stash_rating


class TestCounterLinesInTheGallery:
    def test_the_base_sample_offers_nothing_to_click(self):
        from n26.designsystem import sampledata

        assert all(not line.href for line in sampledata.model_card().counter_lines)

    def test_the_base_sample_keeps_xp_to_its_cell(self):
        from n26.designsystem import sampledata

        assert not [
            line for line in sampledata.model_card().counter_lines if line.is_xp
        ]

    def test_the_gang_sheets_members_offer_nothing_either(self):
        from n26.designsystem import sampledata

        member = sampledata.gang_sheet().models[0]
        assert all(not line.href for line in member.counter_lines)

    def test_the_editable_sample_carries_every_line_and_its_address(self):
        from n26.designsystem import sampledata

        lines = sampledata.model_card_editable().counter_lines
        assert [line.name for line in lines] == [
            "XP",
            "Kill Count",
            "Glitch Count",
            "Bounty",
        ]
        assert all(line.href for line in lines)
        assert all(line.adjust_href for line in lines)

    def test_the_editable_sample_offers_the_listing_acts_on_its_kit(self):
        from n26.designsystem import sampledata

        base = sampledata.model_card()
        assert all(not line.sell for line in base.equipment)
        assert all(not weapon.sell for weapon in base.weapons)

        card = sampledata.model_card_editable()
        assert all(line.sell for line in card.equipment)
        assert all(weapon.sell and weapon.accessorise for weapon in card.weapons)


class TestTheArrivalBlockPage:
    def test_all_three_demos_render_rather_than_falling_back(self, reader):
        body = reader.get("/n26/design/c/arrival-block/").content.decode()
        assert "Choose a gang archetype" in body
        assert "Chosen: Chaos Corrupted" in body
        assert "Choose a Chaos god" in body
        assert not re.search(r"<a[^>]*>\s*Skip\s*</a>", body)
        assert "could not be rendered" not in body.lower()

    def test_the_shell_page_renders_on_an_empty_database(self, reader):
        body = reader.get("/n26/design/shell/next/").content.decode()
        assert "Choices for The Forgotten" in body
        assert "Founded The Forgotten." in body
        assert "Choose Gang archetype to continue." in unescape(body)

        assert 'id="ask-1-gang-1-1"' in body
        assert 'aria-labelledby="ask-1-gang-1-1' in body
        assert "nterstitial" not in body

    def test_the_founding_shell_asks_only_the_gangs_own_questions(self, reader):
        body = unescape(reader.get("/n26/design/shell/next/").content.decode())
        assert "The Forgotten" in body
        for key in ("gang:1:1", "gang:1:2", "gang:1:3"):
            assert key in body
        assert 'value="1:' not in body and 'value="2:' not in body

    def test_the_shells_forms_post_nowhere(self, reader):
        response = reader.post("/n26/design/shell/next/", {"ask": "gang:1:1"})
        assert response.status_code == 302
        assert response["Location"] == "/n26/design/shell/next/"


class TestCatalogueAPIs:
    def test_every_registered_component_and_part_has_readable_source(self):
        assert COMPONENTS
        for component in COMPONENTS:
            if component.react_only:
                assert not (component.tag or component.template or component.parts), (
                    component.slug
                )
                assert not component.react_adapters, component.slug
                assert component.demos and all(
                    d.react_example and not d.template_name for d in component.demos
                ), component.slug
                continue
            assert component.tag and component.api is not None, component.slug
            for part, api in component.part_apis:
                assert api is not None, part.tag

    def test_props_and_subcomponents_reach_their_own_documentation_sections(
        self, reader
    ):
        from bs4 import BeautifulSoup

        from n26.designsystem.catalog import get

        response = reader.get("/n26/design/c/quick-switcher/")
        assert response.status_code == 200
        page = BeautifulSoup(response.content, "html.parser")
        props = {
            cell.get_text(strip=True).lstrip(":")
            for cell in page.select("#api tbody tr td:first-child")
        }
        assert {"menu_label", "min_width"} <= props
        assert props == {
            prop.name for prop in get("quick-switcher").api.props if not prop.choices
        }
        assert "c-n26.quick-switcher.item" in page.select_one("#parts").get_text()


class TestRefinementLab:
    @pytest.mark.parametrize(
        "case", ["density", "hierarchy", "alignment", "disclosure"]
    )
    def test_pairs_render_and_show_the_source_they_use(self, reader, case):
        from n26.designsystem.refinement import case_for

        response = reader.get("/n26/design/refinement/", {"case": case})
        assert response.status_code == 200
        page = BeautifulSoup(response.content, "html.parser")
        examples = case_for(case).examples()
        assert len(examples) == 2
        assert [
            node["data-refinement"] for node in page.select("[data-refinement]")
        ] == [
            f"{case}-before",
            f"{case}-after",
        ]
        assert [
            source.get_text()
            for source in page.select("[data-refinement-source] pre code")
        ] == [demo.source + "\n" for demo in examples]

    @pytest.mark.parametrize(
        "case", ["density", "hierarchy", "alignment", "disclosure"]
    )
    @pytest.mark.parametrize("stage", ["before", "after"])
    def test_standalone_previews_render_one_composition(self, reader, case, stage):
        response = reader.get(
            "/n26/design/refinement/preview/", {"case": case, "stage": stage}
        )
        assert response.status_code == 200
        page = BeautifulSoup(response.content, "html.parser")
        assert [
            node["data-refinement"] for node in page.select("[data-refinement]")
        ] == [f"{case}-{stage}"]
        assert not page.select("aside")
        assert not page.select("pre")

    @pytest.mark.parametrize(
        "url",
        ["/n26/design/refinement/", "/n26/design/refinement/preview/"],
    )
    def test_requires_staff(self, client, django_user_model, db, url):
        assert client.get(url).status_code == 302
        user = django_user_model.objects.create_user(
            "refinement-player", "refinement-player@example.com", "password"
        )
        client.force_login(user)
        assert client.get(url).status_code == 302

    @pytest.mark.parametrize(
        "url, options",
        [
            ("/n26/design/refinement/", {"case": "missing"}),
            ("/n26/design/refinement/preview/", {"case": "missing"}),
            ("/n26/design/refinement/preview/", {"stage": "missing"}),
        ],
    )
    def test_unknown_options_do_not_select_arbitrary_templates(
        self, reader, url, options
    ):
        assert reader.get(url, options).status_code == 404

    def test_gallery_navigation_links_to_the_lab(self, reader):
        page = BeautifulSoup(reader.get("/n26/design/").content, "html.parser")
        assert page.select_one('a[href="/n26/design/refinement/"]') is not None

    @pytest.mark.parametrize(
        "case", ["density", "hierarchy", "alignment", "disclosure"]
    )
    def test_compositions_render_without_player_data(self, rf, case):
        from types import SimpleNamespace

        from n26.designsystem.views import refinement_lab

        request = rf.get("/n26/design/refinement/", {"case": case})
        request.user = SimpleNamespace(is_active=True, is_staff=True)
        response = refinement_lab(request)
        assert response.status_code == 200


class TestVisualGallery:
    def groups(self, reader, **params):
        response = reader.get("/n26/design/gallery/", params)
        assert response.status_code == 200
        page = BeautifulSoup(response.content, "html.parser")
        host = page.select_one('[data-react-name="gallery"]')
        return json.loads(page.find(id=host["data-react-props"]).string)["groups"]

    def test_user_link_shows_the_current_reader_in_each_example(self, reader):
        def check_names(username):
            (group,) = self.groups(reader, component="user-link")
            basic, trail, *_ = group["entries"]
            for entry in (basic, trail):
                (example,) = entry["examples"]
                standalone = reader.get(example["preview"])
                for html in (entry["document"], standalone.content):
                    demo = BeautifulSoup(html, "html.parser")
                    link = demo.select_one('[data-gallery-example] a[href="/n26/"]')
                    assert link.get_text(strip=True) == username

        check_names("gallery-reader")
        other = get_user_model().objects.create_user("second-reader", is_staff=True)
        reader.force_login(other)
        check_names("second-reader")

    def test_embedded_icons_link_to_the_searchable_library(self, reader):
        (group,) = self.groups(reader, component="icon")
        library = group["entries"][0]
        demo = BeautifulSoup(library["document"], "html.parser")
        assert not demo.select("form, input, .n26-pagination")
        names = demo.select("code")
        assert 1 < len(names) <= 8
        assert all(name.parent.svg for name in names)
        assert demo.select_one(
            'a[href="/n26/design/c/icon/#demo-the-set"][target="_blank"]'
        )

        (example,) = library["examples"]
        standalone = reader.get(example["preview"], {"q": "skull"})
        page = BeautifulSoup(standalone.content, "html.parser")
        assert page.select_one('form input[name="q"]')["value"] == "skull"
        assert [name.get_text() for name in page.select("code")] == ["skull"]

    def test_every_registered_example_has_a_preview_and_source_link(self, reader):
        for level in LEVELS:
            groups = self.groups(reader, level=level.anchor)
            assert [g["anchor"] for g in groups] == [f.anchor for f in level.families]
            for family, group in zip(level.families, groups, strict=True):
                for item, entry in zip(
                    family.components, group["entries"], strict=True
                ):
                    assert entry["name"] == item.slug
                    if item.slug in {
                        "campaign-gangs",
                        "campaign-assets",
                        "view-campaign-sheet",
                    }:
                        assert entry["document"] is None
                        preview = reader.get(entry["examples"][0]["preview"])
                        assert b"data-gallery-example" in preview.content
                    else:
                        assert "data-gallery-example" in entry["document"]
                    assert entry["examples"]
                    for demo, example in zip(
                        item.demos, entry["examples"], strict=True
                    ):
                        assert example["slug"] == demo.slug
                        assert example[
                            "preview"
                        ] == f"/n26/design/example/{item.slug}/{demo.slug}/" + (
                            "?react=1" if demo.react_example else ""
                        )
                        assert (
                            example["source"]
                            == f"{entry['href']}?source={demo.slug}#{demo.dom_id}"
                        )

    @pytest.mark.parametrize("compare", [False, True])
    def test_focused_gallery_keeps_component_and_parent_in_view(self, reader, compare):
        query = {"component": "input"}
        if compare:
            query["compare"] = "1"
        response = reader.get("/n26/design/gallery/", query)
        page = BeautifulSoup(response.content, "html.parser")
        header = page.select_one("[data-gallery-page-header]")
        assert header.h1.get_text(strip=True) == "Input"
        assert header.select_one('a[href="/n26/design/c/input/"]')
        up = header.select_one('a[href^="?level="]')
        assert up.get_text(strip=True) == "Primitives"
        assert up["href"] == (
            "?level=primitives&compare=1#input"
            if compare
            else "?level=primitives#forms"
        )
        nav = page.select_one('[data-react-name="gallery-nav"]')
        assert [link["href"] for link in nav.select('a[aria-current="page"]')] == [
            "/n26/design/gallery/"
        ]
        assert "Primitives" in nav.select_one("details[open] summary").get_text()
        modes = page.select_one('nav[aria-label="Examples for input"]')
        current = modes.select_one('[aria-current="page"]')
        assert current.get_text(strip=True) == (
            "Compare React and Cotton" if compare else "All examples"
        )
        assert [a["href"] for a in modes.find_all("a")] == [
            "?component=input",
            "?component=input&compare=1",
        ]

    def test_gang_row_examples_use_the_same_artwork(self):
        shield = json.loads((REACT_ROOT / "record-table" / "shield.json").read_text())
        assert shield == artwork_node(sampledata.SAMPLE_GANG_ICON)

    def test_react_is_the_starting_point_but_cotton_is_one_click_away(self, reader):
        (group,) = self.groups(reader, component="button")
        example = group["entries"][0]
        assert 'data-react-name="gallery-examples"' in example["document"]
        assert example["examples"][0]["preview"].endswith("/variants/?react=1")
        page = BeautifulSoup(reader.get(example["href"]).content, "html.parser")
        section = page.select_one("#demo-variants")
        assert section.select_one('[data-react-name="gallery-examples"]')
        assert "export default function Example" in section.code.get_text()
        switch = section.select_one('[data-react-name="gallery-code"] a')
        assert switch.get_text(strip=True) == "Cotton"
        cotton = BeautifulSoup(reader.get(switch["href"]).content, "html.parser")
        assert "<c-ui.button" in cotton.select_one("#demo-variants code").get_text()
        # The switch applies to this example only.
        assert cotton.select_one('#demo-icons [data-react-name="gallery-examples"]')

    def test_fallback_code_links_keep_the_other_examples_renderer(self, reader):
        url = "/n26/design/c/button/?cotton=variants"
        for action in ("Code", "Hide code"):
            page = BeautifulSoup(reader.get(url).content, "html.parser")
            assert "<c-ui.button" in page.select_one("#demo-variants code").get_text()
            controls = page.select_one('#demo-icons [data-react-name="gallery-code"]')
            toggle = controls.find_all("a")[-1]
            assert toggle.get_text(strip=True) == action
            url = toggle["href"]
        assert url == "/n26/design/c/button/?cotton=variants#demo-icons"

    def test_level_and_component_use_the_same_comparison_label(self, reader):
        page = BeautifulSoup(
            reader.get("/n26/design/gallery/?level=primitives").content, "html.parser"
        )
        link = page.select_one('a[href="?level=primitives&compare=1"]')
        assert link.get_text(strip=True) == "Compare React and Cotton"

    @pytest.mark.parametrize(
        ("slug", "example", "component"),
        [
            ("section-nav", "sections", "SectionNav"),
            ("pick-list", "grouped", "PickList"),
            ("share", "share", "Share"),
            ("form-page", "frame", "WorkflowPage"),
            ("form-section", "groups", "FormSection"),
            ("record-table", "campaigns", "CampaignListRow"),
            ("record-table", "menu", "GangListRow"),
        ],
    )
    def test_paired_examples_open_with_their_react_source(
        self, reader, slug, example, component
    ):
        path = f"/n26/design/c/{slug}/"
        response = reader.get(path, {"source": example})
        page = BeautifulSoup(response.content, "html.parser")
        section = page.select_one(f"#demo-{example}")
        assert section.select_one('[data-react-name="gallery-examples"]')
        assert f"<{component}" in section.code.get_text()
        assert section.select_one("[data-demo-code]").get("hidden") is None
        assert page.find("a", href=f"/n26/design/gallery/?component={slug}&compare=1")

    def test_every_react_file_appears_in_one_example(self):
        files = {
            path.relative_to(REACT_ROOT).with_suffix("").as_posix()
            for path in REACT_ROOT.glob("*/*.tsx")
        }
        seen = [demo.react_example for item in COMPONENTS for demo in item.react_demos]
        assert files and sorted(seen) == sorted(files)

    @pytest.mark.parametrize(
        ("slug", "demo", "exports"),
        [
            ("filter-form", "search-and-filter", ("FilterForm", "FilterChoice")),
            ("bulk-selection", "campaign-assets", ("BulkSelection",)),
            (
                "counter-adjustment",
                "at-the-minimum",
                ("CounterAdjustment", "CounterChangeField"),
            ),
        ],
    )
    def test_react_component_has_its_own_page_without_a_cotton_template(
        self, reader, slug, demo, exports
    ):
        path = f"/n26/design/c/{slug}/"
        response = reader.get(path)
        assert response.status_code == 200
        page = BeautifulSoup(response.content, "html.parser")
        assert "React only" in page.h1.get_text()
        assert page.select_one("a[href='#react-api']")
        assert not page.select(
            "#api, a[href='#api'], a[href*='cotton='], a[href*='compare=1']"
        )
        for name in exports:
            assert page.select_one(f"#react-api #{name}")
            assert name not in catalog.standalone_react_names()
            assert catalog.REACT_COMPONENTS[name].slug == slug
        assert page.select_one(f"#demo-{demo} [data-react-name='gallery-examples']")
        assert reader.get(path, {"cotton": demo}).status_code == 404
        (group,) = self.groups(reader, component=slug)
        assert group["entries"]
        for entry in group["entries"]:
            (example,) = entry["examples"]
            assert example["implementation"] == "React"
            preview = reader.get(example["preview"])
            assert preview.status_code == 200
            assert b"gallery-examples" in preview.content

    def test_a_react_example_can_stand_alone(self, reader):
        path = "/n26/design/c/search-bar/"
        page = BeautifulSoup(reader.get(path).content, "html.parser")
        section = page.select_one("#demo-live-filter")
        assert section and "React" in section.h3.get_text()
        assert section.select_one('[data-react-name="gallery-examples"]')
        source = (REACT_ROOT / "search-bar/05-live-filter.tsx").read_text().strip()
        assert section.code.get_text().strip() == source
        host = section.select_one('[data-react-name="gallery-code"]')
        assert "alternate" not in json.loads(
            page.find(id=host["data-react-props"]).string
        )
        assert reader.get(path, {"cotton": "live-filter"}).status_code == 404
        (group,) = self.groups(reader, component="search-bar")
        (example,) = group["entries"][0]["examples"]
        assert example["title"] == "Live filter"
        assert example["implementation"] == "React"
        assert example["source"] == f"{path}?source=live-filter#demo-live-filter"
        for query in ("", "?react=1"):
            preview = reader.get(f"/n26/design/example/search-bar/live-filter/{query}")
            assert preview.status_code == 200
            assert b"gallery-examples" in preview.content
        view = reader.get("/n26/design/view/search-bar/")
        assert b'placeholder="Search lists"' in view.content
        search = catalog.get("search-bar")
        assert search is not None
        assert not any(demo.slug == "live-filter" for demo in search.paired_demos)

    def test_matching_examples_have_adjacent_previews(self, reader):
        for level in LEVELS:
            if not level.paired_components:
                continue
            groups = self.groups(reader, level=level.anchor, compare="1")
            for item, group in zip(level.paired_components, groups, strict=True):
                assert group["anchor"] == item.slug
                assert group["total"] == len(item.demos)
                for demo, (react, cotton) in zip(
                    item.paired_demos, group["pairs"], strict=True
                ):
                    assert cotton["implementation"] == "Cotton"
                    assert react["implementation"] == "React"
                    (left,), (right,) = react["examples"], cotton["examples"]
                    assert left["title"] == right["title"] == demo.title
                    assert left["preview"] == right["preview"] + "?react=1"
                    assert f"cotton={demo.slug}#{demo.dom_id}" in right["source"]
                    assert "gallery-examples" not in cotton["document"]
                    preview = BeautifulSoup(react["document"], "html.parser")
                    host = preview.select_one('[data-react-name="gallery-examples"]')
                    assert "data-react-fallback" not in host.attrs
                    props = json.loads(preview.find(id=host["data-react-props"]).string)
                    assert props == {"example": f"{item.slug}/{demo.slug}"}

    def test_code_links_show_the_source_used_in_each_preview(self, reader):
        (group,) = self.groups(reader, component="button", compare="1")
        react, cotton = group["pairs"][0]
        for entry, other in ((cotton, react), (react, cotton)):
            (sample,) = entry["examples"]
            doc = BeautifulSoup(reader.get(sample["source"]).content, "html.parser")
            section = doc.select_one("#demo-variants")
            code = section.select_one("code").get_text().strip()
            controls = section.select_one('[data-react-name="gallery-code"]')
            props = json.loads(doc.find(id=controls["data-react-props"]).string)
            assert "hidden" not in section.find(id=props["panelId"]).attrs
            assert props["alternate"]["sourceHref"] == other["examples"][0]["source"]
            assert props["alternate"]["href"] == other["href"]
            # If the controls fail to mount, the links still switch renderer
            # and hide code without discarding the selected example.
            assert [a["href"] for a in controls.select("a")] == [
                other["examples"][0]["source"],
                entry["href"],
            ]
            preview = reader.get(sample["preview"])
            assert preview.status_code == 200
            if entry["implementation"] == "React":
                assert code == (REACT_ROOT / "button/variants.tsx").read_text().strip()
                assert b"gallery-examples" in preview.content
            else:
                assert "<c-ui.button" in code
                assert b"gallery-examples" not in preview.content

    def test_a_missing_demo_leaves_the_other_cards_available(self, reader, monkeypatch):
        from n26.designsystem import catalog

        discover = catalog.demos_for
        monkeypatch.setattr(
            catalog,
            "demos_for",
            lambda slug: () if slug == "button" else discover(slug),
        )
        groups = self.groups(reader, level="primitives")
        entries = {
            entry["name"]: entry for group in groups for entry in group["entries"]
        }
        assert entries["button"]["examples"] == []
        assert entries["link"]["examples"]
        (group,) = self.groups(reader, component="button")
        assert group["entries"] == [entries["button"]]

    def test_number_of_examples_does_not_drive_database_reads(
        self, reader, django_assert_max_num_queries
    ):
        self.groups(reader, component="link")
        with django_assert_max_num_queries(6):
            self.groups(reader, level="primitives")
        with django_assert_max_num_queries(6):
            self.groups(reader, level="primitives", compare="1")

    @pytest.mark.parametrize("slug", ["button", "checkbox"])
    def test_all_examples_are_the_first_gallery_destination(self, reader, slug):
        component = catalog.get(slug)
        page = BeautifulSoup(
            reader.get(f"/n26/design/c/{slug}/").content, "html.parser"
        )
        nav = page.select_one('nav[aria-label="Implementation"]')
        first = nav.find("a")
        assert first["href"] == f"/n26/design/gallery/?component={slug}"
        assert first.get_text(strip=True) == f"All {len(component.demos)} examples"

    def test_all_variants_fit_in_one_group(self, reader):
        (group,) = self.groups(reader, component="button")
        cards = group["entries"]
        assert all(len(card["examples"]) == 1 for card in cards)
        for card, demo in zip(cards, catalog.get("button").demos, strict=True):
            assert card["href"] == demo.detail_url("button")
            assert card["examples"][0]["implementation"] == (
                "React" if demo.react_example else "Cotton"
            )
        assert [card["examples"][0]["title"] for card in cards] == [
            d.title for d in next(c for c in COMPONENTS if c.slug == "button").demos
        ]

    def test_isolated_example_uses_the_same_control_and_form_errors(self, reader):
        response = reader.get("/n26/design/example/field/form-errors/")
        assert response.headers["X-Frame-Options"] == "SAMEORIGIN"
        sample = BeautifulSoup(response.content, "html.parser")
        canvas = sample.select_one("[data-gallery-example]")
        assert canvas.select_one("input").get("value") == "not-an-email"
        assert "Enter a valid email address" in canvas.get_text()
        assert not sample.select("aside")

    @pytest.mark.parametrize(
        "url",
        [
            "gallery/?component=unknown",
            "gallery/?level=unknown",
            "example/unknown/variants/",
            "example/button/unknown/",
            "example/button/unknown/?react=1",
            "example/textarea/basic/?react=1",
            "c/button/?cotton=unknown",
        ],
    )
    def test_unknown_entries_are_not_rendered(self, reader, url):
        assert reader.get(f"/n26/design/{url}").status_code == 404

    @pytest.mark.parametrize(
        "url",
        [
            "gallery/",
            "gallery/?compare=1",
            "react/ui/",
            "example/button/variants/",
            "example/button/variants/?react=1",
        ],
    )
    @pytest.mark.django_db
    def test_staff_only(self, client, url):
        assert client.get(f"/n26/design/{url}").status_code == 302


class TestGalleryPageShell:
    @pytest.mark.parametrize(
        "name",
        [
            "index",
            "gallery",
            "theming",
            "tokens",
            "react",
            "react_ui",
            "print_lab",
            "card_lab",
            "texture_lab",
            "refinement_lab",
        ],
    )
    def test_gallery_destinations_share_the_page_header_and_current_navigation(
        self, reader, name
    ):
        from django.urls import reverse

        from n26.designsystem.pages import PAGES

        response = reader.get(reverse(f"designsystem:{name}"))
        assert response.status_code == 200
        page = BeautifulSoup(response.content, "html.parser")
        assert len(page.select("[data-gallery-page]")) == 1
        header = page.select_one("[data-gallery-page-header]")
        assert header.h1.get_text(strip=True) == PAGES[name].title
        assert PAGES[name].intro in header.get_text()
        assert page.select_one("[data-gallery-page-body]") is not None
        assert not page.select("[data-gallery-page-body] h1")
        gallery_nav = page.select_one('[data-react-name="gallery-nav"]')
        current = gallery_nav.select('a[aria-current="page"]')
        assert len(current) == 1
        assert current[0]["href"] == reverse(f"designsystem:{name}")


class TestRefinementNavigation:
    @pytest.mark.parametrize(
        "case", ["density", "hierarchy", "alignment", "disclosure"]
    )
    def test_examples_are_linked_directly_with_the_current_case_marked(
        self, reader, case
    ):
        response = reader.get("/n26/design/refinement/", {"case": case})
        page = BeautifulSoup(response.content, "html.parser")
        nav = page.select_one('nav[aria-label="Design examples"]')
        assert {link["href"] for link in nav.select("a")} == {
            f"/n26/design/refinement/?case={slug}"
            for slug in ("density", "hierarchy", "alignment", "disclosure")
        }
        assert all(
            link["href"].endswith(f"case={case}")
            for link in nav.select('a[aria-current="page"]')
        )
        assert len(nav.select('a[aria-current="page"]')) == 2
        assert page.select_one('[name="case"]') is None
        notes = page.find("summary", string="Review notes").parent
        assert not notes.has_attr("open")


def test_post_cycle_gallery_distinguishes_unknown_empty_and_paid(reader):
    page = reader.get("/n26/design/c/post-cycle-summary/")
    soup = BeautifulSoup(page.content, "html.parser")
    groups = [
        heading.find_parent("section")
        for heading in soup.select("h2")
        if heading.get_text(strip=True).startswith("Post-cycle sequence")
        and heading.find_parent("section")
    ]
    assert len(groups) == 2
    assert groups[0].select_one("details:not([open]) > summary") is not None
    assert groups[1].select_one("details[open] table") is not None
    mixed, known = (group.get_text(" ", strip=True) for group in groups)
    assert "Check sequence" in mixed
    assert "2 actions in progress" in mixed
    assert "Payment pending" in mixed
    assert "None available" in known
    assert "0¢ received" in known
    zero = groups[1].select_one("a[href='#receipt']")
    assert zero is not None
    host = zero.find_parent(attrs={"data-react-name": "help"})
    receipt = json.loads(soup.find(id=host["data-react-props"]).string)
    assert receipt["triggerContent"] == "0¢ received"
    assert "0¢ in entry credits for Downtime." in receipt["paragraphs"]


class TestShellHireRedirect:
    def test_redirects_to_a_known_sample_entry(self, reader):
        here = reverse("designsystem:shell_hire")
        response = reader.post(here, {"hire": "gang-queen"})
        assert response.status_code == 302
        assert response["Location"] == f"{here}?hire=gang-queen"
        follow = reader.get(response["Location"])
        assert follow.status_code == 200
        assert "Gang Queen" in follow.content.decode()

    @pytest.mark.parametrize("hire", ["", "unknown", "foo&evil=1", "//evil.com"])
    def test_drops_unknown_or_crafted_hire_values(self, reader, hire):
        here = reverse("designsystem:shell_hire")
        response = reader.post(here, {"hire": hire})
        assert response.status_code == 302
        assert response["Location"] == here


@pytest.mark.django_db
def test_texture_lab_requires_staff(client):
    url = reverse("designsystem:texture_lab")
    assert client.get(url).status_code == 302


def test_texture_lab_renders_sample_fighters(reader):
    response = reader.get(reverse("designsystem:texture_lab"))
    assert response.status_code == 200
    names = [member["card"]["name"] for member in response.context["lab"]["fighters"]]
    assert len(set(names)) == 3
    assert 'data-react-name="texture-lab"' in response.content.decode()


@pytest.mark.django_db
def test_card_lab_requires_staff(client):
    assert client.get(reverse("designsystem:card_lab")).status_code == 302
    client.force_login(get_user_model().objects.create_user("player"))
    assert client.get(reverse("designsystem:card_lab")).status_code == 302


def test_card_lab_pairs_roster_and_print_examples(reader):
    from n26.tests.fixtures import island_props

    response = reader.get(reverse("designsystem:card_lab"))
    cases = island_props(response.content, "card-lab")["cases"]
    page = BeautifulSoup(response.content, "html.parser")
    by_label = {example["label"]: example["selections"] for example in cases}
    assert {"Dead", "Critical injury", "Pet", "Vehicle", "Veteran"} <= by_label.keys()
    assert [s["owner"]["card"]["rating"] for s in by_label["Champion"]] == [
        260,
        205,
        190,
    ]
    for selections in by_label.values():
        for sample in selections:
            card = sample["owner"]["card"]
            assert sample["owner"]["menu"]
            assert not sample["visitor"]["menu"]
            assert not sample["visitor"]["editHref"]
            paper = page.select_one(f"template#paper-{sample['key']}")
            assert (
                paper.select_one(".n26-print-card-title").get_text(
                    strip=True, types=None
                )
                == card["name"]
            )
            assert (
                paper.select_one(".n26-print-card-badge").get_text(
                    strip=True, types=None
                )
                == f"{card['rating']}¢"
            )
            assert "Primary skill" not in paper.decode_contents()


@pytest.mark.parametrize(
    "component, selector",
    [("site-footer", "footer"), ("model-card", ".n26-model-card")],
)
def test_only_textured_cotton_example_mounts_a_surface(reader, component, selector):
    response = reader.get(f"/n26/design/c/{component}/")
    page = BeautifulSoup(response.content, "html.parser")
    plain, textured = page.select(f"#demo-textures .demo-canvas {selector}")
    assert plain.select_one('[data-react-name="surface-texture"]') is None
    host = textured.select_one('[data-react-name="surface-texture"]')
    assert host is not None
    seed = json.loads(page.find(id=host["data-react-props"]).string)
    assert seed == (
        "cotton-vesna-krail-textured" if component == "model-card" else None
    )


@pytest.mark.parametrize(
    "path", ["shell/gang", "c/view-gang-sheet", "view/view-gang-sheet"]
)
def test_gang_previews_use_the_live_roster_and_info_rows(reader, path):
    page = BeautifulSoup(reader.get(f"/n26/design/{path}/").content, "html.parser")
    host = page.select_one('[data-react-name="gang-sheet"]')
    assert host is not None
    props = json.loads(page.find(id=host["data-react-props"]).string)
    assert props["commands"] is None
    assert not props["layout"]["href"]
    assert props["links"]["hire"] == reverse("designsystem:shell_hire")
    assert len(props["members"]) == len(host.select(".n26-model-card-fallback")) == 5
    assert props["layout"]["order"] == [
        m["card"]["stored"]["id"] for m in props["members"]
    ]
    assert all(m["editHref"] and m["equipHref"] and m["menu"] for m in props["members"])
    labels = [row["label"] for row in props["details"]]
    assert "Rules" in labels
    assert [
        term.get_text(strip=True) for term in host.select("#gang-details dt")
    ] == labels

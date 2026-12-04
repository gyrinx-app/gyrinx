"""Check rendered gallery content because missing templates and demo directories can return
fallback pages without raising errors.
"""

import json
import re
from html import unescape

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model

from n26.core import icons
from n26.core.forms import EditCampaignForm

#: CSS class identifying the shared c-n26.founding-mark rendering.
MARK = "text-violet-600"


@pytest.fixture
def reader(client, db):
    """Authenticated staff client for the gallery."""
    user = get_user_model().objects.create_user(
        "gallery-reader", "gallery-reader@example.com", "password", is_staff=True
    )
    client.force_login(user)
    return client


def test_rich_text_demo_links_widget_to_help(reader):
    response = reader.get("/n26/design/c/rich-text/")
    assert response.status_code == 200
    page = BeautifulSoup(response.content, "html.parser")
    widget = page.select_one("textarea[aria-describedby]")
    assert widget is not None
    help_id = widget["aria-describedby"]
    assert page.find(id=help_id).get_text(strip=True)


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
    """Mark components that mount React in both navigation and page titles."""

    def test_components_are_marked_from_their_templates(self):
        from n26.designsystem import catalog

        react = {c.slug for c in catalog.COMPONENTS if c.uses_react}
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
        # Do not infer React usage from unrelated components in the shared n26 folder.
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
        from n26.designsystem import introspect

        (tmp_path / "widget").mkdir()
        (tmp_path / "widget" / "index.html").write_text("<c-ui.widget.impl />")
        (tmp_path / "widget" / "impl.html").write_text(
            '{% react_host "widget" props %}{% endreact_host %}'
        )
        (tmp_path / "plain.html").write_text("<c-ui.widget.impl />")
        monkeypatch.setattr(introspect, "ROOTS", (tmp_path,))
        introspect._mounts_react.cache_clear()
        try:
            assert introspect.mounts_react("widget/index.html")

            assert not introspect.mounts_react("plain.html")
        finally:
            introspect._mounts_react.cache_clear()

    def test_the_sidebar_and_title_show_the_mark(self, reader):
        react_page = reader.get("/n26/design/c/pick-list/").content.decode()
        plain_page = reader.get("/n26/design/c/button/").content.decode()

        # Both pages include the sidebar marks; check their headings separately.
        assert 'aria-label="Uses React"' in plain_page
        title = re.search(r"<h1.*?</h1>", react_page, re.S).group(0)
        assert "React" in title
        plain_title = re.search(r"<h1.*?</h1>", plain_page, re.S).group(0)
        assert "React" not in plain_title


class TestHelpPopoverGallery:
    @pytest.mark.parametrize("slug", ["help-popover", "section"])
    def test_heading_help_mounts_with_its_accessible_label_and_explanation(
        self, reader, slug
    ):
        import json

        response = reader.get(f"/n26/design/c/{slug}/")
        assert response.status_code == 200
        page = BeautifulSoup(response.content, "html.parser")
        host = page.select_one('[data-react-name="help"]')
        props = json.loads(page.find(id=host["data-react-props"]).string)
        assert props == {
            "label": "About campaign assets",
            "paragraphs": [
                "Track territories and other assets that gangs can claim and transfer."
            ],
        }
        assert host.select_one('details summary[aria-label="About campaign assets"]')
        assert "could not be rendered" not in page.get_text().lower()


class TestReactDemo:
    """Staff can compare React and Cotton without seeded library content."""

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
        import json

        response = reader.get("/n26/design/react/model-preview/")
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        hosts = soup.select('[data-react-name="model-preview"]')
        stored = soup.select_one('[data-react-name="model-card-demo"]')
        assert stored is not None
        stored_props = json.loads(soup.find(id=stored["data-react-props"]).string)
        assert stored_props["card"]["stored"]["id"] == "vesna-krail-edit"
        assert stored_props["card"]["weapons"]
        examples = soup.select("[data-stored-example]")
        assert len(examples) == 2
        for example in examples:
            reference = example.select_one("[data-preview-reference]")
            host = example.select_one('[data-react-name="model-card-demo"]')
            props = json.loads(soup.find(id=host["data-react-props"]).string)["card"]
            assert (
                reference.select_one('a[aria-label^="Rename "]')["href"]
                == props["stored"]["renameHref"]
            )
            assert reference.select_one('button[aria-label="Add one to XP"]')
            assert reference.select_one('button[aria-label^="More for Mesh armour"]')
            assert [
                link.get_text(strip=True)
                for link in reference.select('a[href="#status"]')
            ] == [props["stored"]["statusLabel"] or "Active"]
        assert "Veteran" in examples[1].get_text()
        assert "Long-range targeting sight" in examples[1].get_text()
        assert len(hosts) == 3
        for reference, host in zip(
            soup.select("[data-preview-reference]")[:3], hosts, strict=True
        ):
            props = json.loads(soup.find(id=host["data-react-props"]).string)
            assert props["name"] in reference.get_text()
            assert f"{props['rating']}¢" in reference.get_text()
            assert "id" not in props
        assert "Cargo crawler" in response.content.decode()

    @pytest.mark.django_db
    def test_the_comparison_requires_staff(self, client):
        assert client.get("/n26/design/react/model-preview/").status_code == 302


class TestTheSidebar:
    """List every catalogue component in the filterable sidebar and its native fallback."""

    def _nav(self, reader, address):
        import json

        soup = BeautifulSoup(reader.get(address).content, "html.parser")
        host = soup.select_one("[data-react-name='gallery-nav']")
        return host, json.loads(soup.find(id=host["data-react-props"]).string)

    def test_every_component_is_listed_with_its_filter_term(self, reader):
        from n26.designsystem import catalog

        _, props = self._nav(reader, "/n26/design/")
        listed = [c["slug"] for g in props["groups"] for c in g["components"]]
        assert listed == [c.slug for c in catalog.COMPONENTS]
        assert [g["name"] for g in props["groups"]] == [g.name for g in catalog.GROUPS]
        button = next(
            c for g in props["groups"] for c in g["components"] if c["slug"] == "button"
        )
        assert button["term"] == "button c-ui.button actions"
        assert button["href"] == "/n26/design/c/button/"
        assert props["shell"]["href"] == "/n26/design/shell/"

    def test_the_page_or_component_being_read_is_current(self, reader):
        host, props = self._nav(reader, "/n26/design/tokens/")
        assert [p["label"] for p in props["pages"] if p["current"]] == ["Tokens"]
        assert not any(g["current"] for g in props["groups"])
        assert not any(c["current"] for g in props["groups"] for c in g["components"])
        (marked,) = host.select("[aria-current='page']")
        assert marked["href"] == "/n26/design/tokens/"

        host, props = self._nav(reader, "/n26/design/c/button/")
        assert not any(p["current"] for p in props["pages"])
        assert [g["name"] for g in props["groups"] if g["current"]] == ["Actions"]
        current = [
            c["slug"] for g in props["groups"] for c in g["components"] if c["current"]
        ]
        assert current == ["button"]

        (marked,) = host.select("[aria-current='page']")
        assert marked["href"] == "/n26/design/c/button/"

    def test_the_fallback_has_the_links_and_no_alpine(self, reader):
        host, props = self._nav(reader, "/n26/design/")
        hrefs = {a["href"] for a in host.select("a")}
        assert {p["href"] for p in props["pages"]} <= hrefs
        assert {c["href"] for g in props["groups"] for c in g["components"]} <= hrefs
        assert host.select_one("#component-filter") is not None
        assert not host.select("[x-data], [x-model], [x-show], [x-text], [x-cloak]")


class TestTheQuickSwitchersPage:
    """Render quick-switcher props, parts and demos."""

    def test_all_demos_render_rather_than_falling_back(self, reader):
        page = reader.get("/n26/design/c/quick-switcher/").content.decode()
        # Check demo output as well as titles because a missing demo directory renders a
        # fallback.
        assert "The chevron on its own" in page
        assert "A long list, narrowed" in page
        assert "#the-rust-sermon" in page


class TestTheFilterMenuPage:
    """Render the filter-menu island and its apply-event demo."""

    def test_the_demos_render_the_island_outside_the_listener(self, reader):
        import json

        page = reader.get("/n26/design/c/filter-menu/").content.decode()
        assert "Basic" in page
        assert "Apply and cancel" in page
        soup = BeautifulSoup(page, "html.parser")
        hosts = soup.select("[data-react-name='filter-menu']")
        assert len(hosts) >= 4
        for host in hosts:
            assert host.select("[x-data], [x-show], [x-model]") == []
            props = json.loads(soup.find(id=host["data-react-props"]).string)
            assert props["options"]
        apply = soup.find(attrs={"@filter-apply": True})
        assert apply is not None
        assert apply.select_one("[data-react-name='filter-menu']") is not None


class TestTheSharePage:
    """Render share props and both demos."""

    def test_the_demos_render_rather_than_falling_back(self, reader):
        page = reader.get("/n26/design/c/share/").content.decode()
        assert "data-react-fallback" in page
        assert 'aria-label="Share"' in page
        assert "This gang is unlisted" in page


class TestTheButtonPage:
    """Document native disabled attributes rather than an unsupported disabled prop."""

    def test_the_page_says_a_false_disabled_attribute_is_still_disabled(self, reader):
        page = unescape(reader.get("/n26/design/c/button/").content.decode())
        assert ":attrs" in page
        assert "{'disabled': True}" in page
        assert 'disabled="False"' in page

    def test_the_disabled_demo_renders_rather_than_falling_back(self, reader):
        page = reader.get("/n26/design/c/button/").content.decode()
        assert "Disabled, links and content" in page
        assert re.search(r"<button[^>]*\bdisabled\b", page)


class TestThePictureBoxPage:
    """Render stored and empty picture-box states."""

    def test_both_demos_render_rather_than_falling_back(self, reader):
        page = reader.get("/n26/design/c/picture-box/").content.decode()
        assert "No picture yet" in page
        assert "A picture stored" in page
        # Require the actual input and Remove control, not only a demo title.
        assert 'id="demo-picture-stored"' in page
        assert "Remove picture" in page


class TestTheActivityCardPage:
    """Render activity-card props, parts and demos."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/activity-card/").content.decode()
        assert "An action with figures" in page
        assert "An action with none" in page
        assert "Inside another box" in page
        assert "A primary action beside completion" in page
        assert "Visit Trading Post" in page
        assert "Complete action" in page
        start = page.index("An action with none")
        end = page.index("Inside another box", start)
        assert "Remaining" not in page[start:end]


class TestTheActivitiesSquarePage:
    """Render the activities square and its permission-dependent controls."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/activities-square/").content.decode()
        assert "Current action" in page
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
        assert "Current action" in combined.get_text()
        assert "Pay ransom" in combined.get_text()
        assert "Clean House" in combined.get_text()
        for square in (standalone, no_history):
            assert "Current action" not in square.get_text()
            assert square.find("form") is None
        assert "No history for this gang yet." not in no_history.get_text()


class TestTheFoundingMarkPage:
    """Use the shared founding mark in each displayed location."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/founding-mark/").content.decode()
        assert "The mark" in page
        assert "Sizes" in page
        assert "Where it is drawn" in page
        assert "Both blocks on an equip rail" in page
        assert MARK in page
        assert "Founding Trade Points" in page
        assert "Trading Post visit" in page
        assert "Available" in page
        assert "Remaining" in page
        assert "not against the visit" in page
        assert "Manage visit" in page


class TestTheStashPage:
    """Render the stash notice slot with gang-sheet context."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/stash/").content.decode()
        assert "The Trading Post line in the notice" in page
        assert "A visit that cannot start yet" in page
        assert "Trading Post visit open" in page
        assert "Set up Trading Post visit" in page
        label = page.index("Set up Trading Post visit")
        control = page[page.rindex("<", 0, page.rindex("<", 0, label)) : label]
        assert "disabled" in control
        assert "You can have only one of these actions open at a time." in page
        assert "Set up TP visit" not in page
        assert (
            'Mesh armour (x2)</span><span>&nbsp;<span class="tabular-nums">15¢' in page
        )
        assert "Mesh armour, Mesh armour" not in page
        assert "Stub gun (x2)" not in page


class TestTheCountOnAModelCardLine:
    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/model-card/").content.decode()
        assert "Stimm-slug (25¢) (x2)" in page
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
        assert page.count('aria-label="More for Stimm-slug (25¢)"') == 2


class TestThePetOnAModelCard:
    """Link pet cards to their owners and identify pets beside their granting equipment."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/model-card/").content.decode()
        assert 'aria-label="Owned by Vesna Krail"' in page
        assert 'href="#model-vesna-krail"' in page
        assert page.count('id="model-vesna-krail"') == 1
        assert str(icons.resolve("cat").body) in page
        assert "In the stash" in page
        assert "Phyrr Cat (pet) (120¢) (Fang)" in page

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
        """Give each card variant a unique anchor so pet-owner links identify one card."""
        import re

        page = reader.get(url).content.decode()
        anchors = re.findall(r'id="(model-[^"]+)"', page)
        assert len(anchors) >= at_least
        assert sorted(anchors) == sorted(set(anchors))

    def test_the_stash_line_names_the_pet(self, reader):
        page = reader.get("/n26/design/c/stash/").content.decode()
        assert "Cyber-mastiff (pet) (Rust)" in page


class TestTheHeaderBandSpecimens:
    """Exercise header layout with short and long model and owner names."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        from n26.designsystem import sampledata

        card = sampledata.model_card_header_short()
        assert card.trade_points_left is not None and card.founding_budget
        assert card.rating and card.profile_name and card.owned_by
        assert card.image_url
        assert card.id == ""
        page = reader.get("/n26/design/c/model-card/").content.decode()
        assert "3 TP" in page
        assert "390¢" in page
        assert "Escher Death-Maiden" in page
        assert 'aria-label="Owned by Vesna Krail"' in page
        import re

        band = page.split('id="demo-header"', 1)[1].split('id="demo-digital"')[0]
        assert len(re.findall(">\\s*Active\\s*<", band)) == 4
        from bs4 import BeautifulSoup

        band = page.split('id="demo-header"', 1)[1].split('id="demo-digital"')[0]
        document = BeautifulSoup(band, "html.parser")
        active = document.find(string=lambda value: value and value.strip() == "Active")
        assert active is not None
        figures = active.find_parent("div", class_="tabular-nums")
        assert figures is not None
        assert "whitespace-nowrap" in figures["class"]
        assert "390¢" in figures.get_text(" ", strip=True)
        from n26.designsystem import sampledata

        card = sampledata.model_card_header_badged()
        assert card.status_label == "Critically Injured"
        band = page.split('id="demo-header"', 1)[1].split('id="demo-digital"')[0]
        assert "Critically Injured" in band
        from n26.designsystem import sampledata

        for name in (
            sampledata.SHORT_HEADER_NAME,
            sampledata.LONG_HEADER_NAME,
            sampledata.SHORT_HEADER_OWNER,
            sampledata.LONG_HEADER_OWNER,
        ):
            assert name in page

    def test_the_specimens_carry_nothing_below_the_statline(self):
        """Keep header specimens free of weapon and gear sections that would obscure the
        header comparison.
        """
        from n26.designsystem import sampledata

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
    """The gallery supplies the action summary demos without library data."""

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


class TestTheRadioCardsPage:
    """Render radio-card props, parts and demos."""

    def test_both_demos_render_rather_than_falling_back(self, reader):
        page = reader.get("/n26/design/c/radio-cards/").content.decode()
        assert "One of these" in page
        assert "No badges, no detail, and a wider card" in page
        assert "A sentence-long name wraps" in page
        assert "Lines of detail under the description" in page
        # Require rendered demo content because a missing directory returns a fallback.
        assert 'name="demo-gang-type"' in page
        assert 'name="demo-purpose"' in page
        assert 'name="demo-campaign-type"' in page
        assert 'name="demo-scope"' in page


class TestTheTickListPage:
    """Render tick-list props and demo content."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/tick-list/").content.decode()
        assert "A list to tick" in page
        assert 'name="skills"' in page
        assert 'value="library.skill:1"' in page
        assert 'title="From Keen-eyed"' in page
        assert "disabled" in page


class TestTheChoicePicksPage:
    """Render choice-picks props and both demo states."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/choice-picks/").content.decode()
        assert "A choice part-way made" in page
        assert "With no room left" in page
        assert 'name="remove"' in page
        assert 'value="library.pickable:3"' in page
        assert 'aria-label="Remove Cawdor"' in page
        assert 'aria-label="Add Ironhead Squats"' in page


class TestTheRollPages:
    """Render roll controls and result panels in each demo state."""

    def test_the_controls_page_draws_both_ways_to_record_a_roll(self, reader):
        page = reader.get("/n26/design/c/roll-table/").content.decode()
        assert "table" in page
        assert 'value="roll"' in page
        assert 'name="rolled"' in page

    def test_the_panel_page_draws_its_three_states(self, reader):
        page = reader.get("/n26/design/c/roll-result/").content.decode()
        assert "Landed on a result" in page
        assert "Already applied" in page
        assert 'aria-label="A die showing 2"' in page
        assert 'aria-label="Add Out Cold"' in page
        assert "High enough for" in page


class TestTheOwnedDialogsPage:
    """Render owned-equipment confirmation dialogs."""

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

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/owned-dialog/").content.decode()
        assert "Fitting an accessory" in page
        assert "Telescopic sight — 25¢" in page
        assert "Gun stabiliser — 30¢" in page
        assert "Taking an accessory off a gun" in page
        assert "Take Telescopic sight off Meltagun?" in page
        assert "The model keeps it." in page
        assert 'value="held"' in page
        assert "Selling a gun with something bolted to it" in page
        assert 'value="stash"' in page
        assert 'value="sell"' in page
        assert "78¢ for the gun alone" in page
        assert "Everything goes together. 91¢." in page


class TestTheSelectPage:
    """Render select demo content."""

    def test_the_multiple_demo_draws_a_list_not_a_dropdown(self, reader):
        page = reader.get("/n26/design/c/select/").content.decode()
        assert "The chosen row is marked" in page
        assert 'name="demo-profile-types"' in page
        assert "n26-select-multiple" in page
        assert "Fighter" in page
        assert "Vehicle" in page


class TestTheFilterSelectsPage:
    """Render filter-select props and demos with the native select preserved."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/filter-select/").content.decode()
        assert "A list worth searching" in page
        assert "Too short to be worth it" in page
        assert "Several at once" in page
        assert (
            len(re.findall('data-react-module="[^"]*/filter-select-[^"]+\\.js"', page))
            == 2
        )
        assert 'name="weapon"' in page
        assert 'value="7"' in page
        assert "Digi-laser" in page
        assert 'name="traits"' in page


class TestTheStatlineEditorInTheGallery:
    """Show matching statline columns in the display and editor demos."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/statline/").content.decode()
        for field in ("movement", "weapon_skill", "leadership", "intelligence"):
            assert f'name="{field}"' in page
        assert 'value="5&quot;"' in page
        assert "Nothing typed yet" in page
        assert 'placeholder="3+"' in page
        assert "Movement is longer than 10 characters" in page
        assert 'value="five inches or so"' in page


class TestTheGangTypeBadgeInTheGallery:
    """Render gang-type artwork supplied as content."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/flair-link/").content.decode()
        assert "c-n26.flair.gang-type" in page
        assert 'fill="currentColor"' in page
        assert "Underhive Outcasts" in page


class TestProseInsideCVarsIsNotAPropList:
    """Exclude comments inside c-vars from prop declarations and slot detection. A word in
    prose must not hide a public slot with that name.
    """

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
        """Keep an inline c-vars comment for the prop and slot parsing tests above."""
        import re

        from n26.designsystem.introspect import _CVARS, api_for

        raw = api_for("n26/profile_picker/index.html").path.read_text()
        assert re.search(r"\{%\s*comment\s*%\}", _CVARS.search(raw).group(1))


class TestTheIconPage:
    """The installed library is searchable without rendering it all at once."""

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
    """Render composition previews using the same input structures as their components."""

    def test_the_home_shell_lists_its_gangs(self, reader):
        page = reader.get("/n26/design/shell/").content.decode()
        assert "The Ashen Choir" in page
        assert "Goliath (HoC)" in page

    def test_the_gang_shell_draws_the_activities_square(self, reader):
        """Render the activities square beside the stash and roster cards."""
        page = reader.get("/n26/design/shell/gang/").content.decode()
        assert "Spend founding TP" in page
        assert "Complete action" in page
        # The stash sits below the activities square.
        assert page.index("Spend founding TP") < page.index(">Stash</span>")

    def test_a_range_menu_with_two_thumbs_binds_both(self, reader):
        """Bind both range inputs to their respective caller values."""
        page = reader.get("/n26/design/c/range-menu/").content.decode()
        assert 'aria-label="Minimum"' in page and 'aria-label="Maximum"' in page
        assert ':value="lowCost"' in page and ':value="highCost"' in page
        assert "{% if" not in page

    def test_the_campaign_shell_draws_the_tables(self, reader):
        """Populate gang and asset tables from the sample sheet and render each declared
        slot.
        """
        page = reader.get("/n26/design/shell/campaign/").content.decode()
        assert "Territory campaign" in page
        assert "Gravebolt Kin" in page
        # Sample users provide names but no profiles, so no account badge is displayed.
        from n26.tests.fixtures import island_props

        rows = island_props(page, "campaign-gangs")["gangs"]
        for gang_type, owner in [("Goliath (HoC)", "marta"), ("Escher (HoB)", "tom")]:
            row = next(row for row in rows if row["type"] == gang_type)
            assert row["owner"]["name"] == owner
            assert row["owner"]["badge"] is None
        # Use account labels for other players and You for the arbitrator's own actions.
        assert re.search(r"<td[^>]*>\s*<span[^>]*>vey<", page)
        assert re.search(r"<span[^>]*font-medium[^>]*>ossian<", page)
        assert ">You</span>" in page
        assert "Old Ruins by the sump" in page
        assert "Reputation" in page
        assert any(
            not entry["held"]
            for entry in island_props(page, "campaign-assets")["entries"]
        )
        assert "Record battle" in page
        assert "Old Ruins went to The Ashen Choir" in page

    def test_the_new_gang_shell_offers_its_types(self, reader):
        page = reader.get("/n26/design/shell/new-gang/").content.decode()
        assert 'name="gang_type"' in page
        assert "Escher (HoB)" in page

    def test_the_sample_banner_draws_a_button_that_answers(self, reader):
        """Build the tracker URL with a valid UUID and handle its missing synthetic banner
        record.
        """
        page = reader.get("/n26/design/shell/").content.decode()
        start = page.index("n26-announcement")
        bar = page[start : page.index("</aside>", start)]

        assert "n26-announcement-cta" in bar
        href = bar.split('href="')[1].split('"')[0]

        assert reader.get(href).status_code == 404

    def test_the_equip_shell_draws_a_listing_with_a_group_of_options(self, reader):
        """Render purchase alternatives from the sample catalogue's production browse
        structures.
        """
        page = reader.get("/n26/design/shell/shop/").content.decode()
        assert "Grav-cutter plasma guns" in page
        assert "+15¢" in page
        assert "Choose one, or none" in page


class TestTheModelHeaderPage:
    """Render the model-header card slot above the tabs."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/model-header/").content.decode()
        assert "One model's screens" in page or "One model&#x27;s screens" in page
        assert "With the model" in page
        assert 'id="n26-model-card-host"' in page
        demo = page.index("With the model")
        card = page.index('id="n26-model-card-host"', demo)
        assert page.index("Vesna Krail", demo) < card < page.index("This model", card)


class TestTheViewPreview:
    """The standalone preview draws one view on its own page shell."""

    def test_it_loads_the_menu_placement_script(self, reader):
        """Load n26PositionMenu for fixed-position dashboard menus."""
        page = reader.get("/n26/design/view/view-dashboard/").content.decode()
        assert "n26/menu-position.js" in page


class TestTheModelEditPage:
    """Render the model card before its editing sections, with Lore last."""

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/view/view-model-edit/").content.decode()
        card = page.index('id="n26-model-card-host"')
        assert page.index("<h1") < card < page.index("This model")
        card = page[page.index('id="n26-model-card-host"') : page.index("This model")]
        assert 'href="#rename"' in card
        assert "?rename=" not in card

        def heading(name):
            return page.index(f'<span class="font-semibold">{name}</span>')

        assert (
            heading("Picture")
            < heading("Notes")
            < heading("Skills &amp; Powers")
            < heading("Characteristics")
            < heading("Lore")
        )
        card = page.index('id="n26-model-card-host"')
        actions = page.index('id="n26-action-panels"', card)
        evolution = page.index("Suit Evolution", card)
        advancement = page.index("Advancement", evolution)
        notes = page.index('<span class="font-semibold">Notes</span>', advancement)
        tabs = page.index("This model", advancement)
        history = page.index('<span class="font-semibold">Action history</span>', notes)
        assert card < actions < evolution < advancement < tabs < notes < history
        assert "lg:grid-cols-2" in page[card - 500 : actions]
        assert "Kill Count" in page[evolution:advancement]
        assert "After payment" not in page[evolution:advancement]
        assert '<span class="font-semibold">Actions</span>' not in page[actions:tabs]
        assert (
            'aria-label="Start Suit Evolution flow"' not in page[evolution:advancement]
        )
        assert "Resume Suit Evolution flow" in page[evolution:advancement]
        assert "1 use available" in page[advancement:notes]
        assert 'aria-label="Start Advancement flow"' in page[advancement:notes]
        assert "Resume Advancement flow" not in page[advancement:notes]
        assert "Hunting Rig Augmentation" not in page[actions:tabs]
        assert "Hunting Rig Augmentation" in page[history:]
        assert "Hunting rig: Tier 1. Improve S by 1" in page[history:]
        assert "minutes ago" in page[history:]


class TestCounterLinesInTheGallery:
    """Restrict counter adjustment controls to the editable sample card. Sheets, hire
    previews and print specimens use the read-only base card.
    """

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
        """Offer Sell and Add accessory only on the editable sample, leaving the base sheet
        card read-only.
        """
        from n26.designsystem import sampledata

        base = sampledata.model_card()
        assert all(not line.sell for line in base.equipment)
        assert all(not weapon.sell for weapon in base.weapons)

        card = sampledata.model_card_editable()
        assert all(line.sell for line in card.equipment)
        assert all(weapon.sell and weapon.accessorise for weapon in card.weapons)


class TestTheModelCardsTooltips:
    """Render explanatory popovers usable on touch devices rather than native title
    attributes.
    """

    def test_the_gallery_page_renders_its_examples(self, reader):
        page = reader.get("/n26/design/c/model-card/").content.decode()
        assert "Vesna Krail" in page
        assert 'title="Rating' not in page
        assert 'title="Select' not in page
        assert 'title="From' not in page
        assert 'title="Granted' not in page
        assert 'title="Trade Points' not in page
        assert 'role="tooltip"' in page
        assert "From Leader" in page
        assert "Rating, including weapons and wargear" in page
        assert (
            "can spend these Trade Points at the Trading Post while the "
            "Spend founding TP action is open" in page
        )
        legacy = page[page.index("Gang Legacy</dt>") :]
        legacy_dd = legacy[: legacy.index("</dd>")]
        assert "Choose" in legacy_dd
        injuries = page[page.index("Lasting Injuries</dt>") :]
        injuries_dd = injuries[: injuries.index("</dd>")]
        assert "Add" in injuries_dd


class TestThePrintSheet:
    """Print choice values without interactive Add controls."""

    def test_a_partial_several_pick_does_not_print_add(self, reader):
        page = reader.get("/n26/design/print/sheet/?specimen=cards").content.decode()
        assert "Lasting Injuries" in page
        assert "Eye Injury, Out Cold" in page
        assert "(add)" not in page


class TestTheArrivalBlockPage:
    """Render individual arrival blocks and their complete follow-up screen."""

    def test_all_three_demos_render_rather_than_falling_back(self, reader):
        body = reader.get("/n26/design/c/arrival-block/").content.decode()
        assert "Choose a gang archetype" in body
        assert "Chosen: Chaos Corrupted" in body
        assert "Choose a Chaos god" in body
        # Continue and Skip belong to the complete screen, not individual blocks. Match
        # controls to exclude explanatory prose and the layout's skip link.
        assert not re.search(r"<a[^>]*>\s*Skip\s*</a>", body)
        assert "could not be rendered" not in body.lower()

    def test_the_shell_page_renders_on_an_empty_database(self, reader):
        body = reader.get("/n26/design/shell/next/").content.decode()
        assert "Choices for The Forgotten" in body
        assert "Founded The Forgotten." in body
        # The optional Chaos god choice must not prevent continuing.
        assert "Choose Gang archetype to continue." in unescape(body)

        assert 'id="ask-1-gang-1-1"' in body
        assert 'aria-labelledby="ask-1-gang-1-1' in body
        assert "nterstitial" not in body

    def test_the_founding_shell_asks_only_the_gangs_own_questions(self, reader):
        """Keep model-hosted choices out of the gang founding preview."""
        body = unescape(reader.get("/n26/design/shell/next/").content.decode())
        assert "The Forgotten" in body
        for key in ("gang:1:1", "gang:1:2", "gang:1:3"):
            assert key in body
        # Model-hosted keys start with the model ID.
        assert 'value="1:' not in body and 'value="2:' not in body

    def test_the_shells_forms_post_nowhere(self, reader):
        response = reader.post("/n26/design/shell/next/", {"ask": "gang:1:1"})
        assert response.status_code == 302
        assert response["Location"] == "/n26/design/shell/next/"


class TestCatalogueAPIs:
    def test_every_registered_component_and_part_has_readable_source(self):
        from n26.designsystem.catalog import COMPONENTS

        assert COMPONENTS
        for component in COMPONENTS:
            assert component.api is not None, component.slug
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


class TestGalleryPageShell:
    @pytest.mark.parametrize(
        "name", ["index", "theming", "tokens", "react", "print_lab", "refinement_lab"]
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
    assert len(groups) == 2  # The empty example has no section.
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

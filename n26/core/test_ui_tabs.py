"""In-page tabs fold above a count, keep a name inside the script, and show every panel without JavaScript."""

from bs4 import BeautifulSoup
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler


def render(source: str) -> str:
    return Template(CottonCompiler().process(source)).render(Context())


def test_the_narrow_strip_folds_above_its_count_and_the_segmented_strip_does_not():
    two = render(
        "<c-ui.tabs>"
        '<c-ui.tabs.tab name="Gangs">A table of gangs.</c-ui.tabs.tab>'
        '<c-ui.tabs.tab name="Campaigns">Nothing yet.</c-ui.tabs.tab>'
        "</c-ui.tabs>"
    )
    three = render(
        '<c-ui.tabs :narrow_tabs="3">'
        '<c-ui.tabs.tab name="Gangs">One.</c-ui.tabs.tab>'
        '<c-ui.tabs.tab name="Campaigns">Two.</c-ui.tabs.tab>'
        '<c-ui.tabs.tab name="Packs">Three.</c-ui.tabs.tab>'
        "</c-ui.tabs>"
    )
    segmented = render(
        '<c-ui.tabs variant="segmented" size="sm" :fill="True">'
        '<c-ui.tabs.tab name="Card">The card.</c-ui.tabs.tab>'
        '<c-ui.tabs.tab name="Lore">The lore.</c-ui.tabs.tab>'
        "</c-ui.tabs>"
    )

    assert 'x-show="tabs.length <= 2 || isActive(tab.name)"' in two
    assert 'x-show="tabs.length > 2"' in two
    assert '@quick-switcher-choose="select($event.detail.value)"' in two
    assert "$dispatch('quick-switcher-choose'" in two
    assert 'x-show="tabs.length <= 3 || isActive(tab.name)"' in three
    assert 'x-show="tabs.length > 3"' in three
    assert "tabs.length <= 2" not in three
    assert "tabs.length <=" not in segmented
    assert "data-quick-switcher" not in segmented
    assert "quick-switcher-choose" not in segmented


def test_an_apostrophe_in_a_tab_name_stays_inside_the_script():
    html = render(
        """<c-ui.tabs default_tab="Psyker's">
            <c-ui.tabs.tab name="Psyker's">Powers.</c-ui.tabs.tab>
        </c-ui.tabs>"""
    )
    # A raw quote, or an HTML entity the browser decodes inside the script, breaks out.
    assert "Psyker's" not in html
    assert "&#x27;" not in html
    assert "&#39;" not in html
    assert "activeTab: 'Psyker\\u0027s'" in html
    assert (
        html.count("register('Psyker\\u0027s'")
        + html.count('register("Psyker\\u0027s"')
        == 1
    )


def test_the_query_selects_a_registered_name_and_scriptless_readers_see_every_panel():
    html = render(
        '<c-ui.tabs param="tab">'
        '<c-ui.tabs.tab name="Gangs">A table of gangs.</c-ui.tabs.tab>'
        '<c-ui.tabs.tab name="Campaigns">Nothing yet.</c-ui.tabs.tab>'
        "</c-ui.tabs>"
    )
    assert "param: 'tab'" in html
    assert "searchParams.set(this.param, name)" in html
    assert "if (q === name) this.activeTab = q;" in html
    assert "if (q) this.activeTab = q;" not in html
    panels = BeautifulSoup(html, "html.parser").find_all(attrs={"role": "tabpanel"})
    assert [panel.get_text(strip=True) for panel in panels] == [
        "A table of gangs.",
        "Nothing yet.",
    ]
    assert all(panel.get("style") == "display: none;" for panel in panels)
    assert all("n26-tabs-panel" in panel["class"] for panel in panels)
    fallback = html.split("<noscript>", 1)[1].split("</noscript>", 1)[0]
    assert ".n26-tabs-panel" in fallback
    assert "display: block !important" in fallback

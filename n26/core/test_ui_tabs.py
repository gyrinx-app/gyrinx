"""Rendered tab markup keeps the narrow threshold, a safe script, and scriptless panels.

These tests inspect bindings; panel registration creates the actual tabs in the
browser.
"""

from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler

DEFAULT = """
<c-ui.tabs>
    <c-ui.tabs.tab name="Gangs">A table of gangs.</c-ui.tabs.tab>
    <c-ui.tabs.tab name="Campaigns">Nothing yet.</c-ui.tabs.tab>
</c-ui.tabs>
"""

SEGMENTED = """
<c-ui.tabs variant="segmented" size="sm" :fill="True">
    <c-ui.tabs.tab name="Card">The card.</c-ui.tabs.tab>
    <c-ui.tabs.tab name="Lore">The lore.</c-ui.tabs.tab>
</c-ui.tabs>
"""


def render(source: str) -> str:
    """Compile Cotton tags before rendering an inline template."""
    return Template(CottonCompiler().process(source)).render(Context())


class TestTheDefaultStrip:
    """Fold the narrow strip above narrow_tabs, and keep names inside the script."""

    def test_narrow_tabs_folds_the_strip_above_that_count(self):
        html = render(DEFAULT)
        assert "data-quick-switcher" in html
        assert '@quick-switcher-choose="select($event.detail.value)"' in html
        assert "$dispatch('quick-switcher-choose'" in html
        assert 'x-show="tabs.length <= 2 || isActive(tab.name)"' in html
        assert 'x-show="tabs.length > 2"' in html

        wider = render(
            """
            <c-ui.tabs :narrow_tabs="3">
                <c-ui.tabs.tab name="Gangs">A table of gangs.</c-ui.tabs.tab>
                <c-ui.tabs.tab name="Campaigns">Nothing yet.</c-ui.tabs.tab>
                <c-ui.tabs.tab name="Content Packs">Nothing yet.</c-ui.tabs.tab>
            </c-ui.tabs>
            """
        )
        assert 'x-show="tabs.length <= 3 || isActive(tab.name)"' in wider
        assert 'x-show="tabs.length > 3"' in wider
        assert "tabs.length <= 2" not in wider

    def test_an_apostrophe_in_a_tab_name_stays_inside_the_script(self):
        html = render(
            """
            <c-ui.tabs default_tab="Psyker's">
                <c-ui.tabs.tab name="Psyker's">Powers.</c-ui.tabs.tab>
            </c-ui.tabs>
            """
        )
        # Escape the apostrophe inside the JavaScript string literal, once.
        assert "activeTab: 'Psyker\\u0027s'" in html
        assert (
            html.count("register('Psyker\\u0027s'")
            + html.count('register("Psyker\\u0027s"')
            == 1
        )

    def test_param_copies_the_name_and_ignores_an_unknown_query(self):
        html = render(
            """
            <c-ui.tabs param="tab">
                <c-ui.tabs.tab name="Gangs">A table of gangs.</c-ui.tabs.tab>
            </c-ui.tabs>
            """
        )
        assert "param: 'tab'" in html
        assert "u.searchParams.set(this.param, name)" in html
        # Accept a query value only when it matches a registered tab.
        assert "if (q === name) this.activeTab = q;" in html
        assert "if (q) this.activeTab = q;" not in html

    def test_noscript_shows_every_panel(self):
        html = render(DEFAULT)
        assert "<noscript>" in html
        assert ".n26-tabs-panel { display: block !important; }" in html
        assert html.count('class="n26-tabs-panel') == 2


class TestTheSegmentedStrip:
    """Segmented tabs keep one strip and do not collapse into a switcher."""

    def test_no_switcher_appears(self):
        assert "data-quick-switcher" not in render(SEGMENTED)

"""Fixed menus call n26PositionMenu. A scriptless menu shows each link once."""

from pathlib import Path

from django.contrib.staticfiles import finders
from django.template import Context, Template
from django.template.loader import get_template
from django_cotton.compiler_regex import CottonCompiler

MENU_JS = "n26/menu-position.js"


def source_of(template_name: str) -> str:
    return Path(get_template(template_name).origin.name).read_text()


def script() -> str:
    found = finders.find(MENU_JS)
    assert found, f"{MENU_JS} is not where the static files are looked for"
    return Path(found).read_text()


def render(source: str) -> str:
    return Template(CottonCompiler().process(source)).render(Context({}))


class TestEveryPageLoads:
    """A fixed menu calls n26PositionMenu as it opens. A shell that does not load
    the script has menus that cannot place themselves.
    """

    def test_the_app_shell_loads_it(self):
        assert MENU_JS in source_of("n26/layouts/base.html")

    def test_the_gallery_shell_loads_it(self):
        """The dropdown page documents a strategy it cannot show without the script."""
        assert MENU_JS in source_of("designsystem/base.html")


class TestFixedPlacement:
    """strategy=fixed replaces the kit's own placement. The default leaves it alone."""

    def test_a_fixed_dropdown_replaces_placement_and_the_default_does_not(self):
        """Assigning positionDropdown covers reopen, scroll, and resize. Calling the
        placer once at open time would leave the menu behind its trigger.
        """
        fixed = render(
            '<c-ui.dropdown strategy="fixed" trigger_text="Actions">Menu</c-ui.dropdown>'
        )
        default = render('<c-ui.dropdown trigger_text="Actions">Menu</c-ui.dropdown>')

        assert "positionDropdown = () => window.n26PositionMenu(" in fixed
        assert "window.n26PositionMenu = function" in script()
        assert "n26PositionMenu" not in default

    def test_a_fixed_popover_calls_the_same_function(self):
        fixed = render(
            '<c-ui.popover strategy="fixed" trigger_text="Help">Panel</c-ui.popover>'
        )
        default = render('<c-ui.popover trigger_text="Help">Panel</c-ui.popover>')

        assert "window.n26PositionMenu(this.$refs.trigger, this.$refs.panel" in fixed
        assert "n26PositionMenu" not in default


class TestScriptlessMenus:
    """scriptless shows this same panel when JavaScript is off."""

    def test_an_opted_in_menu_reveals_its_links_without_duplicating_them(self):
        """The reveal rule is a direct child. A wrapped trigger or panel stays hidden."""
        html = render(
            '<c-ui.dropdown trigger_text="Actions" :scriptless="True">'
            '<c-ui.dropdown.item href="/clone/">Clone</c-ui.dropdown.item>'
            "</c-ui.dropdown>"
        )
        assert "data-dropdown-scriptless" in html
        fallback = html.split("<noscript>")[1].split("</noscript>")[0]
        assert (
            '[data-dropdown-scriptless] > [x-ref="trigger"]'
            " { display: none !important; }" in fallback
        )
        assert (
            '[data-dropdown-scriptless] > [x-ref="content"][x-cloak]'
            " { display: block !important; }" in fallback
        )
        assert html.count('href="/clone/"') == 1

    def test_a_normal_menu_has_no_fallback(self):
        html = render('<c-ui.dropdown trigger_text="Actions">Menu</c-ui.dropdown>')
        assert "data-dropdown-scriptless" not in html
        assert "<noscript>" not in html

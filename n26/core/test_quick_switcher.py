"""HTML the Alpine quick switcher draws for a reader.

Gang and campaign pages mount the React island. This component still
draws the tab overflow and the collection picker. These checks cover
the label link, which row is current, the scriptless copy, the
chevron's name, and whether a hotkey is named.
"""

from bs4 import BeautifulSoup
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler

ITEMS = """
    <c-n26.quick-switcher.item label="The Ashen Choir" href="/n26/gangs/1/" :current="True" />
    <c-n26.quick-switcher.item label="Pit of Teeth" href="/n26/gangs/2/" />
"""


def render(source: str) -> str:
    """Compile Cotton tags before rendering an inline template."""
    return Template(CottonCompiler().process(source)).render(Context({}))


def panel() -> str:
    """The component drawn with two destinations and no hotkey."""
    return render(f"<c-n26.quick-switcher>{ITEMS}</c-n26.quick-switcher>")


def copies(html: str):
    """The scripted menu and the noscript list, which redraw the same slot."""
    menu, fallback = html.split("<noscript>", 1)
    return menu, fallback


def menu_button(html: str):
    button = BeautifulSoup(html, "html.parser").find(
        "button", attrs={"aria-haspopup": "menu"}
    )
    assert button is not None
    return button


class TestTheLeadingLink:
    """The name is a link. Without it, one named chevron remains."""

    def test_the_label_is_a_link_to_the_place_it_names(self):
        html = render(
            f"""
            <c-n26.quick-switcher label="The Ashen Choir" href="/n26/gangs/current/"
                                  heading="Switch gang">{ITEMS}</c-n26.quick-switcher>
            """
        )
        link = BeautifulSoup(html, "html.parser").find("a", href="/n26/gangs/current/")
        assert link is not None
        assert "The Ashen Choir" in link.get_text()

    def test_omitting_the_label_leaves_one_named_chevron(self):
        html = render(
            f'<c-n26.quick-switcher heading="Switch gang">{ITEMS}</c-n26.quick-switcher>'
        )
        menu, fallback = copies(html)
        for fragment in (menu, fallback):
            hrefs = [
                anchor["href"]
                for anchor in BeautifulSoup(fragment, "html.parser").find_all("a")
            ]
            # Each copy draws the two destinations and no leading link.
            assert hrefs.count("/n26/gangs/1/") == 1
            assert hrefs.count("/n26/gangs/2/") == 1
            assert len(hrefs) == 2
        # An empty href stays a button, so the anchor count would miss it.
        assert len(BeautifulSoup(menu, "html.parser").find_all("button")) == 1
        button = menu_button(html)
        assert button["type"] == "button"
        assert button["aria-label"] == "Switch gang"
        assert html.count('aria-haspopup="menu"') == 1

    def test_a_menu_label_names_the_chevron(self):
        html = render(
            '<c-n26.quick-switcher heading="Switch gang" '
            'menu_label="Your other gangs" />'
        )
        assert menu_button(html)["aria-label"] == "Your other gangs"


class TestTheList:
    """Both copies mark the page you are on and keep every destination as a link."""

    def test_only_the_current_destination_is_marked_in_each_copy(self):
        for fragment in copies(panel()):
            document = BeautifulSoup(fragment, "html.parser")
            current = document.find("a", href="/n26/gangs/1/")
            other = document.find("a", href="/n26/gangs/2/")
            assert current is not None and other is not None
            assert current.get("role") == "menuitem"
            assert current.get("aria-current") == "page"
            assert not other.has_attr("aria-current")
            # The filter compares a lowercased query with this facet.
            assert other["x-data"].count('"pit of teeth"') == 1
            assert "Pit of Teeth" not in other["x-data"]

    def test_the_filter_names_the_highlighted_row(self):
        """The box keeps focus, so it has to name the highlighted row aloud."""
        menu, _fallback = copies(panel())
        document = BeautifulSoup(menu, "html.parser")
        box = document.find("input", attrs={"type": "search"})
        assert box is not None
        assert box[":aria-activedescendant"] == "active || null"
        assert box[":aria-controls"] == "$id('n26-switcher') + '-list'"
        listed = document.find("div", attrs={":id": "$id('n26-switcher') + '-list'"})
        assert listed is not None
        items = listed.find_all("a", role="menuitem")
        assert {item["href"] for item in items} == {"/n26/gangs/1/", "/n26/gangs/2/"}
        assert all(item.get(":id") == "id" for item in items)


class TestTheChord:
    """A hotkey is named on the chevron. A switcher without one stays quiet."""

    def test_the_chevron_advertises_the_chord(self):
        html = render(
            f"""
            <c-n26.quick-switcher heading="Switch gang" menu_label="Your other gangs"
                                  hotkey="f">{ITEMS}</c-n26.quick-switcher>
            """
        )
        button = menu_button(html)
        assert button["title"] == "Your other gangs (⌥⇧F)"
        assert button["aria-keyshortcuts"] == "Alt+Shift+F"

    def test_a_switcher_with_no_hotkey_carries_none_of_it(self):
        html = panel()
        button = menu_button(html)
        assert "⌥⇧" not in button["title"]
        assert button["aria-keyshortcuts"] == ""
        assert "this.chord" not in html

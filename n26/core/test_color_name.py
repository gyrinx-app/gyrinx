"""Colour marks follow the name they belong to.

The tag stays on the last word. A blank colour draws the name alone.
color-link uses the same trailing tag, outside the underline.
"""

from bs4 import BeautifulSoup
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler


def render(source: str, **context) -> str:
    """Compile Cotton tags before rendering an inline template."""
    return Template(CottonCompiler().process(source)).render(Context(context))


class TestTheColourFollowsTheName:
    def test_the_swatch_comes_after_the_name(self):
        html = render('<c-n26.color-name name="The Ashen Choir" color="violet" />')
        soup = BeautifulSoup(html, "html.parser")
        text = soup.get_text()
        swatch = soup.find("span", attrs={"style": True})

        assert swatch is not None
        assert text.startswith("The Ashen Choir\u2060")
        wrapper = swatch.parent
        assert wrapper.name == "span"
        assert wrapper.get("class")[:2] == ["ml-[0.4em]", "[&>span]:mr-0"]
        joiner = soup.find("span", attrs={"aria-hidden": "true"}, string="\u2060")
        assert joiner is not None

    def test_a_blank_colour_draws_the_name_alone(self):
        html = render('<c-n26.color-name name="Outies" color="" />')
        soup = BeautifulSoup(html, "html.parser")

        assert soup.get_text() == "Outies"
        assert soup.find("span", attrs={"aria-hidden": "true"}) is None

    def test_a_gang_row_puts_the_mark_after_the_name_inside_the_link(self):
        html = render(
            '<c-n26.record-table.gang-row name="Conspiracy" colour="violet" '
            'href="/g/" type="Escher" />'
        )
        link = BeautifulSoup(html, "html.parser").select_one(".n26-gang-name a")

        assert link is not None
        assert link.get_text(strip=True).startswith("Conspiracy\u2060")
        assert link.find("span", attrs={"aria-hidden": "true"}) is not None

    def test_color_link_puts_the_mark_after_the_words(self):
        html = render(
            '<c-n26.color-link color="#8d9900" href="/design/">'
            "Sump City Rats"
            "</c-n26.color-link>"
        )
        link = BeautifulSoup(html, "html.parser").find("a")

        assert link is not None
        assert link.get_text().startswith("Sump City Rats\u2060")
        underlined = link.find("span")
        assert underlined is not None
        assert underlined.get_text() == "Sump City Rats"
        assert link.find("span", attrs={"aria-hidden": "true"}) is not None

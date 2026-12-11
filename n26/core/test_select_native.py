"""Native selects post a multiple list or a single choice."""

from bs4 import BeautifulSoup
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler


def render(source: str, **context) -> str:
    """Compile Cotton tags before rendering an inline template."""
    return Template(CottonCompiler().process(source)).render(Context(context))


def select(html: str):
    return BeautifulSoup(html, "html.parser").find("select")


class TestWhatTheSelectPosts:
    """The multiple attribute, the chosen option, and the placeholder decide the post."""

    def test_a_multiple_list_marks_the_chosen_option_and_skips_the_placeholder(self):
        html = render(
            '<c-ui.select.native name="types" placeholder="Choose one" multiple>'
            '<c-ui.select.option value="fighter" :selected="True">'
            "Fighter</c-ui.select.option>"
            '<c-ui.select.option value="vehicle">Vehicle</c-ui.select.option>'
            "</c-ui.select.native>"
        )
        control = select(html)
        chosen = control.find("option", value="fighter")

        assert control.has_attr("multiple")
        assert chosen.has_attr("selected")
        assert chosen.get_text(strip=True) == "Fighter"
        assert control.find("option", value="vehicle").get_text(strip=True) == "Vehicle"
        assert control.find("option", string="Choose one") is None

    def test_a_single_select_offers_its_placeholder_and_one_choice(self):
        html = render(
            '<c-ui.select.native name="gang" placeholder="Choose one">'
            '<c-ui.select.option value="escher">Escher</c-ui.select.option>'
            "</c-ui.select.native>"
        )
        control = select(html)
        placeholder = control.find("option", string="Choose one")

        assert not control.has_attr("multiple")
        assert placeholder.has_attr("disabled")
        assert placeholder["value"] == ""
        assert control.find("option", value="escher").get_text(strip=True) == "Escher"

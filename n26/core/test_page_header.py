"""Page-header mark sits after the title, inside the heading.

trailing stays outside the h1. The two branches — with and without a trailing
control — both draw the mark after the title.
"""

from bs4 import BeautifulSoup
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler


def render(source: str, **context) -> str:
    """Compile Cotton tags before rendering an inline template."""
    return Template(CottonCompiler().process(source)).render(Context(context))


def heading_text(html: str) -> str:
    heading = BeautifulSoup(html, "html.parser").find("h1")
    assert heading is not None
    return heading.get_text(strip=True)


class TestTheMarkFollowsTheTitle:
    def test_the_mark_comes_after_the_title(self):
        html = render(
            '<c-n26.page-header title="The Ashen Choir">'
            '<c-slot name="mark"><abbr>MK</abbr></c-slot>'
            "</c-n26.page-header>"
        )
        heading = BeautifulSoup(html, "html.parser").find("h1")
        mark = heading.find("abbr")

        assert mark is not None
        assert heading_text(html) == "The Ashen Choir\u2060MK"
        assert heading.find("a") is None
        wrapper = mark.parent
        assert wrapper.name == "span"
        assert wrapper.get("class") == ["ml-[0.4em]", "[&>span]:mr-0"]

    def test_the_mark_stays_inside_the_heading_when_a_control_trails_it(self):
        html = render(
            '<c-n26.page-header title="The Ashen Choir">'
            '<c-slot name="mark"><abbr>MK</abbr></c-slot>'
            '<c-slot name="trailing"><a href="/others/">Switch</a></c-slot>'
            "</c-n26.page-header>"
        )
        soup = BeautifulSoup(html, "html.parser")
        heading = soup.find("h1")
        switch = soup.find("a", href="/others/")

        assert heading is not None and switch is not None
        assert heading_text(html) == "The Ashen Choir\u2060MK"
        assert heading.find("a") is None
        assert heading in switch.find_all_previous("h1")

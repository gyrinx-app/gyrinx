"""Form-page headings forward declared slots, and empty slots stay empty.

Undeclared Cotton slots resolve to enclosing context variables. Heading slots
are declared so a view variable of the same name cannot appear. Markup is
forwarded as a slot; an attribute would print it as source.
"""

from bs4 import BeautifulSoup
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler


def render(source: str, **context) -> str:
    """Compile Cotton tags before rendering an inline template."""
    return Template(CottonCompiler().process(source)).render(Context(context))


class TestTheHeadingIsAPageHeading:
    """The mark stays inside the heading. Header actions stay above the footer."""

    def test_marks_stay_in_the_heading_and_footer_actions_stay_below(self):
        html = render(
            '<c-n26.form-page action="/x/" title="Print" submit_label="Print">'
            '<c-slot name="mark"><abbr>LB</abbr></c-slot>'
            '<c-slot name="trailing"><a href="/others/">Switch</a></c-slot>'
            '<c-slot name="header_actions"><a href="/help/">Help</a></c-slot>'
            '<c-slot name="actions"><button name="preview">Preview</button></c-slot>'
            "</c-n26.form-page>"
        )
        soup = BeautifulSoup(html, "html.parser")
        heading = soup.find("h1")
        switch = soup.find("a", href="/others/")
        help_link = soup.find("a", href="/help/")
        preview = soup.find("button", attrs={"name": "preview"})

        assert heading is not None and switch is not None
        assert help_link is not None and preview is not None
        assert heading.find("abbr").get_text(strip=True) == "LB"
        assert heading.get_text(strip=True).startswith("Print")
        assert heading.get_text(strip=True).endswith("LB")
        assert heading.find("a") is None
        assert heading in switch.find_all_previous("h1")
        assert switch in help_link.find_all_previous("a")
        assert help_link in preview.find_all_previous("a")

    def test_a_mark_stays_in_the_heading_when_nothing_trails_it(self):
        """The heading without a trailing control is a separate template branch."""
        html = render(
            '<c-n26.form-page action="/x/" title="Laagerbonds">'
            '<c-slot name="mark"><abbr>LB</abbr></c-slot>'
            "</c-n26.form-page>"
        )
        heading = BeautifulSoup(html, "html.parser").find("h1")
        mark = heading.find("abbr")

        assert mark is not None
        assert mark.get_text(strip=True) == "LB"
        assert heading.get_text(strip=True).startswith("Laagerbonds")
        assert heading.get_text(strip=True).endswith("LB")
        assert heading.find("a") is None


class TestNothingArrivesUninvited:
    """Empty heading slots must not inherit similarly named enclosing context
    variables.
    """

    def test_a_page_that_fills_none_of_them_gets_a_bare_heading(self):
        html = render('<c-n26.form-page action="/x/" title="Doug" />')
        soup = BeautifulSoup(html, "html.parser")

        assert soup.find("h1").get_text(strip=True) == "Doug"
        assert soup.find("a") is None

    def test_a_variable_of_the_same_name_in_the_page_is_not_a_slot(self):
        """Declare empty slot defaults so surrounding view or loop variables cannot
        appear in the heading.
        """
        for name in ["trailing", "mark", "actions", "header_actions"]:
            html = render(
                '<c-n26.form-page action="/x/" title="Doug" />',
                **{name: "SMUGGLED"},
            )

            assert "SMUGGLED" not in html, f"`{name}` fell through from the page"

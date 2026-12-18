"""A form footer draws Cancel, then extra controls, then Submit.

Cancel is a link back to a named page. A page-sized form uses the same
footer, and draws none when it has neither a way out nor a submit label.
"""

import re

from bs4 import BeautifulSoup
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler


def render(source: str) -> str:
    """Compile a Cotton call site, then render it."""
    return Template(CottonCompiler().process(source)).render(Context())


def controls(html: str):
    return BeautifulSoup(html, "html.parser").find_all(["a", "button"])


def browser_type(html: str, label: str) -> str | None:
    """The type the browser keeps. A repeated type attribute uses the first."""
    at = html.index(label)
    start = max(html.rfind("<button", 0, at), html.rfind("<a", 0, at))
    found = re.findall(r'type="([^"]+)"', html[start:at])
    return found[0] if found else None


def danger_classes(label: str) -> set[str]:
    """Classes of a danger submit, so a dropped variant cannot match."""
    button = controls(
        render(
            '<c-ui.button type="submit" variant="danger" size="md">'
            f"{label}</c-ui.button>"
        )
    )[0]
    return set(button.get("class", []))


class TestTheFooter:
    """The way out leaves. The submit acts, in the colour of what it does."""

    def test_cancel_is_a_link_before_extra_controls_and_a_danger_submit(self):
        html = render(
            '<c-n26.form-actions submit_label="Import" submit_variant="danger"'
            ' cancel_url="/back/" cancel_label="Back to Ingest">'
            '<c-ui.button type="submit" variant="default">Preview</c-ui.button>'
            "</c-n26.form-actions>"
        )
        drawn = controls(html)
        cancel, _preview, submit = drawn

        assert [node.get_text(strip=True) for node in drawn] == [
            "Back to Ingest",
            "Preview",
            "Import",
        ]
        assert cancel.name == "a"
        assert cancel["href"] == "/back/"
        assert browser_type(html, "Back to Ingest") is None
        assert browser_type(html, "Import") == "submit"
        assert set(submit.get("class", [])) == danger_classes("Import")

    def test_a_missing_cancel_or_submit_is_left_out(self):
        save_html = render('<c-n26.form-actions submit_label="Save changes" />')
        save_only = controls(save_html)
        assert [node.get_text(strip=True) for node in save_only] == ["Save changes"]
        assert save_only[0].name == "button"
        assert browser_type(save_html, "Save changes") == "submit"

        leave_html = render('<c-n26.form-actions cancel_url="/back/" />')
        leave_only = controls(leave_html)
        assert [node.get_text(strip=True) for node in leave_only] == ["Cancel"]
        assert leave_only[0].name == "a"
        assert leave_only[0]["href"] == "/back/"
        assert browser_type(leave_html, "Cancel") is None


class TestThePageFooter:
    """The page wrapper fills the same footer and skips it when empty."""

    def test_the_page_forwards_the_footer_and_omits_an_empty_one(self):
        html = render(
            '<c-n26.form-page action="/gangs/1/delete/" title="Delete?"'
            ' submit_label="Delete gang" submit_variant="danger"'
            ' cancel_url="/gangs/1/" />'
        )
        form = BeautifulSoup(html, "html.parser").find("form")
        cancel, submit = form.find_all(["a", "button"])

        assert form["action"] == "/gangs/1/delete/"
        assert form["method"] == "post"
        assert [node.get_text(strip=True) for node in (cancel, submit)] == [
            "Cancel",
            "Delete gang",
        ]
        assert cancel.name == "a"
        assert cancel["href"] == "/gangs/1/"
        assert browser_type(html, "Cancel") is None
        assert browser_type(html, "Delete gang") == "submit"
        assert set(submit.get("class", [])) == danger_classes("Delete gang")

        empty = BeautifulSoup(
            render('<c-n26.form-page action="/gangs/1/hire/" title="Hire" />'),
            "html.parser",
        )
        assert empty.find("form")["action"] == "/gangs/1/hire/"
        assert empty.find("a") is None
        assert empty.find("button") is None

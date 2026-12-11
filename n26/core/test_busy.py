"""Wiring busy.js needs before a click can show a pending control.

A shell that does not load the file has no busy state. A link button that
loses rounded-button is not a button to the script. data-busy="off" has to
reach the element or the opt-out never happens.
"""

from pathlib import Path

from django.contrib.staticfiles import finders
from django.template import Context, Template
from django.template.loader import get_template
from django_cotton.compiler_regex import CottonCompiler

BUSY_JS = "n26/busy.js"

#: What the script takes to mean "this link is a button".
BUTTON_CLASS = "rounded-button"


def source_of(template_name: str) -> str:
    return Path(get_template(template_name).origin.name).read_text()


def script() -> str:
    found = finders.find(BUSY_JS)
    assert found, f"{BUSY_JS} is not where the static files are looked for"
    return Path(found).read_text()


class TestEveryPageLoads:
    """Neither shell may drop the script: it listens at the document and no
    call site opts in, so a page that does not load it has no busy state
    anywhere and says nothing about it."""

    def test_the_app_shell_loads_it(self):
        assert BUSY_JS in source_of("n26/layouts/base.html")

    def test_the_gallery_shell_loads_it(self):
        """Otherwise the button page documents behaviour it cannot show."""
        assert BUSY_JS in source_of("designsystem/base.html")


class TestWhatTheScriptCanReach:
    """A click reaches a control through what the component renders."""

    def test_a_link_button_carries_the_class_the_script_looks_for(self):
        """The script marks a navigating link only when it is a button rather
        than a word in a sentence, and this class is how it tells."""
        html = Template(
            CottonCompiler().process('<c-ui.button href="/gangs/">Gangs</c-ui.button>')
        ).render(Context())

        assert "<a" in html
        assert BUTTON_CLASS in html
        assert BUTTON_CLASS in script()

    def test_a_control_can_be_kept_out_of_it(self):
        """Preserve the opt-out attribute through component rendering."""
        html = Template(
            CottonCompiler().process(
                '<c-ui.button type="submit" data-busy="off">Stay</c-ui.button>'
            )
        ).render(Context())

        assert 'data-busy="off"' in html

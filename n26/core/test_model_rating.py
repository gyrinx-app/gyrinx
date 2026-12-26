"""A model card rating is a tooltip trigger, so hovering it uses the help cursor."""

from bs4 import BeautifulSoup
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler


def render(**context) -> BeautifulSoup:
    source = (
        '{% include "n26/includes/model_rating.html" with '
        'rating_id="vex" rating=135 rating_name="Vex" %}'
    )
    html = Template(CottonCompiler().process(source)).render(Context(context))
    return BeautifulSoup(html, "html.parser")


def rating_trigger(document: BeautifulSoup):
    rating = document.find(id="n26-model-rating-vex")
    assert rating is not None
    trigger = rating.find(class_="cursor-help")
    assert trigger is not None
    assert "135¢" in trigger.get_text()
    return trigger


def test_a_plain_rating_tooltip_uses_the_help_cursor():
    rating_trigger(render())


def test_an_override_rating_fallback_uses_the_help_cursor():
    rating_trigger(
        render(rating_override={"baseRating": 150, "defaultBaseRating": 100})
    )


def test_an_edit_breakdown_fallback_uses_the_help_cursor():
    rating_trigger(
        render(
            mode="edit",
            rating_href="/rating/",
            rating_breakdown={"name": "Vex", "rating": 135},
        )
    )

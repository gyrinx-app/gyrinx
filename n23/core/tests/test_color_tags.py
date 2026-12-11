"""Theme colour tags escape gang names and class attributes."""

from n23.core.templatetags.color_tags import list_with_theme, theme_square

NAME = "<script>alert(1)</script>"
ESCAPED_NAME = "&lt;script&gt;alert(1)&lt;/script&gt;"
COLOR = "#386b33"
PAYLOAD = '"><script>alert(1)</script>'
ESCAPED_PAYLOAD = "&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;"


def _gang(name="Test Gang", theme_color=COLOR):
    return type("Gang", (), {"name": name, "theme_color": theme_color})()


def test_colored_gang_shows_its_color_and_escaped_name():
    square = theme_square(_gang())
    display = list_with_theme(_gang(name=NAME))

    assert COLOR in square
    assert "background-color" in square
    assert COLOR in display
    assert ESCAPED_NAME in display
    assert "<script>" not in display


def test_gang_without_a_color_has_no_square():
    assert theme_square(_gang(theme_color=None)) == ""

    display = list_with_theme(_gang(name=NAME, theme_color=None))
    assert ESCAPED_NAME in display
    assert "<script>" not in display
    assert "background-color" not in display


def test_extra_classes_are_escaped_in_place():
    square = theme_square(_gang(), extra_classes=PAYLOAD)
    display = list_with_theme(_gang(theme_color=None), extra_classes=PAYLOAD)

    assert ESCAPED_PAYLOAD in square
    assert ESCAPED_PAYLOAD in display
    assert "<script>" not in square
    assert "<script>" not in display

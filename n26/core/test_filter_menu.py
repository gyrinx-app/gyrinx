"""Filter-menu props keep an empty selection, decode labels once, and size the menu."""

from django.utils.safestring import SafeString

from n26.core.templatetags.filter_menu import filter_menu_props

OPTIONS = [
    {"value": "house", "label": "House"},
    {"value": "kit", "label": "Kit & gear"},
]


def test_an_empty_selection_with_select_all_stays_empty_in_the_props():
    assert filter_menu_props(options=OPTIONS)["selectAll"] is True
    assert filter_menu_props(options=OPTIONS)["selected"] == []
    assert filter_menu_props(select_all="false")["selectAll"] is False
    assert filter_menu_props(select_all=None)["selectAll"] is True


def test_a_cotton_label_is_unescaped_once_and_the_width_is_pixels():
    props = filter_menu_props(
        label=SafeString("Kit &amp; gear"),
        options=[{"value": "a", "label": SafeString("A &amp; B")}],
        min_width="20rem",
        size="xs",
        align="end",
    )
    assert props["label"] == "Kit & gear"
    assert props["options"] == [{"value": "a", "label": "A & B"}]
    assert props["width"] == 320
    assert props["size"] == "xs"
    assert props["align"] == "end"


def test_a_medium_filter_menu_keeps_the_medium_button_size():
    assert filter_menu_props(options=OPTIONS, size="md")["size"] == "md"
    assert filter_menu_props(options=OPTIONS, size="lg")["size"] == "sm"

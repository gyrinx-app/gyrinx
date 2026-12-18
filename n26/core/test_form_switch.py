"""Cotton string booleans and an unknown size become the switch's flags."""

from n26.core.templatetags.form_switch import form_switch_props


def test_cotton_strings_become_switch_flags():
    off = form_switch_props(
        checked=None,
        disabled="false",
        accent="false",
        size="nope",
        value="",
    )
    assert off["checked"] is False
    assert off["disabled"] is False
    assert off["accent"] is False
    assert off["size"] == "md"
    assert off["value"] == "on"

    on = form_switch_props(checked="true", size="sm", value="yes")
    assert on["checked"] is True
    assert on["accent"] is True
    assert on["size"] == "sm"
    assert on["value"] == "yes"

"""Tests for HTMLTextMaxLengthValidator and the campaign summary field."""

import pytest
from django.core.exceptions import ValidationError

from n23.core.validators import HTMLTextMaxLengthValidator


def test_plain_text_at_limit_passes():
    validator = HTMLTextMaxLengthValidator(10)
    validator("1234567890")


def test_plain_text_over_limit_fails():
    validator = HTMLTextMaxLengthValidator(10)
    with pytest.raises(ValidationError) as exc_info:
        validator("12345678901")  # 11 characters
    assert "11" in str(exc_info.value)
    assert "10" in str(exc_info.value)


def test_none_value_passes():
    validator = HTMLTextMaxLengthValidator(10)
    validator(None)


def test_html_entities_counted_as_text():
    validator = HTMLTextMaxLengthValidator(5)
    # "&amp;" decodes to "&" which is 1 character
    # "Hi&amp;" = "Hi&" = 3 characters
    validator("Hi&amp;")


def test_error_message_shows_actual_length():
    """Visible text only: nested tags, attributes, and the gap between elements."""
    validator = HTMLTextMaxLengthValidator(10)
    html = (
        '<div class="container">'
        '<p style="color: red;">'
        "<span>This is way too long</span> <b>for the limit</b>"
        "</p></div>"
    )
    with pytest.raises(ValidationError) as exc_info:
        validator(html)
    error = exc_info.value
    assert error.code == "max_length"
    # "This is way too long for the limit" — one space between the elements.
    assert error.params["show_value"] == 34
    assert error.params["limit_value"] == 10


def test_validator_equality():
    v1 = HTMLTextMaxLengthValidator(100)
    v2 = HTMLTextMaxLengthValidator(100)
    v3 = HTMLTextMaxLengthValidator(200)
    assert v1 == v2
    assert v1 != v3


def test_custom_message():
    custom_msg = "Too long! Max is %(limit_value)d, you have %(show_value)d"
    validator = HTMLTextMaxLengthValidator(5, message=custom_msg)
    with pytest.raises(ValidationError) as exc_info:
        validator("123456")
    assert "Too long!" in str(exc_info.value)


def test_script_and_style_combined():
    # "Hello" is exactly at the limit, so either hidden block pushes it over.
    validator = HTMLTextMaxLengthValidator(5)
    html = """
    <script>var x = 'very long script content';</script>
    <p>Hello</p>
    <style>.class { color: red; margin: 10px; }</style>
    """
    validator(html)


def test_validator_hashability():
    v1 = HTMLTextMaxLengthValidator(100)
    v2 = HTMLTextMaxLengthValidator(100)
    v3 = HTMLTextMaxLengthValidator(200)

    assert hash(v1) == hash(v2)

    validator_set = {v1, v2, v3}
    assert len(validator_set) == 2

    validator_dict = {v1: "first", v3: "third"}
    assert validator_dict[v2] == "first"


@pytest.mark.django_db
def test_campaign_summary_with_html_over_limit_fails(user):
    from n23.core.models.campaign import Campaign

    long_text = "A" * 301
    summary = f"<p>{long_text}</p>"
    campaign = Campaign(name="Test Campaign", owner=user, summary=summary)
    with pytest.raises(ValidationError) as exc_info:
        campaign.full_clean()
    assert "summary" in exc_info.value.message_dict


@pytest.mark.django_db
def test_campaign_summary_html_not_counted(user):
    from n23.core.models.campaign import Campaign

    # 299 characters of text wrapped in lots of HTML tags
    text_content = "A" * 299
    summary = f"<p><strong><em><span style='color: red;'>{text_content}</span></em></strong></p>"
    campaign = Campaign(name="Test Campaign", owner=user, summary=summary)
    campaign.full_clean()

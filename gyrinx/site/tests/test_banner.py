import pytest
from django.core.exceptions import ValidationError

from gyrinx.site.models import Banner


@pytest.mark.django_db
def test_banner_clean_raises_validation_error_without_cta_text():
    banner = Banner(text="Maintenance tonight.", cta_url="https://example.com")

    with pytest.raises(ValidationError) as raised:
        banner.clean()

    assert type(raised.value) is ValidationError
    assert raised.value.message_dict == {
        "cta_text": ["CTA text is required when CTA URL is provided."]
    }


@pytest.mark.django_db
def test_banner_clean_accepts_a_cta_that_has_text():
    banner = Banner(
        text="Maintenance tonight.",
        cta_url="https://example.com",
        cta_text="Details",
    )

    banner.clean()

"""N26 tests may import the platform notify helper."""

from gyrinx.site.models import notify


def check_notify_is_the_platform_helper():
    assert notify is not None

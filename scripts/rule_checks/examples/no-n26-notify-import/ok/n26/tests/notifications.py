"""N26 tests may import the platform notify helpers."""

from gyrinx.site.models import notify, notify_list_changed


def check_notify_is_the_platform_helper():
    assert notify is not None
    assert notify_list_changed is not None

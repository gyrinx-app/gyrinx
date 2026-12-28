"""Platform notify imports this rule owns, including the changelog ignore edge."""

from typing import TYPE_CHECKING

from gyrinx.site.models import *  # noqa: F403
from gyrinx.site.models import NotificationType, notify
from gyrinx.site.models import (
    notify as queued,
)
from gyrinx.site.models import notify as send
from gyrinx.site.models import notify as tell

USED = (NotificationType, notify, send, tell, queued, TYPE_CHECKING)


def helper():
    from gyrinx.site.models import notify as inner

    return inner


class Loader:
    from gyrinx.site.models import notify as class_notify

    marker = class_notify


if TYPE_CHECKING:
    from gyrinx.site.models import notify as typed_notify

    TYPED = typed_notify

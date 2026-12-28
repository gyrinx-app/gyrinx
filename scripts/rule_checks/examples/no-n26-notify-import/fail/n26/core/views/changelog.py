"""Platform notify imports this rule owns, including the changelog ignore edge."""

from typing import TYPE_CHECKING

from gyrinx.site.models import *  # noqa: F403
from gyrinx.site.models import (
    NotificationType,
    notify,
    notify_campaign_arbitrator,
    notify_list_changed,
    notify_many,
)
from gyrinx.site.models import (
    notify as queued,
)
from gyrinx.site.models import notify as send
from gyrinx.site.models import notify as tell
from gyrinx.site.models import notify_list_owner as owner

USED = (
    NotificationType,
    notify,
    notify_many,
    owner,
    notify_campaign_arbitrator,
    notify_list_changed,
    send,
    tell,
    queued,
    TYPE_CHECKING,
)


def helper():
    from gyrinx.site.models import notify as inner
    from gyrinx.site.models import notify_many as many

    return inner, many


class Loader:
    from gyrinx.site.models import notify as class_notify

    marker = class_notify


if TYPE_CHECKING:
    from gyrinx.site.models import notify as typed_notify

    TYPED = typed_notify

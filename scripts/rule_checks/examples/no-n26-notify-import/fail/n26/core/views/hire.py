"""A view that imports notify helpers, beside a notify= boolean of the same name."""

from gyrinx.site.models import notify, notify_list_owner

IMPORTED = notify
OWNER = notify_list_owner


def hire_feedback(request, gang, result, *, notify=True):
    from gyrinx.site.models import notify as send
    from gyrinx.site.models import notify_campaign_arbitrator as arb

    if notify:
        return send, arb
    return gang, result, IMPORTED, OWNER

"""A view that imports notify, beside a notify= boolean of the same name."""

from gyrinx.site.models import notify

IMPORTED = notify


def hire_feedback(request, gang, result, *, notify=True):
    from gyrinx.site.models import notify as send

    if notify:
        return send
    return gang, result, IMPORTED

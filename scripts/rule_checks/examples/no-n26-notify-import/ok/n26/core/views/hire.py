"""notify= is a boolean. The identifier is not the platform import."""

from n26.notifications import tell


def hire_feedback(request, gang, result, *, notify=True):
    if not notify:
        return result
    return tell(gang, result)

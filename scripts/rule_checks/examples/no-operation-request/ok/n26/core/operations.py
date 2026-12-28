"""Request uses this rule does not own."""

from uuid import UUID


def hire(*, gang, actor, request_key: UUID | None = None):
    """The HTTP request stays in the view."""
    return gang, actor, request_key


def correlation():
    from n26.request_context import current_request_correlation

    found = current_request_correlation()
    return found.request_id if found else None

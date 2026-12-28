"""Request uses this rule does not own."""


def handle_refund(*, user, request_refund: bool):
    """The HTTP request stays in the view."""
    return user, request_refund


def handle_edit(*, user, fighter):
    return user, fighter

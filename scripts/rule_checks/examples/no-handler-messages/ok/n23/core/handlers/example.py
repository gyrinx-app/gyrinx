"""Flash-message uses this rule does not own."""

from django.core.exceptions import ValidationError


def handle_edit(*, fighter, public_message: str = ""):
    """The view queues the flash. Handlers return domain text."""
    if not fighter:
        raise ValidationError("Choose a fighter.")
    return fighter, public_message


def handle_refund(*, request_refund: bool):
    return request_refund

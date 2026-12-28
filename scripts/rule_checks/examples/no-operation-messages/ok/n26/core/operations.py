"""Flash-message uses this rule does not own."""

from django.contrib.auth.models import User


def hire(*, gang, actor, public_message: str = ""):
    """The view queues the flash. Operations return domain text."""
    return gang, actor, public_message, User


def refuse(message: str):
    return message

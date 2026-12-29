"""Write handlers this rule owns."""

from django.db import transaction


def handle_fighter_archive_toggle(user, lst, fighter):
    return user, lst, fighter


def handle_fighter_deletion(*, user, lst, fighter):
    return user, lst, fighter


@transaction.atomic
def handle_fighter_kill(user, *, lst, fighter):
    return user, lst, fighter


@transaction.atomic
def handle_fighter_resurrect(*args, **kwargs):
    return args, kwargs

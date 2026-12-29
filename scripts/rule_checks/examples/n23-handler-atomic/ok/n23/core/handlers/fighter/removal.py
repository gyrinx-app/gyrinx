"""Write handlers and a helper the rule leaves alone."""

from django.db import transaction
from django.db.transaction import atomic as in_transaction


@transaction.atomic
def handle_fighter_archive_toggle(*, user, lst, fighter):
    return user, lst, fighter


@transaction.atomic()
def handle_fighter_deletion(*, user, lst, fighter):
    return user, lst, fighter


@in_transaction
def handle_fighter_kill(*, user, lst, fighter):
    return user, lst, fighter


def calculate_refund_credits(lst, cost):
    return lst, cost

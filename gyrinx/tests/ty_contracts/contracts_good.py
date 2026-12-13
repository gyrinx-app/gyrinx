"""Calls ty must accept for the enrolled critical-path contracts.

These modules live under tests/, which `uv run ty check` excludes. The
companion file holds the calls ty must reject. A signature regression
fails an assert_type here, or adds a diagnostic on this file.
"""

from typing import assert_type

from django.contrib.flatpages.models import FlatPage
from django.db.models import QuerySet

from gyrinx.pages.access import FlatPageReader, accessible_flatpages
from gyrinx.tasks.executor import TaskFunction, run_task
from gyrinx.tasks.route import TaskRoute
from n23.content.models import ContentCounter
from n23.core.handlers.fighter.counter_spend import (
    CounterSpendResult,
    handle_counter_spend,
)
from n23.core.models.list import ListFighter
from n26.core.models.cycle import CampaignCycleTransition, PhaseCreditReceipt
from n26.core.models.gang import Gang
from n26.core.models.post_battle import PostBattleDraft
from n26.core.printing import DetailGroup, balance_columns
from n26.core.rows import Contribution
from n26.core.schedule import CreditAmount


def _noop() -> None:
    return None


def spend_counter(
    user: object,
    fighter: ListFighter,
    counter: ContentCounter,
) -> CounterSpendResult:
    return assert_type(
        handle_counter_spend(
            user=user,
            fighter=fighter,
            counter=counter,
            amount=1,
            reason="ammo",
        ),
        CounterSpendResult,
    )


def list_pages(user: FlatPageReader | None) -> QuerySet[FlatPage]:
    if user is not None and user.is_authenticated:
        return assert_type(
            accessible_flatpages(site_id=1, user=user),
            QuerySet[FlatPage],
        )
    return assert_type(
        accessible_flatpages(site_id=1, user=None),
        QuerySet[FlatPage],
    )


def schedule_task() -> TaskRoute:
    return assert_type(TaskRoute(_noop, ack_deadline=600), TaskRoute)


def deliver(func: TaskFunction) -> tuple[bool, object | None, BaseException | None]:
    return assert_type(
        run_task(func, task_name="noop", task_id="1", args=(), kwargs={}),
        tuple[bool, object | None, BaseException | None],
    )


def store_draft() -> PostBattleDraft:
    payload: PostBattleDraft = {
        "schema": 2,
        "credit_lines": [],
        "gang_counters": {},
        "participation_confirmed": False,
        "models": [],
    }
    return assert_type(payload, PostBattleDraft)


def split_columns(groups: list[DetailGroup]) -> list[list[DetailGroup]]:
    return assert_type(balance_columns(groups, 2), list[list[DetailGroup]])


def fixed_credits() -> CreditAmount:
    return assert_type(CreditAmount(fixed=10), CreditAmount)


def separation_key(contribution: Contribution) -> str | None:
    return assert_type(
        contribution.separation.key if contribution.separation else None,
        str | None,
    )


def guarded_receipt(entry: CampaignCycleTransition, gang: Gang) -> object:
    previous = PhaseCreditReceipt.objects.filter(entry=entry, gang=gang).first()
    if previous:
        return previous.pk
    return None

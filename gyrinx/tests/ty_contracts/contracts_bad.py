"""Calls ty must reject for the enrolled critical-path contracts."""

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


def spend_counter_amount(
    user: object,
    fighter: ListFighter,
    counter: ContentCounter,
) -> CounterSpendResult:
    return handle_counter_spend(
        user=user,
        fighter=fighter,
        counter=counter,
        amount="1",
        reason="ammo",
    )


def spend_counter_fighter(
    user: object,
    fighter: ListFighter | None,
    counter: ContentCounter,
) -> CounterSpendResult:
    nullable = fighter
    return handle_counter_spend(
        user=user,
        fighter=nullable,
        counter=counter,
        amount=1,
        reason="ammo",
    )


def list_pages_user() -> QuerySet:
    return accessible_flatpages(site_id=1, user="guest")


def list_pages_unchecked(user: FlatPageReader | None) -> QuerySet:
    if user.is_authenticated:
        return accessible_flatpages(site_id=1, user=user)
    return accessible_flatpages(site_id=1, user=None)


def schedule_task() -> TaskRoute:
    return TaskRoute(_noop, ack_deadline="600")


def deliver(
    func: TaskFunction | None,
) -> tuple[bool, object | None, BaseException | None]:
    return run_task(func, task_name="noop", task_id="1", args=(), kwargs={})


def accept(payload: PostBattleDraft) -> PostBattleDraft:
    return payload


def store_draft() -> PostBattleDraft:
    malformed: PostBattleDraft = {
        "schema": 1,
        "credit_lines": [],
        "gang_counters": {},
        "participation_confirmed": False,
        "models": [],
    }
    return accept(malformed)


def split_columns(groups: list[DetailGroup]) -> list[list[DetailGroup]]:
    return balance_columns(groups, "2")


def fixed_credits() -> CreditAmount:
    return CreditAmount(fixed="10")


def separation_key(contribution: Contribution) -> str:
    return contribution.separation.key


def unguarded_receipt(entry: CampaignCycleTransition, gang: Gang) -> object:
    previous = PhaseCreditReceipt.objects.filter(entry=entry, gang=gang).first()
    return previous.pk

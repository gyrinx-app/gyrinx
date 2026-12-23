"""Materialise audiences hourly and on publication of new eligibility rules."""

from django.tasks import task

from gyrinx.accounts.audiences import refresh_audiences
from gyrinx.tasks import TaskRoute


@task
def refresh_audience_statistics():
    refresh_audiences(update_stats=True)


@task
def publish_audiences(user_ids: list[int] | None = None):
    refresh_audiences(user_ids=user_ids)


task_routes = [
    TaskRoute(refresh_audience_statistics, schedule="17 * * * *", ack_deadline=600),
    TaskRoute(publish_audiences, ack_deadline=600),
]

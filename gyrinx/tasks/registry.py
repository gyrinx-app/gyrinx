from django.tasks import Task

from gyrinx.tasks.discovery import discover_task_routes
from gyrinx.tasks.route import TaskRoute

_tasks: list[TaskRoute] | None = None


def _get_tasks() -> list[TaskRoute]:
    global _tasks
    if _tasks is None:
        _tasks = discover_task_routes()
    return _tasks


def get_task(name: str) -> TaskRoute | None:
    for route in _get_tasks():
        if route.name == name:
            return route
    return None


def get_registered_task(name: str) -> Task:
    """Return the Django Task registered under this function name.

    Stored executions keep the function name. Result reads need the same
    Task object Django's Task.get_result compares against.
    """
    route = get_task(name)
    func = route.func if route is not None else None
    if isinstance(func, Task):
        return func
    raise ValueError(
        f"Task {name!r} is not a registered @task. Add "
        f"TaskRoute({name}) to the task_routes list in the "
        f"tasks.py module that declares it."
    )


def get_all_tasks() -> list[TaskRoute]:
    return _get_tasks()

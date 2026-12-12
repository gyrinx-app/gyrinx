import importlib

from django.core.checks import Error, register
from django.tasks import Task

from gyrinx.tasks.discovery import ROUTES_ATTR, first_party_task_modules
from gyrinx.tasks.registry import get_all_tasks

TASK_MODULES: tuple[str, ...] = ()


def _task_module_paths(routes):
    paths = list(TASK_MODULES)
    paths += [route.path.rsplit(".", 1)[0] for route in routes]
    paths += first_party_task_modules()
    return list(dict.fromkeys(paths))


def _declared_tasks(module_paths):
    declared = {}
    for mod_path in module_paths:
        try:
            module = importlib.import_module(mod_path)
        except ModuleNotFoundError as exc:
            if exc.name == mod_path or mod_path.startswith(f"{exc.name}."):
                continue
            raise
        for obj in vars(module).values():
            if isinstance(obj, Task) and obj.func.__module__ == mod_path:
                declared[obj.func.__name__] = mod_path
    return declared


@register()
def check_tasks_registered(app_configs, **kwargs):
    errors = []
    routes = get_all_tasks()
    registered = {route.name for route in routes}
    declared = _declared_tasks(_task_module_paths(routes))

    for name, mod_path in sorted(declared.items()):
        if name not in registered:
            errors.append(
                Error(
                    f"Background task '{name}' ({mod_path}) is declared with @task "
                    f"but not registered.",
                    hint=(
                        f"Add `TaskRoute({name})` to the `{ROUTES_ATTR}` list in "
                        f"{mod_path.replace('.', '/')}.py (create the list if the "
                        f"module hasn't got one). Unregistered tasks pass locally "
                        f"(dev's ImmediateBackend and .func test calls skip the "
                        f"registry) but fail on enqueue in production."
                    ),
                    id="gyrinx.tasks.E001",
                )
            )

    for route in routes:
        if not isinstance(route.func, Task):
            errors.append(
                Error(
                    f"Registry entry '{route.name}' is not a @task-decorated function.",
                    hint=(
                        f"Every TaskRoute in a `{ROUTES_ATTR}` list must wrap a "
                        f"function decorated with django.tasks @task."
                    ),
                    id="gyrinx.tasks.E002",
                )
            )
    return errors

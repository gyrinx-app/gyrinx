import importlib
import importlib.util

from django.apps import apps as django_apps
from django.core.exceptions import ImproperlyConfigured

from gyrinx.tasks.route import TaskRoute

TASK_MODULE_NAME = "tasks"

ROUTES_ATTR = "task_routes"

FIRST_PARTY_PREFIXES = ("gyrinx.", "n23.", "n26.")


def first_party_task_modules() -> list[str]:
    modules = []
    for app_config in django_apps.get_app_configs():
        if not app_config.name.startswith(FIRST_PARTY_PREFIXES):
            continue
        candidate = f"{app_config.name}.{TASK_MODULE_NAME}"
        try:
            spec = importlib.util.find_spec(candidate)
        except ImportError, AttributeError, ValueError:
            spec = None
        if spec is not None:
            modules.append(candidate)
    return modules


def discover_task_routes() -> list[TaskRoute]:
    routes: list[TaskRoute] = []
    seen: dict[str, str] = {}

    for mod_path in first_party_task_modules():
        module = importlib.import_module(mod_path)
        declared = getattr(module, ROUTES_ATTR, None)
        if declared is None:
            continue

        for route in declared:
            if not isinstance(route, TaskRoute):
                raise ImproperlyConfigured(
                    f"{mod_path}.{ROUTES_ATTR} contains {route!r}, which is not a "
                    f"TaskRoute. Wrap the task: TaskRoute(my_task)."
                )
            if route.name in seen:
                raise ImproperlyConfigured(
                    f"Duplicate task name '{route.name}' declared in both "
                    f"{seen[route.name]}.{ROUTES_ATTR} and {mod_path}.{ROUTES_ATTR}. "
                    f"Task names must be unique across the project."
                )
            seen[route.name] = mod_path
            routes.append(route)

    return routes

import datetime
from collections.abc import Callable
from dataclasses import dataclass

from django.utils.functional import Promise

__all__ = [
    "MaintenanceOperation",
    "all_operations",
    "operation_label",
    "operations",
    "register_operation",
    "resolve_operation",
]


@dataclass(frozen=True)
class MaintenanceOperation:
    operation: str
    # Choice labels are lazy translation proxies. They render as text.
    name: str | Promise
    description: str | Promise = ""
    view: Callable | None = None
    slug: str | None = None
    detail_template: str | None = None
    added: datetime.date | None = None
    write_scope: str | None = None

    @property
    def url_slug(self) -> str:
        return self.slug or self.operation

    @property
    def route(self) -> str:
        return f"maintenance/{self.url_slug.replace('_', '-')}/"

    @property
    def url_name(self) -> str:
        return f"maintenance_{self.url_slug}"


_operations: dict[str, MaintenanceOperation] = {}


def register_operation(operation: MaintenanceOperation) -> None:
    _operations[operation.operation] = operation


def operations() -> tuple[MaintenanceOperation, ...]:
    return tuple(op for op in _operations.values() if op.view is not None)


def all_operations() -> tuple[MaintenanceOperation, ...]:
    return tuple(_operations.values())


def resolve_operation(operation: str | None) -> MaintenanceOperation | None:
    return _operations.get(operation) if operation else None


def operation_label(operation: str) -> str | Promise:
    known = _operations.get(operation)
    return known.name if known else operation

"""HTTP uses this rule does not own."""

from dataclasses import dataclass
from uuid import UUID


@dataclass
class Result:
    miniature: object


def render_rows(*, miniature):
    """The view renders the page and redirects."""
    return Result(miniature)


def hire(*, gang, actor, request_key: UUID | None = None):
    return render_rows(miniature=gang)

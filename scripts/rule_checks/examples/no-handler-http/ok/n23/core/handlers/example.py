"""HTTP uses this rule does not own."""

from dataclasses import dataclass


@dataclass
class Result:
    fighter: object


def render_rows(*, fighter):
    """The view renders the page and redirects."""
    return Result(fighter)


def handle_edit(*, user, fighter):
    return render_rows(fighter=fighter)

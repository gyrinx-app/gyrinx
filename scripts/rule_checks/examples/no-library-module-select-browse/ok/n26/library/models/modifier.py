"""select and browse uses this rule does not own."""

from other import select as other_select

from n26.core import constraints, fields, models, status
from n26.core.constraints import exactly_one_of
from n26.core.fields import ULIDField
from n26.core.models import Base
from n26.core.status import Status

from ...core.models import Base as relative_base

# from n26.core import select
NOTE = "from n26.core.browse import browse"


def compile_scope():
    import n26.core.select
    from n26.core import select
    from n26.core.browse import browse
    from n26.core.operations import operation

    return (
        select,
        browse,
        n26.core.select,
        exactly_one_of,
        Base,
        relative_base,
        Status,
        other_select,
        operation,
        ULIDField,
        models,
        constraints,
        fields,
        status,
    )


async def load_browse():
    from n26.core import browse

    return browse


class Scope:
    def as_selector(self):
        from n26.core.select import Anything

        return Anything

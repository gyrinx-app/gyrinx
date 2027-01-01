from typing import TYPE_CHECKING

import n26.core.browse
import n26.core.card
import n26.core.select
import n26.core.select as selector
from n26.core import *  # noqa: F403
from n26.core import browse, operations, select
from n26.core import browse as browse_mod
from n26.core import select as sel
from n26.core.browse import EQUIPMENT_LIST
from n26.core.operations import operation
from n26.core.select import Anything
from n26.core.views.edit import EDITABLE_KINDS

from ...core.operations import relative_operation

USED = (
    browse,
    browse_mod,
    select,
    sel,
    EQUIPMENT_LIST,
    Anything,
    n26.core.browse,
    n26.core.select,
    selector,
    operation,
    operations,
    n26.core.card,
    EDITABLE_KINDS,
    relative_operation,
)


class Scope:
    from n26.core import select as class_select

    marker = class_select


if TYPE_CHECKING:
    from n26.core.browse import browse as typed_browse

    TYPED = typed_browse

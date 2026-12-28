"""Runtime library imports this rule owns."""

from typing import TYPE_CHECKING

import n26.library
import n26.library.models.defaults
import n26.library.models.defaults as defaults
from n26.library import models
from n26.library.models import defaults as default_models
from n26.library.models.defaults import DefaultAssignmentSet
from n26.library.models.defaults import DefaultAssignmentSet as DAS

from ... import library as relative_library
from ...library.models.defaults import DefaultAssignmentSet as RelativeSet

USED = (
    n26.library,
    defaults,
    models,
    default_models,
    DefaultAssignmentSet,
    DAS,
    RelativeSet,
    relative_library,
)


class Loader:
    from n26.library.models.defaults import DefaultAssignmentSet as class_set

    marker = class_set


def load_default_set():
    from n26.library.models.defaults import DefaultAssignmentSet as loaded

    return loaded


if TYPE_CHECKING or True:
    from n26.library.models.defaults import DefaultAssignmentSet as widened

    WIDENED = widened


if not TYPE_CHECKING:
    from n26.library.models.defaults import DefaultAssignmentSet as negated

    NEGATED = negated


if TYPE_CHECKING:
    TYPED = True
else:
    from n26.library.models.defaults import DefaultAssignmentSet as else_set

    ELSE_SET = else_set


if False:
    pass
elif True:
    from n26.library.models.defaults import DefaultAssignmentSet as elif_set

    ELIF_SET = elif_set

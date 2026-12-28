"""Runtime library imports this rule owns."""

from typing import TYPE_CHECKING

import n26.library
import n26.library.models.defaults
import n26.library.models.defaults as defaults
from n26.library import models
from n26.library.models import defaults as default_models
from n26.library.models.defaults import DefaultAssignmentSet
from n26.library.models.defaults import DefaultAssignmentSet as DAS

USED = (
    n26.library,
    defaults,
    models,
    default_models,
    DefaultAssignmentSet,
    DAS,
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

"""Library imports this rule does not own."""

import typing
from typing import TYPE_CHECKING

# from n26.library.models.defaults import DefaultAssignmentSet
NOTE = "library.DefaultAssignmentSet"


if TYPE_CHECKING:
    from n26.library.models.defaults import DefaultAssignmentSet

    from ...library.models.defaults import DefaultAssignmentSet as RelativeSet

    TYPED = DefaultAssignmentSet
    RELATIVE = RelativeSet


if typing.TYPE_CHECKING:
    from n26.library.models.defaults import DefaultAssignmentSet as TypedSet

    TYPED_ALIAS = TypedSet


if TYPE_CHECKING:
    from n26.library.models.defaults import DefaultAssignmentSet as ParenSet

    PAREN = ParenSet

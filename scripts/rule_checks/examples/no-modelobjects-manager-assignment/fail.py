"""Contract assignments this rule owns. scripts/lint_ast.sh requires matches."""

from typing import Self

import gyrinx.typed_manager as typed_manager
from gyrinx.typed_manager import (
    ContentObjects,
    HistoryAwareObjects,
    ManyRelatedObjects,
    ModelObjects,
)


class Gang:
    objects = ModelObjects()
    objects = ModelObjects[Self]()
    objects = ModelObjects
    objects: ModelObjects[Self] = ModelObjects()
    held = ModelObjects[Self]()
    objects = typed_manager.ModelObjects()
    objects = typed_manager.ModelObjects[Self]()
    objects = HistoryAwareObjects()
    objects = ContentObjects[Self]()
    assignments = ManyRelatedObjects()

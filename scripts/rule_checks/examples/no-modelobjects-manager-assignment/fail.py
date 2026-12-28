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
    call = ModelObjects()
    subscript_call = ModelObjects[Self]()
    bare = ModelObjects
    annotated: ModelObjects[Self] = ModelObjects()
    held = ModelObjects[Self]()
    module_call = typed_manager.ModelObjects()
    module_subscript_call = typed_manager.ModelObjects[Self]()
    history = HistoryAwareObjects()
    content = ContentObjects[Self]()
    related = ManyRelatedObjects()
    bare_subscript = ModelObjects[Self]
    module_subscript = typed_manager.ModelObjects[Self]
    parenthesized = ModelObjects()
    parenthesized_subscript_call = ModelObjects[Self]()
    nested_parentheses = ModelObjects()

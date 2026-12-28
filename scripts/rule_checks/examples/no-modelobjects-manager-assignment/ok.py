"""Contract uses this rule does not own. scripts/lint_ast.sh requires no matches."""

from typing import Self

from django.db import models

from gyrinx.typed_manager import ManyRelatedObjects, ModelObjects


class CampaignManager:
    pass


class Gang:
    objects: ModelObjects[Self]
    members: ModelObjects[Self]
    assignments: ManyRelatedObjects[Self]
    assignments = models.ManyToManyField("self")
    objects = CampaignManager()


class HistoryQuery(ModelObjects):
    pass


text = "objects = ModelObjects()"

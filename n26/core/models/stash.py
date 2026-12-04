from typing import TYPE_CHECKING, ClassVar, Self

from django.db import models

from n26.core.models.abstract import Base, Rated

if TYPE_CHECKING:
    from n26.core.models.typed_manager import ModelObjects


class Stash(Base, Rated):
    """An assignment host for a gang's stored equipment: storage, not a model.

    It has no name, XP or profile and is never drawn as a card. Its pinned
    rating is one term of the gang's wealth: stashed gear counts toward
    what the gang is worth, not toward its rating.
    """

    if TYPE_CHECKING:
        objects: ClassVar[ModelObjects[Self]]

    gang = models.OneToOneField(
        "n26.Gang", on_delete=models.CASCADE, related_name="stash"
    )

    class Meta:
        verbose_name = "stash"
        verbose_name_plural = "stashes"

    def __str__(self):
        return f"{self.gang.name}'s stash"

    def recompute_rating(self):
        from n26.core.reconcile import sum_rating

        return sum_rating(stash_root=self)

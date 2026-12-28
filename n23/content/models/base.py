"""
Base classes and utilities for content models.

This module provides the abstract Content base class that all content models
inherit from. The Content class inherits from gyrinx.models.Base which provides:
- UUID primary key
- created/modified timestamps

It also provides ContentQuerySet and ContentManager which handle filtering
of pack-associated content by default.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Self

from django.db import models

from gyrinx.models import Base

if TYPE_CHECKING:
    from django.contrib.auth.base_user import AbstractBaseUser
    from django.contrib.auth.models import AnonymousUser


class ContentQuerySet[ModelT: models.Model](models.QuerySet[ModelT]):
    """Base QuerySet for content models with pack-awareness.

    Provides methods for filtering content based on pack membership.
    """

    def _pack_items_for_model(self):
        """Get pack items filtered to this model's content type.

        Uses field lookups rather than ContentType.objects.get_for_model()
        to avoid database queries at queryset construction time.
        """
        from n23.core.models.pack import CustomContentPackItem

        # QuerySet.model is None until the manager is contributed to a model.
        model = self.model
        assert model is not None
        return CustomContentPackItem.objects.filter(
            content_type__app_label=model._meta.app_label,
            content_type__model=model._meta.model_name,
        )

    def exclude_pack_content(self):
        """Exclude content that belongs to any pack."""
        from django.db.models import Exists, OuterRef

        pack_exists = self._pack_items_for_model().filter(object_id=OuterRef("pk"))
        return self.filter(~Exists(pack_exists))

    def with_packs(self, packs, include_archived_items=False):
        """Return items not in any pack plus items from specified packs.

        By default, archived ``CustomContentPackItem`` rows are excluded —
        pack-owner / editor UIs (forms in ``core/forms/pack.py``, querysets
        in ``core/views/pack.py``) rely on this so that soft-deleted items
        don't reappear in dropdowns or library views.

        Subscriber-side callers — code driven by a ``List.packs`` or
        ``Campaign.packs`` subscription — should pass
        ``include_archived_items=True``. Archiving is a pack-owner
        soft-delete and must not retract content from lists/gangs already
        subscribed to the pack. ``pack-archive``
        (``python scripts/rule_checks.py pack-archive``) checks that flag.
        See "Archived content pack behaviour" in n23/AGENTS.md.
        """
        from django.db.models import Exists, OuterRef

        pack_items = self._pack_items_for_model().filter(object_id=OuterRef("pk"))
        not_in_any_pack = ~Exists(pack_items)
        membership = pack_items.filter(pack__in=packs)
        if not include_archived_items:
            membership = membership.filter(archived=False)
        in_specified_packs = Exists(membership)
        return self.filter(not_in_any_pack | in_specified_packs)


class ContentManager[ModelT: models.Model](
    models.Manager[ModelT, ContentQuerySet[ModelT]]
):
    """Base manager for content models that excludes pack content by default.

    The default queryset filters out content that belongs to any pack.
    Use all_content() to bypass this filter, or with_packs() to include
    content from specific packs.
    """

    _queryset_class = ContentQuerySet

    def get_queryset(self) -> ContentQuerySet[ModelT]:
        return super().get_queryset().exclude_pack_content()

    def exclude_pack_content(self) -> ContentQuerySet[ModelT]:
        return self.get_queryset().exclude_pack_content()

    def all_content(self) -> ContentQuerySet[ModelT]:
        """Return all content including pack items."""
        return super().get_queryset()

    def with_packs(self, packs, include_archived_items=False):
        """Return base content plus content from specified packs.

        See ``ContentQuerySet.with_packs`` for the ``include_archived_items``
        flag — subscriber paths should pass ``True``, owner paths leave the
        default.
        """
        return (
            super()
            .get_queryset()
            .with_packs(packs, include_archived_items=include_archived_items)
        )


class Content(Base):
    """
    An abstract base model that captures common fields for all content-related
    models. Subclasses should inherit from this to store standard metadata.
    """

    if TYPE_CHECKING:
        # simple_history reads this on the instance in ``get_history_user``.
        # It is not a model field. Content models declare ``HistoricalRecords``
        # themselves; this base does not install that descriptor.
        _history_user: AbstractBaseUser | AnonymousUser | None

    objects: ContentManager[Self]
    if not TYPE_CHECKING:
        objects = ContentManager.from_queryset(ContentQuerySet)()

    class Meta:
        abstract = True


@dataclass
class RulelineDisplay:
    """A dataclass for displaying rules in a consistent format."""

    # Source constants
    SOURCE_DEFAULT = "default"
    SOURCE_EQUIPMENT = "equipment"
    SOURCE_USER = "user"

    value: str
    modded: bool = False
    source: str = SOURCE_DEFAULT

    @property
    def source_label(self):
        """Human-readable label for the source of this rule."""
        labels = {
            self.SOURCE_EQUIPMENT: "Added by equipment, accessories or upgrades",
            self.SOURCE_USER: "Added by user edit",
        }
        return labels.get(self.source, "")


@dataclass
class StatlineDisplay:
    """A dataclass for displaying stats in a consistent format."""

    name: str
    field_name: str
    value: str
    classes: str = ""
    modded: bool = False
    highlight: bool = False
    # What changed this stat, for the tooltip — "Eye Injury", "Bionic eye
    # (mundane), Eye Injury". Empty when nothing did, or when the value moved
    # through an override rather than a modification.
    modded_by: str = ""

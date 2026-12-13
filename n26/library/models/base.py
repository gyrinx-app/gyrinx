"""
The abstract ``Content`` base class.

Default-open pack scoping
-------------------------

The manager here does **no** implicit filtering. ``Profile.objects.all()``
returns every profile in every pack, archived or not, and following a FK from
user data always resolves. Narrowing is opt-in, and belongs only at the
handful of *discovery and authoring* surfaces that ask "what may this user
pick from?" — search, pickers, pack galleries, admin.

Default-open scoping means:

- The "forgot pack context" bug class cannot occur — the failure mode of
  forgetting to filter is *showing too much on a discovery page*, which is
  visible and cheap, rather than *silently dropping content a user owns*.
- Eligibility ("may this user add that pack's content?") is enforced once, at
  assignment time in forms and handlers, not re-derived on every read.
- Pack scoping is an ordinary indexed ``WHERE pack_id IN (...)`` on the content
  table, not an ``EXISTS`` anti-join against a generic-FK side table.

Archived content behaves the same way, for the same reason: archiving a pack
or an item is a soft delete by its owner and must not retract content from
lists that already reference it.

Staged content is the mirror image, and is read the same way. A staged row
has not been put live yet: it is held back from every surface where a
player adds to a gang, and it is nowhere else's business — a card, a sheet,
a ledger line reads whatever it holds, staged or not. ``selectable()`` is
where the gate is; who may see past it is decided by
``n26.library.staged.sees_staged``, and a discovery surface passes that
decision in as ``include_staged``.
"""

from typing import TYPE_CHECKING, ClassVar, Self

from django.conf import settings
from django.db import models
from django.db.models.options import Options

from n26.core.models import Archived, Base
from n26.library.models.pack import ContentPack, default_pack_id


class ContentQuerySet[ModelT: models.Model](models.QuerySet[ModelT]):
    """Explicit, opt-in narrowing helpers.

    None of these are applied by default. Reach for them at discovery and
    authoring surfaces only.
    """

    def in_packs(self, packs):
        """Narrow to content whose primary pack is one of ``packs``.

        ``packs`` may be pack instances, pks, or a queryset.
        """
        return self.filter(pack__in=packs)

    def in_default_pack(self):
        """Narrow to the N26 pack."""
        return self.filter(pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG)

    def outside_campaign_packs(self):
        """Drop content in a campaign's own pack.

        A campaign pack is a player's working space. Staff listings and their
        counts keep its content apart from the library they maintain. Test the
        relationship rather than the pack's owner: a person may own another
        pack that staff still author.
        """
        return self.filter(pack__campaign__isnull=True)

    def unarchived(self):
        """Drop archived content, and content in archived packs."""
        return self.filter(archived=False, pack__archived=False)

    def live(self):
        """Drop staged content — rows an author is still holding back.

        The mirror of ``unarchived``: an archived row was live and has been
        withdrawn from discovery, a staged row has not been put live yet.
        Either way every existing reference to it goes on resolving.
        """
        return self.filter(staged=False)

    def selectable(self, packs=(), *, include_staged=False):
        """Content a user may choose from: the default pack, plus ``packs``.

        This is the discovery-surface query — a picker, a search, a gallery.
        Archived content is excluded here because you should not be able to
        *newly* select it, which is a separate question from whether existing
        references to it still resolve (they do).

        Staged content is excluded for the same reason, unless the reader
        may see it (``n26.library.staged.sees_staged``): an author checking
        their own work, or an account the staged-content flag has been
        opened to, is shown the library as it will stand once everything
        staged is live.
        """
        found = self.filter(
            models.Q(pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG)
            | models.Q(pack__in=packs)
        ).unarchived()
        return found if include_staged else found.live()

    def with_pack(self):
        """``select_related`` the pack. Cheap, and avoids N+1 on ``__str__``."""
        return self.select_related("pack")


class ContentManager[ModelT: models.Model](
    models.Manager[ModelT, ContentQuerySet[ModelT]]
):
    _queryset_class = ContentQuerySet

    def in_packs(self, packs) -> ContentQuerySet[ModelT]:
        return self.get_queryset().in_packs(packs)

    def in_default_pack(self) -> ContentQuerySet[ModelT]:
        return self.get_queryset().in_default_pack()

    def outside_campaign_packs(self) -> ContentQuerySet[ModelT]:
        return self.get_queryset().outside_campaign_packs()

    def unarchived(self) -> ContentQuerySet[ModelT]:
        return self.get_queryset().unarchived()

    def live(self) -> ContentQuerySet[ModelT]:
        return self.get_queryset().live()

    def selectable(self, packs=(), *, include_staged=False) -> ContentQuerySet[ModelT]:
        return self.get_queryset().selectable(packs, include_staged=include_staged)

    def with_pack(self) -> ContentQuerySet[ModelT]:
        return self.get_queryset().with_pack()


class Content(Base, Archived):
    """Abstract base for every content model.

    Gives you a ULID pk, created/modified timestamps, archive flags, and a
    required primary pack defaulting to N26.
    """

    # Django's metaclass installs ``_meta`` on each concrete kind.
    _meta: ClassVar[Options]

    pack = models.ForeignKey(
        ContentPack,
        on_delete=models.PROTECT,
        related_name="%(app_label)s_%(class)s_set",
        default=default_pack_id,
        db_index=True,
        help_text="The pack this content belongs to. Defaults to N26.",
    )

    # Off by default so every path that writes content — the verbs, an
    # import, a campaign making its own rows — makes live rows unless it
    # says otherwise. The authoring pages are where the default is staged,
    # because hand-authored content is the kind that is checked before it
    # is shown.
    staged = models.BooleanField(
        default=False,
        help_text=(
            "Held back from players until an author puts it live. Not offered "
            "where players add to a gang: creating a gang, hiring, equipment "
            "lists, the Trading Post, skills and choices. Anything a gang "
            "already holds stays as it is."
        ),
    )

    objects: ContentManager[Self]
    if not TYPE_CHECKING:
        objects = ContentManager()

    class Meta:
        abstract = True

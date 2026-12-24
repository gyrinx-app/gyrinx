import logging
import re
from collections import defaultdict, namedtuple
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, Self
from uuid import UUID

from django.contrib import admin
from django.contrib.postgres.aggregates import ArrayAgg
from django.core import validators
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import (
    Case,
    F,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Concat, JSONObject
from django.utils.functional import cached_property
from simple_history.models import HistoricalRecords

from gyrinx.base_models import AppBase
from gyrinx.tracing import traced
from gyrinx.typed_manager import read_annotation
from n23.content.models import (
    ContentEquipment,
    ContentEquipmentCategory,
    ContentEquipmentCategoryFighterRestriction,
    ContentEquipmentInjuryLink,
    ContentEquipmentUpgrade,
    ContentFighter,
    ContentFighterCategoryTerms,
    ContentFighterDefaultAssignment,
    ContentFighterEquipmentCategoryLimit,
    ContentFighterEquipmentListItem,
    ContentFighterHouseOverride,
    ContentFighterPsykerPowerDefaultAssignment,
    ContentModFighterRule,
    ContentModFighterSkill,
    ContentModFighterStat,
    ContentRule,
    ContentSkill,
    ContentSkillCategory,
    ContentStat,
    ContentStatline,
    ContentWeaponAccessory,
    ContentWeaponProfile,
    RulelineDisplay,
    StatlineDisplay,
)
from n23.core.models.facts import FighterFacts
from n23.core.models.list._common import (
    ALLOWED_CATEGORY_OVERRIDES,
    validate_category_override,
)
from n23.core.models.list.equipment_set import ListFighterEquipmentSet
from n23.core.models.list.list import List
from n23.core.models.util import ModContext
from n23.models import FighterCategoryChoices, format_cost_display

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager

    from n23.core.models.list.advancement import ListFighterAdvancement
    from n23.core.models.list.assignment import ListFighterEquipmentAssignment
    from n23.core.models.list.campaign_state import (
        CapturedFighter,
        ListFighterCounter,
        ListFighterInjury,
        ListFighterStatOverride,
    )
    from n23.core.models.list.equipment_set import ListFighterEquipmentSet
    from n23.core.models.list.psyker import ListFighterPsykerPowerAssignment
    from n23.core.models.list.roll_result import ListFighterRollResult
    from n23.core.models.list.virtual import (
        VirtualListFighterEquipmentAssignment,
    )

logger = logging.getLogger(__name__)
pylist = list

# Display tuple for a fighter's counters: the content counter, its current
# value, and whether the value exceeds the counter's warning stat.
FighterCounterDisplay = namedtuple(
    "FighterCounterDisplay", ["counter", "value", "warn"]
)


@dataclass(frozen=True)
class InjuryTreatment:
    """One item of equipment treating one injury, and how (#1027)."""

    equipment: ContentEquipment
    mode: ContentEquipmentInjuryLink.Mode


@dataclass(frozen=True)
class InjuryDisplay:
    """A fighter's injury alongside any gear treating it.

    ``treatments`` is empty for an untreated injury, which is the common case.
    """

    injury: ListFighterInjury
    treatments: pylist[InjuryTreatment]

    @property
    def is_treated(self) -> bool:
        return bool(self.treatments)

    @property
    def treated_by(self) -> str:
        """Comma-separated names of the treating equipment, for display.

        De-duplicated by name: holding two of the same item is one treatment as
        far as the reader is concerned, not "Bionic eye, Bionic eye".
        """
        names = []
        for treatment in self.treatments:
            name = str(treatment.equipment.name)
            if name not in names:
                names.append(name)
        return ", ".join(names)

    @property
    def row_span(self) -> int:
        """Rows the injury's name cell spans: itself plus any detail rows."""
        return 1 + int(self.is_treated) + int(bool(self.injury.notes))


class ListFighterManager[ModelT: models.Model](
    models.Manager[ModelT, "ListFighterQuerySet[ModelT]"]
):
    """
    Custom manager for :model:`content.ListFighter` model.
    """

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .annotate(
                _is_linked=Case(
                    When(source_assignment__isnull=False, then=True),
                    default=False,
                ),
                _category_order=Case(
                    *[
                        When(
                            # Use category_override if set, otherwise use content_fighter__category
                            # Put linked fighters in the same category as their parent
                            Q(category_override=category)
                            | Q(
                                category_override__isnull=True,
                                content_fighter__category=category,
                            )
                            | Q(
                                source_assignment__list_fighter__category_override=category,
                                # Only consider linked fighters that are not stash fighters
                                source_assignment__list_fighter__content_fighter__is_stash=False,
                            )
                            | Q(
                                source_assignment__list_fighter__category_override__isnull=True,
                                source_assignment__list_fighter__content_fighter__category=category,
                                # Only consider linked fighters that are not stash fighters
                                source_assignment__list_fighter__content_fighter__is_stash=False,
                            ),
                            then=index,
                        )
                        for index, category in enumerate(
                            [
                                "STASH",
                                "LEADER",
                                "CHAMPION",
                                "PROSPECT",
                                "SPECIALIST",
                                "GANGER",
                                "JUVE",
                            ]
                        )
                    ],
                    # Gang Terrain always sorts last
                    When(
                        Q(category_override=FighterCategoryChoices.GANG_TERRAIN)
                        | Q(
                            category_override__isnull=True,
                            content_fighter__category=FighterCategoryChoices.GANG_TERRAIN,
                        ),
                        then=999,
                    ),
                    # Other categories (including ALLY) sort in the middle, undefined
                    default=50,
                ),
                _sort_key=Case(
                    # If this is a beast linked to a fighter, sort after the owner
                    # Check category_override first, then content_fighter__category
                    When(
                        Q(_is_linked=True)
                        & (
                            Q(category_override=FighterCategoryChoices.EXOTIC_BEAST)
                            | Q(
                                category_override__isnull=True,
                                content_fighter__category=FighterCategoryChoices.EXOTIC_BEAST,
                            )
                        ),
                        then=Concat(
                            "source_assignment__list_fighter__name", Value("~2")
                        ),
                    ),
                    # If this is a vehicle linked to a fighter, sort with the parent but come first
                    # Note: Vehicle cannot be an override category, only content_fighter__category
                    When(
                        Q(_is_linked=True)
                        & Q(
                            content_fighter__category=FighterCategoryChoices.VEHICLE,
                        ),
                        then=Concat(
                            "source_assignment__list_fighter__name", Value("~0")
                        ),
                    ),
                    # Default: regular fighters sort by their own name with a middle priority
                    default=Concat(F("name"), Value("~1")),
                    output_field=models.CharField(),
                ),
            )
            .order_by(
                "list",
                Case(
                    # First sort: captured/sold fighters (2), then dead fighters (1), then active (0)
                    When(
                        Q(capture_info__isnull=False)
                        & (
                            Q(capture_info__sold_to_guilders=True)
                            | Q(capture_info__sold_to_guilders=False)
                        ),
                        then=2,
                    ),
                    When(injury_state="dead", then=1),
                    default=0,
                ),
                "_category_order",
                "_sort_key",
            )
        )

    def with_group_keys(self):
        """
        Annotate fighters with group keys for display grouping.

        - Vehicles and their crew share the same group key (the crew's ID)
        - Vehicles linked to stash use their own ID (don't group with stash)
        - All other fighters have unique group keys (their own ID)
        """
        return self.get_queryset().annotate(
            group_key=Case(
                # If this fighter is linked to stash and is a vehicle, use own ID
                # Note: Vehicle cannot be an override category, only content_fighter__category
                When(
                    Q(source_assignment__isnull=False)
                    & Q(
                        content_fighter__category=FighterCategoryChoices.VEHICLE,
                    )
                    & Q(
                        source_assignment__list_fighter__content_fighter__is_stash=True
                    ),
                    then=F("id"),
                ),
                # If this fighter is linked, and we are a vehicle, use the linked fighter's id
                When(
                    Q(source_assignment__isnull=False)
                    & Q(
                        content_fighter__category=FighterCategoryChoices.VEHICLE,
                    ),
                    then=F("source_assignment__list_fighter__id"),
                ),
                # Default: use fighter's own ID
                default=F("id"),
                output_field=models.UUIDField(),
            ),
        )

    def create_with_facts(self, user=None, **kwargs):
        """
        Create a ListFighter and immediately calculate facts from database.

        Use this when the fighter is complete at creation (no equipment
        assignments need to be added). For fighters needing equipment first,
        use regular create() followed by manual facts_from_db().

        Args:
            user: Optional user for history tracking
            **kwargs: Fields for the new ListFighter

        Returns:
            The created ListFighter with correct cached values and dirty=False

        Note:
            Filters out rating_current and dirty since they're calculated fresh.
            Creation and facts calculation are atomic.
        """
        # Filter out cached fields that we'll recalculate
        filtered_kwargs = {
            k: v for k, v in kwargs.items() if k not in ("rating_current", "dirty")
        }

        with transaction.atomic():
            obj = self.model(**filtered_kwargs)
            # HistoryMixin and FighterFacts. ModelT is only Model, so the
            # names are looked up rather than declared on the type parameter.
            save_with_user = getattr(obj, "save_with_user", None)
            facts_from_db = getattr(obj, "facts_from_db", None)
            if not callable(save_with_user) or not callable(facts_from_db):
                raise AttributeError(
                    "ListFighter is missing save_with_user or facts_from_db"
                )
            save_with_user(user=user)
            facts_from_db(update=True)

        return obj

    def with_related_data(self, packs=None):
        return self.get_queryset().with_related_data(packs=packs)


class ListFighterQuerySet[ModelT: models.Model](models.QuerySet[ModelT]):
    """
    Custom QuerySet for :model:`content.ListFighter`.
    """

    def with_related_data(self, packs=None, *, prefetch_list=True):
        """
        Optimize queries by selecting related content_fighter and list,
        and prefetching injuries and equipment assignments.

        This is the standard optimization pattern used throughout views
        to reduce N+1 query issues.

        Args:
            packs: Optional queryset of CustomContentPack. When provided,
                prefetches for skills/rules use with_packs() so that
                ruleline/skilline can read from the prefetch cache instead
                of issuing per-fighter queries.
            prefetch_list: Set to False when prefetching fighters from a
                fully loaded list. Django then binds each fighter to that list.
        """
        from n23.core.models.list.campaign_state import ListFighterStatOverride

        # When packs are provided, use pack-aware querysets for skill/rule
        # prefetches so that ruleline() and skilline() hit the cache.
        if packs is not None:
            skills_qs = ContentSkill.objects.with_packs(
                packs, include_archived_items=True
            )
            rules_qs = ContentRule.objects.with_packs(
                packs, include_archived_items=True
            )
            skill_prefetches = [
                Prefetch("skills", queryset=skills_qs),
                Prefetch("disabled_skills", queryset=skills_qs),
                Prefetch("content_fighter__skills", queryset=skills_qs),
            ]
            rule_prefetches = [
                Prefetch("disabled_rules", queryset=rules_qs),
                Prefetch("custom_rules", queryset=rules_qs),
                Prefetch("content_fighter__rules", queryset=rules_qs),
                # Promoted fighters merge in the promoted type's rules (ruleline);
                # prefetching keeps them on the query-free fast path.
                Prefetch("promoted_content_fighter__rules", queryset=rules_qs),
            ]
        else:
            skill_prefetches = [
                "skills",
                "disabled_skills",
                "content_fighter__skills",
            ]
            rule_prefetches = [
                "disabled_rules",
                "custom_rules",
                "content_fighter__rules",
                "promoted_content_fighter__rules",
            ]

        # Prefetching the parent list's fighters here would recurse.
        list_prefetch = (
            [Prefetch("list", queryset=List.objects.with_related_data())]
            if prefetch_list
            else []
        )
        return (
            self.prefetch_related(None)  # Clear inherited lookups to prevent
            # doubling when called on a cached queryset (e.g. from
            # with_fighter_data's Prefetch). Without this, Prefetch objects
            # with custom querysets would appear twice and Django raises
            # ValueError("lookup was already seen with a different queryset").
            .select_related(
                "content_fighter",
                "content_fighter__house",
                "content_fighter__custom_statline",
                "legacy_content_fighter",
                "legacy_content_fighter__house",
                "promoted_content_fighter",
                "promoted_content_fighter__house",
                "capture_info",
                "capture_info__capturing_list",
            )
            .prefetch_related(
                "injuries",
                "counters",
                "roll_results__row__modifiers",
                "roll_results__row__table",
                *skill_prefetches,
                *rule_prefetches,
                "disabled_default_assignments",
                "advancements",
                # `content_stat__stat` because reading an override's field name
                # walks ContentStatlineTypeStat -> ContentStat; without it every
                # override row costs two extra queries on the non-annotated path.
                Prefetch(
                    "stat_overrides",
                    queryset=ListFighterStatOverride.objects.select_related(
                        "content_stat__stat"
                    ),
                ),
                Prefetch(
                    "listfighterequipmentassignment_set__content_equipment__contentweaponprofile_set",
                    queryset=ContentWeaponProfile.objects.all_content(),
                ),
                Prefetch(
                    "listfighterequipmentassignment_set__weapon_profiles_field",
                    queryset=ContentWeaponProfile.objects.all_content(),
                ),
                # Use all_content() so pack-scoped accessories are visible
                # through this prefetch — the default M2M manager would
                # exclude them, hiding them on display surfaces.
                Prefetch(
                    "listfighterequipmentassignment_set__weapon_accessories_field",
                    queryset=ContentWeaponAccessory.objects.all_content().prefetch_related(
                        "modifiers"
                    ),
                ),
                "listfighterequipmentassignment_set__content_equipment__modifiers",
                # Equipment-injury links drive the treated/untreated marker and
                # SUPPRESS handling. all_content() keeps pack-owned links for a
                # subscribed list; see "Archived content pack behaviour" in
                # n23/AGENTS.md.
                Prefetch(
                    "listfighterequipmentassignment_set__content_equipment__injury_links",
                    queryset=ContentEquipmentInjuryLink.objects.all_content(),
                ),
                # all_content() so pack-scoped upgrades survive this prefetch
                # and price in recompute (#1933), matching the accessories
                # prefetch above.
                Prefetch(
                    "listfighterequipmentassignment_set__upgrades_field",
                    queryset=ContentEquipmentUpgrade.objects.all_content().prefetch_related(
                        "modifiers"
                    ),
                ),
                # Cost-pinning (#1826): through rows feed the resolvers' pin
                # maps during cost iteration and recompute.
                "listfighterequipmentassignment_set__profile_rows",
                "listfighterequipmentassignment_set__accessory_rows",
                "listfighterequipmentassignment_set__upgrade_rows",
                "content_fighter__counters",
                "content_fighter__house",
                "content_fighter__house__restricted_equipment_categories",
                "content_fighter__house__restricted_equipment_categories__restricted_to",
                Prefetch(
                    "content_fighter__default_assignments__equipment__contentweaponprofile_set",
                    queryset=ContentWeaponProfile.objects.all_content(),
                ),
                # Default-assignment M2Ms also need all_content() so that
                # pack-scoped weapon profiles / accessories chosen on a
                # ContentFighterDefaultAssignment aren't dropped by the
                # default ContentManager when the fighter is hired.
                Prefetch(
                    "content_fighter__default_assignments__weapon_profiles_field",
                    queryset=ContentWeaponProfile.objects.all_content(),
                ),
                Prefetch(
                    "content_fighter__default_assignments__weapon_accessories_field",
                    queryset=ContentWeaponAccessory.objects.all_content().prefetch_related(
                        "modifiers"
                    ),
                ),
                # Default-assignment equipment can carry injury links too, so
                # a fighter template that grants a bionic doesn't drop to an
                # N+1 when the card resolves treatments.
                Prefetch(
                    "content_fighter__default_assignments__equipment__injury_links",
                    queryset=ContentEquipmentInjuryLink.objects.all_content(),
                ),
                # Prefetch equipment list items for cost override lookups
                "content_fighter__contentfighterequipmentlistitem_set",
                "legacy_content_fighter__contentfighterequipmentlistitem_set",
                "promoted_content_fighter__contentfighterequipmentlistitem_set",
                "source_assignment",
                "source_assignment__list_fighter",
                # Equipment sets (#1853): the fighter's cards and each card's
                # included assignments — feeds the set switcher and the active
                # set's display/selected-rating filtering with no per-fighter
                # queries. active_equipment_set is resolved by id against this
                # collection, so no select_related is needed.
                "equipment_sets",
                "equipment_sets__assignments",
                *list_prefetch,
            )
            .annotate(
                prefetched=Value(True),
                _pack_prefetched=Value(packs is not None),
                annotated_category_terms=Subquery(
                    ListFighter.objects.get_queryset().sq_category_terms()
                ),
                annotated_house_cost_override=Subquery(
                    ListFighter.objects.get_queryset().sq_house_cost_override()
                ),
                annotated_advancement_total_cost=Coalesce(
                    Subquery(self.sq_advancement_cost_sum()),
                    Value(0),
                ),
                annotated_roll_result_total_cost=Coalesce(
                    Subquery(self.sq_roll_result_cost_sum()),
                    Value(0),
                ),
                annotated_content_fighter_statline=self.sq_content_fighter_statline(),
                annotated_stat_overrides=self.sq_stat_overrides(),
            )
        )

    def sq_category_terms(self):
        """
        Subquery to get category terms for this fighter.
        This is used to annotate the main queryset with category terms.
        """
        return (
            ContentFighterCategoryTerms.objects.filter(
                categories__contains=OuterRef("content_fighter__category")
            )
            .annotate(
                obj=JSONObject(
                    singular=F("singular"),
                    proximal_demonstrative=F("proximal_demonstrative"),
                    injury_singular=F("injury_singular"),
                    injury_plural=F("injury_plural"),
                    recovery_singular=F("recovery_singular"),
                )
            )
            .values("obj")[:1]
        )

    def sq_house_cost_override(self):
        return (
            ContentFighterHouseOverride.objects.filter(
                fighter_id=OuterRef("content_fighter_id"),
                house=OuterRef("list__content_house"),
                cost__isnull=False,
            )
            .annotate(obj=JSONObject(cost=F("cost")))
            .values("obj")[:1]
        )

    def sq_advancement_cost_sum(self):
        """
        Subquery to sum non-archived advancement cost increases.
        This avoids JOIN duplication issues with direct Sum annotations.
        """
        from n23.core.models.list.advancement import ListFighterAdvancement

        return (
            ListFighterAdvancement.objects.filter(
                fighter_id=OuterRef("pk"),
                archived=False,
            )
            .values("fighter_id")
            .annotate(total=models.Sum("cost_increase"))
            .values("total")[:1]
        )

    def sq_roll_result_cost_sum(self):
        """
        Subquery to sum non-archived roll-result rating increases.
        This avoids JOIN duplication issues with direct Sum annotations.
        """
        from n23.core.models.list.roll_result import ListFighterRollResult

        return (
            ListFighterRollResult.objects.filter(
                fighter_id=OuterRef("pk"),
                archived=False,
            )
            .values("fighter_id")
            .annotate(total=models.Sum("rating_increase"))
            .values("total")[:1]
        )

    def sq_content_fighter_statline(self):
        """
        Subquery to get custom statline stats as JSON array.
        This avoids JOIN duplication issues with direct ArrayAgg annotations.
        """
        return Subquery(
            ContentStatline.objects.filter(
                content_fighter_id=OuterRef("content_fighter_id")
            )
            .annotate(
                stats_array=ArrayAgg(
                    JSONObject(
                        field_name=F("stats__statline_type_stat__stat__field_name"),
                        name=F("stats__statline_type_stat__stat__short_name"),
                        value=F("stats__value"),
                        highlight=F("stats__statline_type_stat__is_highlighted"),
                        first_of_group=F(
                            "stats__statline_type_stat__is_first_of_group"
                        ),
                    ),
                    order_by=F("stats__statline_type_stat__position").asc(),
                )
            )
            .values("stats_array")[:1]
        )

    def sq_stat_overrides(self):
        """
        Subquery to get stat overrides as JSON array.
        This avoids JOIN duplication issues with direct ArrayAgg annotations.
        """
        from n23.core.models.list.campaign_state import ListFighterStatOverride

        return Subquery(
            ListFighterStatOverride.objects.filter(
                list_fighter_id=OuterRef("pk"), archived=False
            )
            .values("list_fighter_id")
            .annotate(
                overrides_array=ArrayAgg(
                    JSONObject(
                        field_name=F("content_stat__stat__field_name"),
                        value=F("value"),
                    ),
                    distinct=True,
                )
            )
            .values("overrides_array")[:1]
        )


class _PrefetchedRow(Protocol):
    """One prefetched related instance. Callers read ``archived`` off the cache."""

    archived: bool


# The special rule that unlocks equipment sets (Tools of the Trade, #1853).
# Matched by exact name, echoing the rulebook.
TOOLS_OF_THE_TRADE_RULE_NAME = "Tools of the Trade"


def _stat_mod_context() -> ModContext:
    return ModContext(
        all_stats={s["field_name"]: s for s in ContentStat.objects.all().values()}
    )


class FighterCardData:
    """Reference data shared by the cards in one roster render."""

    def __init__(self, fighters: list[ListFighter]):
        self.profile_ids = {
            profile.pk
            for fighter in fighters
            for profile in fighter.equipment_list_fighters
        }

    @cached_property
    def mod_context(self) -> ModContext:
        return _stat_mod_context()

    @cached_property
    def restrictions(self):
        by_category = defaultdict(set)
        for (
            equipment_category,
            fighter_category,
        ) in ContentEquipmentCategoryFighterRestriction.objects.values_list(
            "equipment_category_id", "fighter_category"
        ):
            by_category[fighter_category].add(equipment_category)
        return by_category

    @cached_property
    def all_restricted_ids(self):
        return set().union(*self.restrictions.values())

    def restricted_ids_for(self, fighter: ListFighter):
        if fighter.is_stash:
            return self.all_restricted_ids
        return self.restrictions[fighter.content_fighter_cached.category]

    @cached_property
    def restricted_categories(self):
        return list(
            ContentEquipmentCategory.objects.filter(pk__in=self.all_restricted_ids)
        )

    @cached_property
    def equipment_categories(self):
        by_profile = defaultdict(set)
        for profile, category in (
            ContentFighterEquipmentListItem.objects.filter(
                fighter_id__in=self.profile_ids
            )
            .order_by()
            .values_list("fighter_id", "equipment__category_id")
            .distinct()
        ):
            by_profile[profile].add(category)
        return by_profile

    @cached_property
    def limits(self):
        return {
            (limit.fighter_id, limit.equipment_category_id): limit
            for limit in ContentFighterEquipmentCategoryLimit.objects.filter(
                fighter_id__in=self.profile_ids
            ).order_by()
        }


class ListFighter(AppBase):
    """A Fighter is a member of a List."""

    card_data: FighterCardData | None = None

    equipment_sets: RelatedManager[ListFighterEquipmentSet]
    # Default reverse name of ListFighterEquipmentAssignment.list_fighter.
    listfighterequipmentassignment_set: RelatedManager[ListFighterEquipmentAssignment]
    advancements: RelatedManager[ListFighterAdvancement]
    roll_results: RelatedManager[ListFighterRollResult]
    injuries: RelatedManager[ListFighterInjury]
    counters: RelatedManager[ListFighterCounter]
    stat_overrides: RelatedManager[ListFighterStatOverride]
    psyker_powers: RelatedManager[ListFighterPsykerPowerAssignment]
    # Reverse name of ListFighterEquipmentAssignment.child_fighter.
    source_assignment: RelatedManager[ListFighterEquipmentAssignment]
    capture_info: CapturedFighter
    # Django fills this when prefetch_related runs. Keys are relation names.
    _prefetched_objects_cache: dict[str, pylist[_PrefetchedRow]]

    help_text = "A ListFighter is a member of a List, linked to a Content Fighter archetype to give base stats and equipment."
    name = models.CharField(
        max_length=255, validators=[validators.MinLengthValidator(1)]
    )
    content_fighter = models.ForeignKey(
        ContentFighter, on_delete=models.CASCADE, null=False, blank=False, db_index=True
    )
    legacy_content_fighter = models.ForeignKey(
        ContentFighter,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        db_index=True,
        related_name="list_fighter_legacy",
        help_text="This supports a ListFighter having a Content Fighter legacy which provides access to (and costs from) the legacy fighter's equipment list.",
    )

    # Type-change promotion pointer (#1467). ACCESS-ONLY per the rules ("count as [type]
    # for the purposes of determining which equipment and skill sets they can access;
    # their existing characteristics do not change"): consulted for equipment lists,
    # skill-set access, and special rules — NEVER for statline or base cost, which always
    # read from content_fighter. PROTECT (unlike the base FK's CASCADE): deleting a
    # Champion content row must not delete every fighter promoted into it. Written only
    # by the promotion advancement flow — never a user-editable form field.
    promoted_content_fighter = models.ForeignKey(
        ContentFighter,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_index=True,
        related_name="list_fighter_promoted",
        help_text="The fighter type this fighter counts as (for equipment, skill and special-rule access) after a type-change promotion.",
    )
    list = models.ForeignKey(
        List, on_delete=models.CASCADE, null=False, blank=False, db_index=True
    )
    category_override = models.CharField(
        max_length=255,
        choices=[(c, c.label) for c in ALLOWED_CATEGORY_OVERRIDES],
        blank=True,
        null=True,
        validators=[validate_category_override],
        help_text="Override the fighter's category without changing their type. Limited to Leader, Champion, Ganger, Juve, Prospect, and Specialist.",
    )

    # Stat overrides live in ListFighterStatOverride, one row per overridden
    # stat. The 12 `<stat>_override` columns that used to hold them were
    # emptied by #1861 Track C2 and dropped by Track C4.

    # Cost

    cost_override = models.IntegerField(
        null=True,
        blank=True,
        help_text="If set, this will be base cost of this fighter.",
    )

    rating_current = models.IntegerField(
        default=0,
        help_text="Cached total rating of this fighter (base + equipment + advancements). Can be negative if equipment has negative cost.",
    )

    dirty = models.BooleanField(
        default=True,
        db_index=True,
        help_text="True if cached values may be stale",
    )

    # Assigments

    equipment = models.ManyToManyField(
        ContentEquipment,
        through="ListFighterEquipmentAssignment",
        blank=True,
        through_fields=("list_fighter", "content_equipment"),
    )

    disabled_default_assignments = models.ManyToManyField(
        ContentFighterDefaultAssignment, blank=True
    )
    disabled_pskyer_default_powers = models.ManyToManyField(
        ContentFighterPsykerPowerDefaultAssignment, blank=True
    )

    skills = models.ManyToManyField(ContentSkill, blank=True)

    # Skill overrides
    disabled_skills = models.ManyToManyField(
        "content.ContentSkill",
        blank=True,
        related_name="disabled_for_fighters",
        help_text="Default skills from the ContentFighter that have been disabled for this fighter.",
    )

    # Rule overrides
    disabled_rules = models.ManyToManyField(
        "content.ContentRule",
        blank=True,
        related_name="disabled_by_fighters",
        help_text="Default rules from the ContentFighter that have been disabled for this fighter.",
    )
    custom_rules = models.ManyToManyField(
        "content.ContentRule",
        blank=True,
        related_name="custom_for_fighters",
        help_text="Custom rules added to this fighter beyond their default rules.",
    )

    # Equipment sets (Tools of the Trade, #1853). NULL means the implicit
    # "Default" card, which shows every item the fighter owns. Selecting a set
    # is display-only: it never changes the fighter's canonical cost/rating.
    active_equipment_set = models.ForeignKey(
        "ListFighterEquipmentSet",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        help_text=(
            "The fighter's currently-selected equipment set (card). "
            "NULL shows all equipment (the Default card)."
        ),
    )

    # Other

    narrative = models.TextField(
        "about",
        blank=True,
        help_text="Narrative description of the Fighter: their history and how to play them.",
    )

    # Fighter image/portrait
    image = models.ImageField(
        upload_to="fighter-images/",
        blank=True,
        null=True,
        help_text="Fighter portrait or image (appears in Info section)",
    )

    # Save roll field
    save_roll = models.CharField(
        max_length=10,
        blank=True,
        help_text="Fighter's typical save roll (e.g. '5+' or '4+ inv')",
    )

    # Notes (public, shown on Notes page)
    notes = models.TextField(
        blank=True,
        help_text="Notes about the fighter",
    )

    # Private notes (only visible to list owner)
    private_notes = models.TextField(
        blank=True,
        help_text="Private notes about the fighter (only visible to you)",
    )

    # Injury state choices
    ACTIVE = "active"
    RECOVERY = "recovery"
    CONVALESCENCE = "convalescence"
    DEAD = "dead"
    IN_REPAIR = "in_repair"

    INJURY_STATE_CHOICES = [
        (ACTIVE, "Active"),
        (RECOVERY, "Recovery"),
        (CONVALESCENCE, "Convalescence"),
        (DEAD, "Dead"),
        (IN_REPAIR, "In Repair"),
    ]

    injury_state = models.CharField(
        max_length=20,
        choices=INJURY_STATE_CHOICES,
        default=ACTIVE,
        help_text="The current injury state of the fighter in campaign mode.",
    )

    # Experience tracking
    xp_current = models.PositiveIntegerField(
        default=0,
        help_text="Current XP available to spend",
    )
    xp_total = models.PositiveIntegerField(
        default=0,
        help_text="Total XP ever earned",
    )

    history = HistoricalRecords()

    @cached_property
    def content_fighter_cached(self):
        return self.content_fighter

    @cached_property
    def legacy_content_fighter_cached(self):
        return self.legacy_content_fighter

    @cached_property
    def can_take_legacy(self):
        return self.content_fighter.can_take_legacy

    @cached_property
    def access_content_fighter(self):
        """The type this fighter counts as for ACCESS purposes (skills, special rules).

        A type-change promotion makes the fighter count as the promoted type for
        determining skill-set access and special rules; statline and base cost always
        stay with ``content_fighter`` (the rules: "their existing characteristics do
        not change").
        """
        return self.promoted_content_fighter or self.content_fighter

    @cached_property
    def equipment_list_fighter(self):
        return (
            self.legacy_content_fighter
            or self.promoted_content_fighter
            or self.content_fighter
        )

    @cached_property
    def equipment_list_fighters(self):
        """
        Return a list of fighters whose equipment lists should be considered.
        Legacy and promoted types combine with the base fighter's list; on cost
        tie-breaks the precedence is legacy > promoted > base (see
        preferred_equipment_list_override).
        """
        return [
            f
            for f in (
                self.legacy_content_fighter,
                self.promoted_content_fighter,
                self.content_fighter,
            )
            if f
        ]

    @cached_property
    def equipment_list_items_lookup(self) -> dict | None:
        """
        Return a lookup dict for equipment list cost overrides.

        Performance optimization: builds an index from prefetched equipment list
        items to avoid individual DB queries in _equipment_cost_with_override().

        Returns:
            dict mapping (equipment_id, weapon_profile_id) -> ContentFighterEquipmentListItem
            If multiple items match (legacy + base), returns the legacy one.
            Returns None if data was not prefetched (caller should use DB query).
        """
        # Check if the equipment list items were prefetched
        content_fighter = self.content_fighter
        has_prefetch = (
            hasattr(content_fighter, "_prefetched_objects_cache")
            and "contentfighterequipmentlistitem_set"
            in content_fighter._prefetched_objects_cache
        )
        if not has_prefetch:
            return None

        lookup = {}

        # Process base fighter's equipment list (add first)
        items = content_fighter.contentfighterequipmentlistitem_set.all()
        for item in items:
            key = (item.equipment_id, item.weapon_profile_id)
            lookup[key] = item

        # Process promoted type's equipment list (overrides base; loses to legacy).
        # If the promoted fighter's items weren't prefetched, bail to the DB path so
        # the fast path can't silently miss the promoted list.
        if self.promoted_content_fighter:
            promoted_has_prefetch = (
                hasattr(self.promoted_content_fighter, "_prefetched_objects_cache")
                and "contentfighterequipmentlistitem_set"
                in self.promoted_content_fighter._prefetched_objects_cache
            )
            if not promoted_has_prefetch:
                return None
            items = (
                self.promoted_content_fighter.contentfighterequipmentlistitem_set.all()
            )
            for item in items:
                key = (item.equipment_id, item.weapon_profile_id)
                # Promoted overrides base
                lookup[key] = item

        # Process legacy fighter's equipment list (overrides base and promoted)
        if self.legacy_content_fighter:
            legacy_has_prefetch = (
                hasattr(self.legacy_content_fighter, "_prefetched_objects_cache")
                and "contentfighterequipmentlistitem_set"
                in self.legacy_content_fighter._prefetched_objects_cache
            )
            if legacy_has_prefetch:
                items = self.legacy_content_fighter.contentfighterequipmentlistitem_set.all()
                for item in items:
                    key = (item.equipment_id, item.weapon_profile_id)
                    # Legacy overrides base
                    lookup[key] = item

        return lookup

    @cached_property
    def is_stash(self):
        """
        Returns True if this fighter is a stash fighter.
        """
        return self.content_fighter_cached.is_stash

    @cached_property
    def is_vehicle(self):
        """
        Returns True if this fighter is a vehicle.
        """
        return self.content_fighter_cached.is_vehicle

    @cached_property
    @traced("listfighter_category_terms")
    def _category_terms(self):
        present, raw = read_annotation(self, "annotated_category_terms")
        if not present:
            return ContentFighterCategoryTerms.objects.filter(
                categories__contains=self.content_fighter_cached.category
            ).first()
        if not isinstance(raw, dict):
            return None
        return ContentFighterCategoryTerms(**raw)

    @cached_property
    def proximal_demonstrative(self) -> str:
        """
        Returns a user-friendly proximal demonstrative for this fighter (e.g., "this" or "that").
        For backward compatibility, calls term_proximal_demonstrative.
        """
        return self.term_proximal_demonstrative

    @cached_property
    def term_singular(self) -> str:
        """
        Returns the singular term for this fighter, using custom terms if available.
        """
        if self._category_terms:
            return self._category_terms.singular

        # Default to "fighter" if no custom term is found
        return "Fighter"

    @cached_property
    def term_proximal_demonstrative(self) -> str:
        """
        Returns the proximal demonstrative for this fighter, using custom terms if available.
        """
        # Import here to avoid circular imports

        # Check if this fighter's category has custom terms
        if self._category_terms:
            return self._category_terms.proximal_demonstrative

        # Fall back to default logic
        if self.is_stash:
            return "The stash"

        if self.is_vehicle:
            return "The vehicle"

        return "This fighter"

    @cached_property
    def term_injury_singular(self) -> str:
        """
        Returns the singular form of injury for this fighter, using custom terms if available.
        """
        # Import here to avoid circular imports

        # Check if this fighter's category has custom terms
        if self._category_terms:
            return self._category_terms.injury_singular

        # Default
        return "Injury"

    @cached_property
    def term_injury_plural(self) -> str:
        """
        Returns the plural form of injury for this fighter, using custom terms if available.
        """
        # Import here to avoid circular imports

        # Check if this fighter's category has custom terms
        if self._category_terms:
            return self._category_terms.injury_plural

        # Default
        return "Injuries"

    @cached_property
    def term_recovery_singular(self) -> str:
        """
        Returns the singular form of recovery for this fighter, using custom terms if available.
        """
        # Check if this fighter's category has custom terms
        if self._category_terms:
            return self._category_terms.recovery_singular

        # Default
        return "Recovery"

    def get_category(self):
        """
        Returns the effective category for this fighter, using override if set.
        """
        if self.category_override:
            return self.category_override
        return self.content_fighter_cached.category

    def get_category_label(self):
        """
        Returns the label for the effective category.
        """
        category = self.get_category()
        return FighterCategoryChoices[category].label

    @cached_property
    @traced("listfighter_fully_qualified_name")
    def fully_qualified_name(self) -> str:
        """
        Returns the fully qualified name of the fighter, including type and category.
        """
        if self.is_stash:
            return "Stash"

        # Use overridden category if set
        cf = self.content_fighter_cached
        if self.category_override:
            # Format with overridden category
            category_label = FighterCategoryChoices[self.category_override].label
            return f"{self.name} - {cf.type} ({category_label})"
        else:
            # Use normal content fighter name
            return f"{self.name} - {cf.name()}"

    @admin.display(description="Total Cost with Equipment")
    @traced("listfighter_cost_int")
    def cost_int(self):
        # Captured or sold fighters contribute 0 to gang total cost
        if self.should_have_zero_cost:
            return 0

        # Include advancement cost increases (excluding archived)
        advancement_cost = (
            self.advancements.filter(archived=False).aggregate(
                total=models.Sum("cost_increase")
            )["total"]
            or 0
        )
        # Include roll-result rating increases (excluding archived)
        roll_result_cost = (
            self.roll_results.filter(archived=False).aggregate(
                total=models.Sum("rating_increase")
            )["total"]
            or 0
        )
        return (
            self._base_cost_int
            + advancement_cost
            + roll_result_cost
            + sum([e.cost_int() for e in self.assignments()])
        )

    @cached_property
    @traced("listfighter_cost_int_cached")
    def cost_int_cached(self):
        # Captured or sold fighters contribute 0 to gang total cost
        if self.should_have_zero_cost:
            return 0

        return (
            self._base_cost_int
            + self._advancement_cost_int
            + self._roll_result_cost_int
            + sum([e.cost_int() for e in self.assignments_cached])
        )

    @cached_property
    @traced("listfighter_base_cost_int")
    def _base_cost_int(self):
        # Captured or sold fighters contribute 0 to gang total cost
        if self.should_have_zero_cost:
            return 0

        # Our cost can be overridden by the user...
        if self.cost_override is not None:
            return self.cost_override

        # Or if it's linked to a parent via an assignment...
        if self.is_child_fighter:
            return 0

        return self._base_cost_before_override()

    @traced("listfighter_base_cost_before_override")
    def _base_cost_before_override(self):
        # Or by the house...
        # Is this an override? Yes, but not set on the fighter itself.
        present, raw = read_annotation(self, "annotated_house_cost_override")
        if not present:
            raw = (
                ContentFighterHouseOverride.objects.filter(
                    fighter=self.content_fighter_cached,
                    house=self.list.content_house,
                    cost__isnull=False,
                )
                .values("cost")
                .first()
            )
        if isinstance(raw, dict):
            cost = raw.get("cost")
            if isinstance(cost, int):
                return cost

        # But if neither of those are set, we just use the base cost from the content fighter
        return self.content_fighter_cached.cost_int()

    def base_cost_display(self):
        return format_cost_display(self._base_cost_int)

    def base_cost_before_override_display(self):
        return format_cost_display(self._base_cost_before_override())

    @cached_property
    @traced("listfighter_advancement_cost_int")
    def _advancement_cost_int(self):
        # Dead, captured, or sold fighters contribute 0 to gang total cost
        if self.should_have_zero_cost:
            return 0

        present, raw = read_annotation(self, "annotated_advancement_total_cost")
        if present and isinstance(raw, int):
            return raw

        total = self.advancements.filter(archived=False).aggregate(
            total=models.Sum("cost_increase")
        )["total"]
        return total if isinstance(total, int) else 0

    @cached_property
    def advancement_cost_display(self):
        return format_cost_display(self._advancement_cost_int)

    @cached_property
    @traced("listfighter_roll_result_cost_int")
    def _roll_result_cost_int(self):
        # Dead, captured, or sold fighters contribute 0 to gang total cost
        if self.should_have_zero_cost:
            return 0

        present, raw = read_annotation(self, "annotated_roll_result_total_cost")
        if present and isinstance(raw, int):
            return raw

        total = self.roll_results.filter(archived=False).aggregate(
            total=models.Sum("rating_increase")
        )["total"]
        return total if isinstance(total, int) else 0

    @admin.display(description="Total Cost Display")
    @traced("listfighter_cost_display")
    def cost_display(self):
        """Display the fighter's total cost.

        Clean fighters read the cached rating; dirty ones fall back to a live
        per-request compute so a card never shows a number known to be stale.
        """
        facts = self.facts()
        if facts is not None:
            return format_cost_display(facts.rating)
        return format_cost_display(self.cost_int_cached)

    def facts(self) -> FighterFacts | None:
        """
        Return cached facts about this fighter.

        Fast O(1) read from rating_current field.
        Returns None if dirty=True.
        """
        if self.dirty:
            return None

        return FighterFacts(rating=self.rating_current)

    @traced("listfighter_set_dirty")
    def set_dirty(self, save: bool = True) -> None:
        """
        Mark this fighter as dirty and propagate to parent list.

        Args:
            save: If True, immediately saves the dirty flag to the database.
                  Uses QuerySet.update() to bypass signals and avoid thrashing.
        """
        if not self.dirty:
            self.dirty = True
            if save:
                ListFighter.objects.filter(pk=self.pk).update(dirty=True)

        # Propagate to parent list
        self.list.set_dirty(save=save)

    @traced("list_fighter_facts_from_db")
    def facts_from_db(self, update: bool = True) -> FighterFacts:
        """
        Recalculate facts from database with lazy child evaluation.

        Args:
            update: If True, updates rating_current and clears dirty flag.
                    Also passed to child assignments for recursive updates.

        Returns:
            FighterFacts with recalculated rating.

        Uses lazy evaluation: tries assignment.facts() first, only calling
        assignment.facts_from_db(update) if facts() returns None (dirty).
        This minimizes DB writes when equipment subtree is already clean.
        """
        from n23.core.models.list.assignment import ListFighterEquipmentAssignment

        # Captured or sold fighters contribute 0 to gang total cost
        if self.should_have_zero_cost:
            rating = 0
        else:
            # Calculate base cost (content fighter + overrides)
            base_cost = self._base_cost_int

            # Include advancement cost increases (uses annotation if prefetched)
            advancement_cost = self._advancement_cost_int

            # Include roll-result rating increases (uses annotation if prefetched)
            roll_result_cost = self._roll_result_cost_int

            # Calculate equipment cost with lazy evaluation
            # Note: assignments() returns VirtualListFighterEquipmentAssignment wrappers
            equipment_cost = 0
            for virtual_assignment in self.assignments():
                # Check if this is a real assignment (not default equipment)
                real_assignment = virtual_assignment._assignment
                if isinstance(real_assignment, ListFighterEquipmentAssignment):
                    # Try cached facts first
                    assignment_facts = real_assignment.facts()
                    if assignment_facts is None:
                        # Dirty - recalculate and optionally update
                        assignment_facts = real_assignment.facts_from_db(update=update)
                    equipment_cost += assignment_facts.rating
                else:
                    # Default assignments (ContentFighterDefaultAssignment) or None
                    # have cost 0 or use the virtual wrapper's cost_int()
                    equipment_cost += virtual_assignment.cost_int()

            rating = base_cost + advancement_cost + roll_result_cost + equipment_cost

        # Optionally update cache
        if update:
            # Use QuerySet.update() to bypass signals - facts_from_db is already
            # computing correct values with the latest data
            # Note: rating can be negative if equipment has negative cost
            ListFighter.objects.filter(pk=self.pk).update(
                rating_current=rating,
                dirty=False,
            )
            # Update instance to reflect DB changes
            self.rating_current = rating
            self.dirty = False

        return FighterFacts(rating=rating)

    @cached_property
    def is_active(self):
        """
        Returns True if this fighter is active and can participate in battles.
        """
        return self.injury_state == ListFighter.ACTIVE

    @cached_property
    def is_injured(self):
        return self.injury_state in [
            ListFighter.RECOVERY,
            ListFighter.CONVALESCENCE,
            ListFighter.IN_REPAIR,
        ]

    @cached_property
    def is_dead(self):
        return self.injury_state == ListFighter.DEAD

    # Injuries treated by equipment (#1027)
    #
    # A lasting injury is a permanent note on the gang roster, so treating one
    # never deletes the ListFighterInjury row. Which injuries count as treated
    # is derived from the gear the fighter currently holds rather than stored:
    # sell the bionic and the injury goes back to untreated on its own, with no
    # cleanup path to get wrong.

    @cached_property
    def _injury_treatments(self) -> dict[UUID, pylist[InjuryTreatment]]:
        """Map of ``ContentInjury`` id -> the equipment treating it.

        Reads the prefetched assignment/equipment chain, so this costs no
        queries on the list view. A fighter holding two items that treat the
        same injury (a bionic replaced by Cyberteknika in the same location,
        say) lists both.
        """
        treatments: dict[UUID, pylist[InjuryTreatment]] = {}
        for assign in self.assignments_cached:
            equipment = assign.equipment
            if equipment is None:
                continue
            for link in equipment.injury_links.all():
                # CharField stores the choice value as str. Mode is that enum.
                mode = ContentEquipmentInjuryLink.Mode(link.mode)
                treatments.setdefault(link.injury_id, []).append(
                    InjuryTreatment(equipment=equipment, mode=mode)
                )
        return treatments

    @cached_property
    def _suppressed_injury_ids(self) -> set[UUID]:
        """Injuries whose modifiers must stop applying — see ``SUPPRESS``."""
        return {
            injury_id
            for injury_id, treatments in self._injury_treatments.items()
            if any(
                t.mode == ContentEquipmentInjuryLink.Mode.SUPPRESS for t in treatments
            )
        }

    @cached_property
    def injuries_display(self) -> pylist[InjuryDisplay]:
        """This fighter's injuries paired with whatever gear treats them.

        Display surfaces should read this rather than ``injuries.all`` so the
        treated/untreated marker comes from one place, and so templates don't
        have to do the pairing themselves.
        """
        return [
            InjuryDisplay(
                injury=injury,
                treatments=self._injury_treatments.get(injury.injury_id, []),
            )
            for injury in self.injuries.all()
        ]

    # Stats & rules

    @property
    def _mods_with_sources(self) -> pylist[tuple]:
        """``(mod, source)`` pairs, where source names what applied the mod.

        Deliberately NOT a second ``cached_property``. Callers invalidate the
        mod cache with ``del fighter._mods`` — the idiom used throughout the
        test suite — and a separate cache would survive that and go stale.
        The pairs are stashed by ``_mods`` itself, so the two can never diverge.

        Returns the stored list rather than zipping on demand: ``statline``
        asks for the sources of every stat in turn, so a rebuild here would run
        a dozen times per fighter on the gang page.
        """
        self._mods  # noqa: B018 - touched for its side effect: populates _mod_pairs
        return self._mod_pairs

    @cached_property
    @traced("listfighter_mods")
    def _mods(self) -> pylist:
        """Every modification applying to this fighter, in application order.

        Alongside the mods it records what applied each one, in
        ``self._mod_pairs`` — read through ``_mods_with_sources``. The source
        is carried beside the modification rather than set on it: ``ContentMod``
        rows are shared library content and the same instance can be reached
        from several fighters through the prefetch cache, so writing to one
        would leak a label across gangs.

        Sources are what the statline tooltip shows ("Modified by Eye Injury"),
        so they name the thing a player would recognise — the item, the injury —
        rather than the internal model.
        """
        from n23.core.models.list.advancement import AdvancementStatMod

        # Remember: virtual and needs flattening! One label per assignment
        # rather than per mod, so gear with several modifications is resolved
        # once.
        equipment_mods = []
        for assign in self.assignments_cached:
            equipment = assign.equipment
            label = str(equipment.name) if equipment is not None else "Equipment"
            equipment_mods.extend((mod, label) for mod in assign.mods)

        # Add injury mods if in campaign mode
        injury_mods = []
        injuries = pylist(self.injuries.all()) if self.list.is_campaign_mode else []
        # Resolving treatments walks every assignment's equipment, so it is only
        # worth doing for a fighter who actually has an injury to treat — most
        # have none, and an unprefetched caller would otherwise pay a query per
        # item for nothing.
        if injuries:
            suppressed = self._suppressed_injury_ids
            for injury in injuries:
                # An offsetting treatment (a Trading Post bionic) leaves the
                # injury's modifiers in place — the bionic's own +1 is what
                # cancels them. Only a suppressing treatment drops them.
                if injury.injury_id in suppressed:
                    continue
                name = str(injury.injury.name)
                injury_mods.extend((mod, name) for mod in injury.injury.modifiers.all())

        # Add advancement mods for stat advancements using the mod system
        # (not legacy override fields)
        # Note: Use .all() with Python filtering to leverage prefetched data.
        # Using .filter() would bypass the prefetch cache and cause N+1 queries.
        # `uses_mod_system` is load-bearing, not leftover: the handful of
        # advancements predating the mod system already have their improvement
        # baked into a stat override, so letting them through here would apply
        # it twice. See the field on ListFighterAdvancement (#1861).
        advancement_mods = [
            (AdvancementStatMod(adv.stat_increased), "Advancement")
            for adv in self.advancements.all()
            if (
                not adv.archived
                and adv.advancement_type == "stat"
                and adv.stat_increased is not None
                and adv.uses_mod_system
            )
        ]

        # Roll-result mods (e.g. Spyrer Power Boosts). Permanent improvements
        # like advancements, so not gated on campaign mode. Python-filter
        # archived rows to stay on the prefetch cache.
        roll_result_mods = []
        for result in self.roll_results.all():
            if not result.archived:
                label = str(getattr(result.row, "name", "") or "Roll result")
                roll_result_mods.extend(
                    (mod, label) for mod in result.row.modifiers.all()
                )

        # Pack-scoped house-rule mods targeting this fighter's content_fighter
        # (e.g. "fighter X gets +1 toughness as a house rule"). Empty when no
        # packs are subscribed.
        pack_mods = [
            (mod, "House rule") for mod in self.list.pack_mods_for(self.content_fighter)
        ]

        # The fighter's own permanent improvements — advancements and roll
        # results — come first, so that a "set" from equipment still wins. A
        # set discards whatever it is applied to, so with these applied last a
        # fighter whose gear fixes a stat ('your movement is 8 inches') had the
        # improvement stack on top of it instead of being overridden by it.
        # Before advancements moved onto the mod system they were held in the
        # override field, which a set discarded, so this restores that.
        #
        # Injuries and house rules stay after equipment, so they still modify
        # whatever the gear set.
        #
        # Ordering between improve/worsen mods is almost always irrelevant, but
        # not quite: apply() misreads a negative intermediate value as a
        # stat-linked one, so a plain stat driven below zero mid-chain can come
        # out formatted as "+1" rather than "1" depending on order. That is a
        # parser bug rather than something this ordering should work around.
        pairs = (
            advancement_mods
            + roll_result_mods
            + equipment_mods
            + injury_mods
            + pack_mods
        )
        self._mod_pairs = pairs
        return [mod for mod, _ in pairs]

    @traced("listfighter_apply_mods")
    def _apply_mods(
        self,
        stat: str,
        value: str,
        mods: pylist[ContentModFighterStat],
        mod_ctx: ModContext | None = None,
    ):
        current_value = value
        for mod in mods:
            try:
                current_value = mod.apply(current_value, mod_ctx=mod_ctx)
            except (ValueError, TypeError) as e:
                logger.exception(
                    f"Error applying mod {mod} (mode={mod.mode}, value={mod.value}) "
                    f"to {stat}={current_value}: {e}"
                )
        return current_value

    def _base_skill_categories(self, role):
        """
        Base (pre-equipment-mod) primary/secondary skill categories for this fighter.

        For a gang-wide-skills house, the categories come from the gang's ranked
        skill-tree picks combined with the house's rank rules for this fighter's
        rank (``get_category()``); the fighter template's own primary/secondary
        skill trees are ignored. For all other houses, the categories come from
        the fighter template's M2M fields (pack-aware).

        ``role`` is "primary" or "secondary".
        """
        if self.list.content_house_cached.gang_wide_skills:
            slot_map = self.list.gang_skill_slot_map
            slots = self.list.gang_skill_rank_rules.get(
                (self.get_category(), role), set()
            )
            return {slot_map[slot] for slot in slots if slot in slot_map}

        # Default: base categories from the content fighter template — or, after a
        # type-change promotion, the promoted type's template ("count as [type] for
        # determining which ... skill sets they can access").
        # Use with_packs() to include pack skill categories — the default
        # manager on ContentSkillCategory excludes pack content.
        filter_kwarg = "primary_fighters" if role == "primary" else "secondary_fighters"
        packs = self.list.packs.all()
        return set(
            ContentSkillCategory.objects.with_packs(
                packs, include_archived_items=True
            ).filter(**{filter_kwarg: self.access_content_fighter})
        )

    @traced("listfighter_get_primary_skill_categories")
    def get_primary_skill_categories(self):
        """
        Get primary skill categories for this fighter, including equipment modifications.
        """
        from n23.content.models import ContentModSkillTreeAccess

        categories = self._base_skill_categories("primary")

        # Apply equipment modifications
        for mod in self._mods:
            if isinstance(mod, ContentModSkillTreeAccess):
                if mod.mode == "add_primary":
                    categories.add(mod.skill_category)
                elif mod.mode == "remove_primary":
                    categories.discard(mod.skill_category)
                elif mod.mode == "disable":
                    categories.discard(mod.skill_category)

        return categories

    @traced("listfighter_get_secondary_skill_categories")
    def get_secondary_skill_categories(self):
        """
        Get secondary skill categories for this fighter, including equipment modifications.
        """
        from n23.content.models import ContentModSkillTreeAccess

        categories = self._base_skill_categories("secondary")

        # Apply equipment modifications
        for mod in self._mods:
            if isinstance(mod, ContentModSkillTreeAccess):
                if mod.mode == "add_secondary":
                    categories.add(mod.skill_category)
                elif mod.mode == "remove_secondary":
                    categories.discard(mod.skill_category)
                elif mod.mode == "disable":
                    categories.discard(mod.skill_category)

        return categories

    @traced("listfighter_get_available_psyker_disciplines")
    def get_available_psyker_disciplines(self):
        """
        Get available psyker disciplines for this fighter, including equipment modifications.

        Pack-aware: discipline assignments authored in packs the list
        subscribes to are also visible. The reverse-FK
        ``content_fighter.psyker_disciplines.all()`` would otherwise hit the
        default Content manager and exclude pack-authored rows.
        """
        from n23.content.models import ContentModPsykerDisciplineAccess
        from n23.content.models.psyker import (
            ContentFighterPsykerDisciplineAssignment,
        )

        base_assignments = (
            ContentFighterPsykerDisciplineAssignment.objects.with_packs(
                self.list.packs.all(), include_archived_items=True
            )
            .filter(fighter=self.content_fighter)
            .select_related("discipline")
        )
        disciplines = {assignment.discipline for assignment in base_assignments}

        # Apply equipment modifications
        for mod in self._mods:
            if isinstance(mod, ContentModPsykerDisciplineAccess):
                if mod.mode == "add":
                    disciplines.add(mod.discipline)
                elif mod.mode == "remove":
                    disciplines.discard(mod.discipline)

        return disciplines

    @traced("listfighter_statmods")
    def _statmods(self, stat: str):
        """
        Get the stat mods for this fighter.

        Includes both ContentModFighterStat (from equipment/injuries) and
        AdvancementStatMod (from stat advancements using the mod system).
        """
        return [mod for mod, _ in self._statmods_with_sources(stat)]

    def _statmods_with_sources(self, stat: str) -> pylist[tuple]:
        """``_statmods`` with each mod paired with what applied it."""
        from n23.core.models.list.advancement import AdvancementStatMod

        return [
            (mod, source)
            for mod, source in self._mods_with_sources
            if isinstance(mod, (ContentModFighterStat, AdvancementStatMod))
            and mod.stat == stat
        ]

    @cached_property
    def _rulemods(self):
        """
        Get the rule mods for this fighter.
        """
        return [mod for mod in self._mods if isinstance(mod, ContentModFighterRule)]

    @cached_property
    def _skillmods(self):
        """
        Get the skill mods for this fighter.
        """
        return [mod for mod in self._mods if isinstance(mod, ContentModFighterSkill)]

    @cached_property
    @traced("listfighter_statline")
    def statline(self) -> pylist[StatlineDisplay]:
        """
        Get the statline for this fighter.

        The flow is:
        1. Get the statline for the underlying content fighter
        2. Apply any overrides from the list fighter
        3. Apply any mods from the list fighter

        Overrides live in `ListFighterStatOverride`, keyed by stat, and are
        applied by field name to whichever statline the template renders. The
        12 `<stat>_override` columns this used to fall back to were emptied by
        the Track C2 migration and are no longer read (#1861).
        """
        stats = []

        # Get stat overrides for this fighter
        stat_overrides = {}
        # Performance: use the annotated version if it exists
        present, raw_overrides = read_annotation(self, "annotated_stat_overrides")
        if present and isinstance(raw_overrides, list):
            stat_overrides = {}
            for override in raw_overrides:
                if not isinstance(override, dict):
                    continue
                field_name = override.get("field_name")
                if isinstance(field_name, str):
                    stat_overrides[field_name] = override.get("value")
        else:
            # Filtered in Python, not the database: `.all()` reads the prefetch
            # cache, and a `.filter()` here would re-query per fighter. Skipping
            # archived rows matches what the annotated subquery selects, so the
            # two paths cannot disagree about an archived override.
            stat_overrides = {
                override.content_stat.field_name: override.value
                for override in self.stat_overrides.all()
                if not override.archived
            }

        mod_ctx = self.card_data.mod_context if self.card_data else _stat_mod_context()

        for stat in self.content_fighter_statline:
            input_value = stat_overrides.get(stat["field_name"], stat["value"])

            # Apply the mods
            statmods_with_sources = self._statmods_with_sources(stat["field_name"])
            value = self._apply_mods(
                stat["field_name"],
                input_value,
                [mod for mod, _ in statmods_with_sources],
                mod_ctx,
            )

            modded = value != stat["value"]
            # De-duplicated in application order: two mods from the same item
            # name it once.
            sources = []
            for _, source in statmods_with_sources:
                if source and source not in sources:
                    sources.append(source)

            sd = StatlineDisplay(
                name=stat["name"],
                field_name=stat["field_name"],
                classes=stat["classes"],
                highlight=stat["highlight"],
                value=value,
                modded=modded,
                modded_by=", ".join(sources),
            )
            stats.append(sd)

        return stats

    @cached_property
    @traced("listfighter_content_fighter_statline")
    def content_fighter_statline(self) -> pylist[dict]:
        """
        Get the base statline for the content fighter.

        Performance: we try to use the annotated version if it exists, which is added by `get_related_data`.
        """
        present, raw_stats = read_annotation(self, "annotated_content_fighter_statline")
        stats = raw_stats if present and isinstance(raw_stats, list) else None
        if stats is None:
            stats = self.content_fighter_cached.statline()

        rendered = []
        for stat in stats:
            if not isinstance(stat, dict):
                continue
            rendered.append(
                {
                    **stat,
                    "classes": "border-start" if stat.get("first_of_group") else "",
                }
            )
        return rendered

    @property
    def _has_pack_aware_prefetch(self):
        """Check if this fighter was loaded with pack-aware prefetch data.

        When with_related_data(packs=...) is used, the prefetch stores a
        _pack_aware marker on the queryset result. When using default manager
        prefetch (no packs), this marker is absent and we need fallback queries.
        """
        # If the fighter has the annotation from with_related_data(), check
        # whether the prefetch cache was built with pack-aware querysets.
        # The simplest signal: check if list.packs is non-empty but the
        # prefetched rules on content_fighter are from the default manager.
        # We use a flag set during prefetch construction instead.
        return getattr(self, "_pack_prefetched", False)

    @cached_property
    @traced("listfighter_ruleline")
    def ruleline(self):
        """
        Get the ruleline for this fighter.

        Uses prefetched data when available (via pack-aware Prefetch objects
        set up by with_related_data(packs=...)). Falls back to with_packs()
        queries when prefetch data was not pack-aware.
        """
        # Base and promoted rule sets are prefetched (fast path) or queried (fallback).
        if self._has_pack_aware_prefetch:
            # Fast path: read from pack-aware prefetch cache (0 queries)
            base_rules = list(self.content_fighter.rules.all())
            promoted = self.promoted_content_fighter
            promoted_rules = list(promoted.rules.all()) if promoted is not None else []
            disabled_rules_set = set(self.disabled_rules.all())
            custom_rules = list(self.custom_rules.all())
        else:
            # Fallback: explicit pack-scoped queries
            packs = self.list.packs.all()
            rules_qs = ContentRule.objects.with_packs(
                packs, include_archived_items=True
            )
            base_rules = list(rules_qs.filter(contentfighter=self.content_fighter))
            promoted = self.promoted_content_fighter
            promoted_rules = (
                list(rules_qs.filter(contentfighter=promoted))
                if promoted is not None
                else []
            )
            disabled_rules_set = set(rules_qs.filter(disabled_by_fighters=self))
            custom_rules = list(rules_qs.filter(custom_for_fighters=self))

        # A type-change promotion keeps the fighter's own rules (RAW default) EXCEPT any
        # flagged shed_on_promotion — the promotion-scaffolding rules like Gang Fighter
        # (Juve), the Promotion rule itself, and Fast Learner — then adds all the
        # promoted type's rules on top. Non-promoted fighters just use their own rules.
        if self.promoted_content_fighter_id is not None:
            rules = [r for r in base_rules if not r.shed_on_promotion]
            for rule in promoted_rules:
                if rule not in rules:
                    rules.append(rule)
        else:
            rules = base_rules

        equipment_modded = set()
        user_modded = set()
        rules = [r for r in rules if r not in disabled_rules_set]

        # Apply modifications from equipment/items
        for mod in self._rulemods:
            if mod.mode == "add" and mod.rule not in rules:
                rules.append(mod.rule)
                equipment_modded.add(mod.rule)
            elif mod.mode == "remove" and mod.rule in rules:
                rules.remove(mod.rule)

        # Add custom rules
        for custom_rule in custom_rules:
            if custom_rule not in rules:
                rules.append(custom_rule)
                user_modded.add(custom_rule)

        def _make_display(rule):
            if rule in equipment_modded:
                return RulelineDisplay(
                    rule.name,
                    modded=True,
                    source=RulelineDisplay.SOURCE_EQUIPMENT,
                )
            elif rule in user_modded:
                return RulelineDisplay(
                    rule.name,
                    modded=True,
                    source=RulelineDisplay.SOURCE_USER,
                )
            return RulelineDisplay(rule.name)

        return [_make_display(rule) for rule in rules]

    # Assignments

    @traced("listfighter_assign")
    def assign(
        self,
        equipment,
        weapon_profiles: pylist[ContentWeaponProfile] | None = None,
        weapon_accessories: pylist[ContentWeaponAccessory] | None = None,
        from_default_assignment: ContentFighterDefaultAssignment | None = None,
        cost_override: int | None = None,
    ) -> ListFighterEquipmentAssignment:
        """
        Assign equipment to the fighter, optionally with weapon profiles and accessories.

        The typical way things are assigned does not use this method:
        - We create a "virtual" assignment with main and profile fields
        - The data from the virtual assignment is POSTed back each time equipment is added
        - This allows us to create an instance of ListFighterEquipmentAssignment with the correct
            weapon profiles and accessories each time equipment is added.
        """
        from n23.core.models.list.assignment import ListFighterEquipmentAssignment

        # We create the assignment directly because Django does not use the through_defaults
        # if you .add() equipment that is already in the list, which prevents us from
        # assigning the same equipment multiple times, once with a weapon profile and once without.
        assign = ListFighterEquipmentAssignment(
            list_fighter=self, content_equipment=equipment
        )
        assign.save()

        if weapon_profiles:
            for profile in weapon_profiles:
                assign.assign_profile(profile)

        if weapon_accessories:
            for accessory in weapon_accessories:
                assign.weapon_accessories_field.add(accessory)

        if from_default_assignment:
            assign.from_default_assignment = from_default_assignment

        if cost_override is not None:
            assign.cost_override = cost_override

        assign.save()

        # Acquisition writes the receipt (#1826 Phase 7). Lazy import: the
        # pinning module imports this models package.
        from n23.core.cost.pinning import pin_assignment

        pin_assignment(assign)
        return assign

    @traced("listfighter_direct_assignments")
    def _direct_assignments(
        self,
    ) -> models.QuerySet[ListFighterEquipmentAssignment]:
        return self.listfighterequipmentassignment_set.all()

    @cached_property
    @traced("listfighter_default_assignments")
    def _default_assignments(self):
        # Performance: this is done in Python because when we prefetch these, these queries are
        # already optimized and won't hit the database again.
        return [
            a
            for a in self.content_fighter_cached.default_assignments.all()
            if a not in self.disabled_default_assignments.all()
        ]

    @traced("listfighter_assignments")
    def assignments(self) -> pylist[VirtualListFighterEquipmentAssignment]:
        from n23.core.models.list.virtual import (
            VirtualListFighterEquipmentAssignment,
        )

        return [
            VirtualListFighterEquipmentAssignment.from_assignment(a)
            for a in self._direct_assignments()
        ] + [
            VirtualListFighterEquipmentAssignment.from_default_assignment(a, self)
            for a in self._default_assignments
        ]

    @cached_property
    def assignments_cached(self) -> pylist[VirtualListFighterEquipmentAssignment]:
        return self.assignments()

    # --- Equipment sets (Tools of the Trade, #1853) --------------------------
    #
    # An equipment set selects a subset of the fighter's *direct* assignments to
    # display. It is display-only: ``assignments()`` / ``assignments_cached`` /
    # ``cost_int()`` / ``facts_from_db()`` all keep operating on the full kit, so
    # the canonical cost that feeds credits, audit and cost-pins is untouched.
    # Only the display helpers (weapons/wargear/gearlines) and the display-only
    # ``selected_cost_int`` read the filtered list below.

    @cached_property
    def _equipment_sets_cached(self) -> pylist[ListFighterEquipmentSet]:
        """All of this fighter's equipment sets (prefetched on the hot path)."""
        return list(self.equipment_sets.all())

    @cached_property
    def active_equipment_set_resolved(self):
        """The currently-active :class:`ListFighterEquipmentSet`, or None.

        None means the implicit "Default" card (show every item). Resolves the
        ``active_equipment_set`` FK against the prefetched set collection so the
        list view doesn't issue a query per fighter. A per-request URL override
        works by assigning ``active_equipment_set`` on the in-memory instance
        before rendering.
        """
        if self.active_equipment_set_id is None:
            return None
        for s in self._equipment_sets_cached:
            if s.id == self.active_equipment_set_id:
                return s
        # FK points outside the prefetched collection (e.g. instance fetched
        # without with_related_data()); fall back to a direct dereference.
        return self.active_equipment_set

    @cached_property
    def displayed_assignment_ids(self):
        """IDs of the direct assignments visible under the active set.

        Returns None for the Default card, meaning "show everything".
        """
        active = self.active_equipment_set_resolved
        if active is None:
            return None
        return {a.id for a in active.assignments.all()}

    def _assignment_in_active_set(self, virtual_assignment) -> bool:
        """Whether a virtual assignment is shown under the active set.

        Default (innate template) kit is always shown; only the fighter's own
        direct assignments are toggled by a set. Direct assignments are shown
        when the Default card is active or when they belong to the active set.
        """
        ids = self.displayed_assignment_ids
        if ids is None:
            return True
        if virtual_assignment.kind() != "assigned":
            return True
        return virtual_assignment.id in ids

    @cached_property
    def displayed_assignments_cached(
        self,
    ) -> pylist[VirtualListFighterEquipmentAssignment]:
        """``assignments_cached`` filtered to the active set (for display)."""
        if self.displayed_assignment_ids is None:
            return self.assignments_cached
        return [a for a in self.assignments_cached if self._assignment_in_active_set(a)]

    @cached_property
    def selected_cost_int(self):
        """Display-only cost of the fighter under the active set.

        Equal to ``cost_int_cached`` for the Default card. This value is never
        persisted and never feeds credits/audit — it exists purely for the
        "Selected X (max Y)" rating display.
        """
        if self.should_have_zero_cost:
            return 0
        if self.displayed_assignment_ids is None:
            return self.cost_int_cached
        return (
            self._base_cost_int
            + self._advancement_cost_int
            + sum(e.cost_int() for e in self.displayed_assignments_cached)
        )

    def cost_int_for_equipment_set(self, equipment_set) -> int:
        """Fighter cost scoped to a given equipment set (``None`` = full kit).

        Like :attr:`selected_cost_int` but for an *arbitrary* set rather than
        the fighter's persisted active one — used for crew rating (#1346), where
        a member brings a specific battle loadout. Virtual: never persisted,
        never feeds credits/audit. Only the fighter's own direct ("assigned")
        equipment is toggled by a set; innate/default kit always counts, as do
        base/advancement/roll-result costs (a set scopes equipment, not the
        fighter's own costs) — so a set covering everything equals ``None``.
        """
        if self.should_have_zero_cost:
            return 0
        if equipment_set is None:
            return self.cost_int_cached
        shown_ids = {a.id for a in equipment_set.assignments.all()}
        shown = [
            a
            for a in self.assignments_cached
            if a.kind() != "assigned" or a.id in shown_ids
        ]
        return (
            self._base_cost_int
            + self._advancement_cost_int
            + self._roll_result_cost_int
            + sum(e.cost_int() for e in shown)
        )

    @cached_property
    def has_reduced_equipment_selection(self) -> bool:
        """True when the active set hides some costed equipment.

        Used to decide whether to show the "Selected X (max Y)" split or a
        single cost number.
        """
        if self.displayed_assignment_ids is None:
            return False
        return self.selected_cost_int != self.cost_int_cached

    def selected_cost_display(self):
        return format_cost_display(self.selected_cost_int)

    def max_cost_display(self):
        """Full-kit cost on the same live basis as selected_cost_int.

        Used as the "(max)" figure in the selected/max badge so it matches the
        basis ``has_reduced_equipment_selection`` compares against, rather than
        the cached ``rating_current`` that ``cost_display`` may read. See #1853.
        """
        return format_cost_display(self.cost_int_cached)

    @cached_property
    def active_equipment_set_name(self) -> str:
        """Human label for the active card ("Default" or the set's name)."""
        active = self.active_equipment_set_resolved
        return active.name if active is not None else "Default"

    @cached_property
    @traced("listfighter_has_tools_of_the_trade")
    def has_tools_of_the_trade(self) -> bool:
        """Whether this fighter has the "Tools of the Trade" rule.

        Equipment-set management is only surfaced for fighters with this rule
        (matched by exact name, echoing the rulebook — see #1853).
        """
        return any(r.value == TOOLS_OF_THE_TRADE_RULE_NAME for r in self.ruleline)

    @cached_property
    def is_child_fighter(self: ListFighter) -> bool:
        """
        Check if this fighter is a child fighter (spawned by an equipment assignment).

        The relation self.source_assignment is a related name from the assignment, so is_child_fighter
        is true for the *child* fighter, not the parent.
        """
        return self.source_assignment.exists()

    @cached_property
    @traced("listfighter_parent_list_fighter")
    def parent_list_fighter(self):
        """
        Returns the actual parent fighter object for this child fighter, if it exists.

        This is used from the *child* fighter's perspective, so it returns the parent
        ListFighter that is linked to this fighter via the ListFighterEquipmentAssignment.
        """
        # Performance: This MUST use .all() to avoid hitting the database: we are using
        # prefetch_related in the queryset to load source_assignment.
        # If we use .first() or .get(), it will hit the database again.
        source_assignments = self.source_assignment.all()
        if source_assignments:
            # Return the first assignment's list_fighter, assuming only one is linked
            return source_assignments[0].list_fighter
        return None

    @traced("listfighter_skilline")
    def skilline(self):
        """Get the skilline for this fighter.

        Uses prefetched data when available (via pack-aware Prefetch objects
        set up by with_related_data(packs=...)). Falls back to with_packs()
        queries when prefetch data was not pack-aware.
        """
        if self._has_pack_aware_prefetch:
            # Fast path: read from pack-aware prefetch cache (0 queries)
            default_skills = list(self.content_fighter_cached.skills.all())
            disabled_skills_set = set(self.disabled_skills.all())
            user_skills = list(self.skills.all())
        else:
            # Fallback: explicit pack-scoped queries
            packs = self.list.packs.all()
            skills_qs = ContentSkill.objects.with_packs(
                packs, include_archived_items=True
            )
            default_skills = list(
                skills_qs.filter(contentfighter=self.content_fighter_cached)
            )
            disabled_skills_set = set(skills_qs.filter(disabled_for_fighters=self))
            user_skills = list(skills_qs.filter(listfighter=self))

        default_skills = [s for s in default_skills if s not in disabled_skills_set]
        skills = set(default_skills + user_skills)

        # Apply modifications from equipment/items
        for mod in self._skillmods:
            if mod.mode == "add" and mod.skill not in skills:
                skills.add(mod.skill)
            elif mod.mode == "remove" and mod.skill in skills:
                skills.remove(mod.skill)
        return [s.name for s in skills]

    @cached_property
    @traced("listfighter_skilline_cached")
    def skilline_cached(self):
        return self.skilline()

    @traced("listfighter_weapons")
    def weapons(self):
        return sorted(
            [e for e in self.displayed_assignments_cached if e.is_weapon_cached],
            key=lambda e: e.name(),
        )

    @cached_property
    def weapons_cached(self):
        return self.weapons()

    @traced("listfighter_wargear")
    def wargear(self):
        # Stash shows all non-weapon gear in one flat list. The stash card
        # doesn't render house_additional_gearline_display / category_restricted
        # sections like normal fighter cards do, so anything filtered out here
        # is invisible to the user despite being counted in cost_int.
        if self.is_stash:
            return [
                e for e in self.displayed_assignments_cached if not e.is_weapon_cached
            ]

        # Get categories that have fighter restrictions
        restricted_category_ids = (
            self.card_data.all_restricted_ids
            if self.card_data
            else ContentEquipmentCategoryFighterRestriction.objects.values_list(
                "equipment_category_id", flat=True
            ).distinct()
        )

        return [
            e
            for e in self.displayed_assignments_cached
            if not e.is_weapon_cached
            and not e.is_house_additional
            and e.content_equipment.category_id not in restricted_category_ids
        ]

    @cached_property
    def wargear_cached(self):
        return self.wargear()

    def wargearline(self):
        return [e.content_equipment.name for e in self.wargear_cached]

    @cached_property
    def wargearline_cached(self):
        return self.wargearline()

    @cached_property
    @traced("listfighter_has_house_additional_gear")
    def has_house_additional_gear(self):
        """
        Check if this fighter has access to house-restricted or expansion equipment categories.
        This includes:
        1. House restricted categories
        2. Equipment from expansions
        3. Actual assigned gear from restricted categories
        """
        # Check house restricted categories
        if self.content_fighter_cached.house.restricted_equipment_categories.exists():
            return True

        # Check if any expansions apply that provide equipment
        from n23.content.models import (
            ContentEquipmentListExpansion,
            ExpansionRuleInputs,
        )

        rule_inputs = ExpansionRuleInputs(list=self.list, fighter=self)
        applicable_expansions = ContentEquipmentListExpansion.get_applicable_expansions(
            rule_inputs
        )
        if len(applicable_expansions) > 0:
            return True

        # Check if fighter has actual assigned gear from restricted categories
        for assignment in self.assignments_cached:
            if assignment.is_house_additional:
                return True

        return False

    @cached_property
    @traced("listfighter_house_additional_gearline_display")
    def house_additional_gearline_display(self):
        """
        Get display info for house-restricted and expansion equipment categories.
        Includes:
        1. restricted_equipment_categories on the house
        2. actual assigned gear categories
        3. available categories as a result of expansions

        Optimized to use list-level cached expansion equipment to avoid running
        expensive expansion queries once per fighter.
        """
        gearlines = []
        seen_categories = set()

        # === BATCH QUERIES UPFRONT ===

        # 1. Get expansion equipment from list-level cache (keyed by fighter category)
        # This avoids running expensive expansion queries once per fighter
        fighter_category = self.get_category()
        expansion_cache = self.list.expansion_equipment_by_category
        # Combine category-specific equipment with base equipment (no category filter)
        # Make a copy to avoid modifying the cached list
        expansion_equipment_list = pylist(expansion_cache.get(fighter_category, []))
        # Also include base expansion equipment (applies to all fighters regardless of category)
        base_expansion_equipment = expansion_cache.get(None, [])
        # Merge: category-specific takes precedence, add base equipment not already included
        seen_equipment_ids = {eq.id for eq in expansion_equipment_list}
        for eq in base_expansion_equipment:
            if eq.id not in seen_equipment_ids:
                expansion_equipment_list.append(eq)
                seen_equipment_ids.add(eq.id)
        expansion_category_ids = {eq.category_id for eq in expansion_equipment_list}

        if self.card_data:
            equipment_list_category_ids = {
                category
                for profile in self.equipment_list_fighters
                for category in self.card_data.equipment_categories[profile.pk]
            }
        else:
            equipment_list_category_ids = set(
                ContentFighterEquipmentListItem.objects.filter(
                    fighter__in=self.equipment_list_fighters
                ).values_list("equipment__category_id", flat=True)
            )

        # === PROCESS CATEGORIES ===

        # 1. House restricted categories
        for (
            cat
        ) in self.content_fighter_cached.house.restricted_equipment_categories.all():
            seen_categories.add(cat.id)
            assignments = self.house_additional_assignments(cat)

            # Check if this category should be visible
            if cat.visible_only_if_in_equipment_list:
                # Only show if the fighter has equipment in this category
                # Check direct assignments, equipment list items, and expansions
                has_equipment_in_category = False

                # Check if any assignments exist for this category
                if assignments:
                    has_equipment_in_category = True
                # Check equipment list items (using pre-fetched set)
                elif cat.id in equipment_list_category_ids:
                    has_equipment_in_category = True
                # Check expansion equipment (using pre-fetched set)
                elif cat.id in expansion_category_ids:
                    has_equipment_in_category = True

                # Skip this category if no equipment found
                if not has_equipment_in_category:
                    continue

            gearlines.append(
                {
                    "category": cat.name,
                    "id": cat.id,
                    "assignments": assignments,
                    "filter": "equipment-list"
                    if cat.visible_only_if_in_equipment_list
                    else "all",
                }
            )

        # 2. Categories from actual assigned gear
        for assignment in self.displayed_assignments_cached:
            if (
                assignment.is_house_additional
                and assignment.content_equipment.category_id not in seen_categories
            ):
                cat = assignment.content_equipment.category
                seen_categories.add(cat.id)

                # Get all assignments for this category
                cat_assignments = self.house_additional_assignments(cat)

                gearlines.append(
                    {
                        "category": cat.name,
                        "id": cat.id,
                        "assignments": cat_assignments,
                        "filter": "equipment-list"
                        if cat.visible_only_if_in_equipment_list
                        else "all",
                    }
                )

        # 3. Categories from expansions (using pre-fetched list)
        for equipment in expansion_equipment_list:
            cat = equipment.category
            # Use prefetched restricted_to - check if it has any items
            has_restrictions = (
                hasattr(cat, "_prefetched_objects_cache")
                and "restricted_to" in cat._prefetched_objects_cache
                and len(cat._prefetched_objects_cache["restricted_to"]) > 0
            ) or (
                not hasattr(cat, "_prefetched_objects_cache")
                and cat.restricted_to.exists()
            )

            if cat.id not in seen_categories and has_restrictions:
                seen_categories.add(cat.id)

                # Get assignments for this category (including expansion items)
                assignments = self.house_additional_assignments(cat)

                # For visible_only_if_in_equipment_list categories, check if equipment exists
                if cat.visible_only_if_in_equipment_list:
                    # Equipment from expansion counts as being in equipment list
                    has_equipment_in_category = (
                        True  # We know there's expansion equipment
                    )

                    if not assignments and not has_equipment_in_category:
                        continue

                gearlines.append(
                    {
                        "category": cat.name,
                        "id": cat.id,
                        "assignments": assignments,
                        "filter": "equipment-list"
                        if cat.visible_only_if_in_equipment_list
                        else "all",
                    }
                )

        return gearlines

    def house_additional_assignments(self, category: ContentEquipmentCategory):
        return [
            e
            for e in self.displayed_assignments_cached
            if e.is_house_additional and e.category == category.name
        ]

    @cached_property
    def applicable_counters(self):
        """Return applicable ContentCounter objects for this fighter.

        Uses prefetched content_fighter__counters when available.
        Returns a list of FighterCounterDisplay(counter, value, warn) tuples;
        warn is True when the counter defines a warning_stat and the value
        exceeds that stat on the fighter's statline (e.g. Glitch Count > T).
        """
        content_fighter = self.content_fighter_cached
        if not content_fighter:
            return []

        # Use prefetched reverse M2M from ContentCounter.restricted_to_fighters
        applicable = list(content_fighter.counters.all())
        if not applicable:
            return []

        # Build a map of existing counter values from prefetched data
        existing = {c.counter_id: c.value for c in self.counters.all()}

        return [
            FighterCounterDisplay(
                counter=counter,
                value=existing.get(counter.id, 0),
                warn=self._counter_warns(counter, existing.get(counter.id, 0)),
            )
            for counter in sorted(applicable, key=lambda c: (c.display_order, c.name))
        ]

    def _counter_warns(self, counter, value: int) -> bool:
        """True when a counter's value exceeds its warning stat (if any)."""
        if not counter.warning_stat:
            return False
        wanted = counter.warning_stat.strip().upper()
        for stat in self.statline:
            if stat.name.upper() != wanted:
                continue
            match = re.match(r"(\d+)", str(stat.value))
            if not match:
                return False
            return value > int(match.group(1))
        return False

    @cached_property
    def roll_results_by_table(self):
        """Active roll results grouped by their table name, for card display.

        Python-filters archived rows to stay on the prefetch cache.
        Returns a list of (table_name, [ListFighterRollResult]) tuples.
        """
        grouped = {}
        for result in self.roll_results.all():
            if result.archived:
                continue
            grouped.setdefault(result.row.table.name, []).append(result)
        return sorted(grouped.items())

    @cached_property
    @traced("listfighter_has_category_restricted_gear")
    def has_category_restricted_gear(self):
        """Check if this fighter has access to any category-restricted equipment."""

        if self.card_data:
            return bool(self.card_data.restricted_ids_for(self))

        # Stash fighters can see all categories
        if self.is_stash:
            return ContentEquipmentCategoryFighterRestriction.objects.exists()

        fighter_category = self.content_fighter_cached.category
        return ContentEquipmentCategoryFighterRestriction.objects.filter(
            fighter_category=fighter_category
        ).exists()

    @cached_property
    @traced("listfighter_category_restricted_gearline_display")
    def category_restricted_gearline_display(self):
        """Returns equipment categories restricted to this fighter's category."""

        gearlines = []
        fighter_category = self.content_fighter_cached.category

        # Get all categories restricted to this fighter's category
        # Stash fighters can see all restricted categories
        if self.card_data:
            ids = self.card_data.restricted_ids_for(self)
            restricted_categories = [
                cat for cat in self.card_data.restricted_categories if cat.pk in ids
            ]
        elif self.is_stash:
            restricted_categories = ContentEquipmentCategory.objects.filter(
                fighter_restrictions__isnull=False
            ).distinct()
        else:
            restricted_categories = ContentEquipmentCategory.objects.filter(
                fighter_restrictions__fighter_category=fighter_category
            ).distinct()

        for cat in restricted_categories:
            assignments = self.category_restricted_assignments(cat)
            if cat.visible_only_if_in_equipment_list and not assignments:
                # This check uses the preferred profile, unlike house gear
                # which combines base, promoted and legacy equipment lists.
                profile = self.equipment_list_fighter
                if self.card_data:
                    visible = cat.pk in self.card_data.equipment_categories[profile.pk]
                else:
                    visible = ContentFighterEquipmentListItem.objects.filter(
                        fighter=profile, equipment__category=cat
                    ).exists()
                if not visible:
                    continue

            if self.card_data:
                limit_obj = self.card_data.limits.get((self.content_fighter_id, cat.pk))
            else:
                limit_obj = ContentFighterEquipmentCategoryLimit.objects.filter(
                    fighter=self.content_fighter_cached, equipment_category=cat
                ).first()

            # Build category display string with limit if applicable
            category_display = cat.name
            category_limit = ""
            # If there's a limit, show current count and limit
            if limit_obj:
                current_count = len(assignments)
                category_display = f"{cat.name}"
                category_limit = f"({current_count}/{limit_obj.limit})"

            gearlines.append(
                {
                    "category": category_display,
                    "category_limit": category_limit,
                    "id": cat.id,
                    "assignments": assignments,
                    "filter": "equipment-list"
                    if cat.visible_only_if_in_equipment_list
                    else "all",
                }
            )

        return gearlines

    @traced("listfighter_category_restricted_assignments")
    def category_restricted_assignments(self, category: ContentEquipmentCategory):
        """Get assignments for a category-restricted equipment category."""
        return [
            e
            for e in self.displayed_assignments_cached
            if e.category == category.name
            # Check both house AND category restrictions (AND rule)
            and (
                not e.is_house_additional
                or (
                    e.is_house_additional
                    and self.content_fighter_cached.house
                    in category.restricted_to.all()
                )
            )
        ]

    @traced("listfighter_powers")
    def powers(self):
        """
        Get the psyker powers assigned to this fighter.
        """
        default_powers = self.psyker_default_powers()
        assigned_powers = self.psyker_assigned_powers()

        return list(default_powers + assigned_powers)

    @cached_property
    def powers_cached(self):
        return self.powers()

    @traced("listfighter_psyker_default_powers")
    def psyker_default_powers(self):
        # Pack-aware: a pack-authored ContentFighterPsykerPowerDefaultAssignment
        # would be hidden by the default ContentManager via the reverse FK,
        # so we go through the model with `with_packs(...)` instead.
        from n23.content.models.psyker import (
            ContentFighterPsykerPowerDefaultAssignment,
        )
        from n23.core.models.list.virtual import (
            VirtualListFighterPsykerPowerAssignment,
        )

        # Read disabled IDs through the M2M through-table — `.all()` would
        # go through the target's ContentManager and silently exclude
        # pack-authored disabled rows.
        disabled_pks = self.disabled_pskyer_default_powers.through.objects.filter(
            listfighter=self
        ).values("contentfighterpsykerpowerdefaultassignment_id")
        default_powers = (
            ContentFighterPsykerPowerDefaultAssignment.objects.with_packs(
                self.list.packs.all(), include_archived_items=True
            )
            .filter(fighter=self.content_fighter_cached)
            .exclude(pk__in=disabled_pks)
            .select_related("psyker_power", "psyker_power__discipline")
        )
        return [
            VirtualListFighterPsykerPowerAssignment.from_default_assignment(p, self)
            for p in default_powers
        ]

    @cached_property
    def psyker_default_powers_cached(self):
        return self.psyker_default_powers()

    @traced("listfighter_psyker_assigned_powers")
    def psyker_assigned_powers(self):
        from n23.core.models.list.virtual import (
            VirtualListFighterPsykerPowerAssignment,
        )

        return [
            VirtualListFighterPsykerPowerAssignment.from_assignment(p)
            for p in self.psyker_powers.all()
        ]

    @cached_property
    def psyker_assigned_powers_cached(self):
        return self.psyker_assigned_powers()

    @property
    @traced("listfighter_is_psyker")
    def is_psyker(self):
        """
        Check if this fighter is a psyker by examining their full rules list
        including modifications from equipment and injuries.
        """
        # Get the full list of rules after modifications
        rules = self.ruleline

        # Check if any rule indicates the fighter is a psyker
        psyker_rules = {"psyker", "non-sanctioned psyker", "sanctioned psyker"}
        return any(rule.value.lower() in psyker_rules for rule in rules)

    @property
    @traced("listfighter_should_have_zero_cost")
    def should_have_zero_cost(self):
        """Check if this fighter should contribute 0 to gang total cost."""
        return self.is_captured or self.is_sold_to_guilders or self.is_dead

    @property
    def can_be_nominated_leader(self):
        """The per-fighter half of the 'Nominate as leader' gate (#1468).

        Cheap checks only — the gang-level half (campaign mode, no living leader, a
        LEADER_DEATH path with resolvable targets) lives in
        ``List.leader_nomination_offer``, evaluated once per page. The wizard and
        handler re-run the full ``is_available_to_fighter`` gate at apply time.
        """
        return (
            self.promoted_content_fighter_id is None
            and not self.is_stash
            and not self.is_vehicle
            and not self.is_child_fighter
            and self.get_category() != FighterCategoryChoices.LEADER
            and not self.should_have_zero_cost
        )

    @property
    @traced("listfighter_active_advancement_count")
    def active_advancement_count(self):
        """Return count of non-archived advancements.

        Uses the prefetched ``advancements`` set when available (the fighter
        prefetch suite includes it) so rendering a fighter card doesn't issue
        a COUNT query per fighter. ``.filter()`` would bypass the prefetch
        cache and hit the database, so count in Python instead.
        """
        if (
            hasattr(self, "_prefetched_objects_cache")
            and "advancements" in self._prefetched_objects_cache
        ):
            return sum(
                1
                for adv in self._prefetched_objects_cache["advancements"]
                if not adv.archived
            )
        return self.advancements.filter(archived=False).count()

    def has_overridden_cost(self):
        return self.cost_override is not None or self.should_have_zero_cost

    @traced("listfighter_toggle_default_assignment")
    def toggle_default_assignment(
        self, assign: ContentFighterDefaultAssignment, enable=False
    ):
        """
        Turn off a specific default assignment for this Fighter.
        """
        exists = self.content_fighter_cached.default_assignments.contains(assign)
        already_disabled = self.disabled_default_assignments.contains(assign)
        if enable and already_disabled:
            self.disabled_default_assignments.remove(assign)
        elif not enable and exists:
            self.disabled_default_assignments.add(assign)

        self.save()

    @traced("listfighter_convert_default_assignment")
    def convert_default_assignment(
        self,
        assign: VirtualListFighterEquipmentAssignment | ContentFighterDefaultAssignment,
    ):
        """
        Convert a default assignment to a direct assignment.
        """
        assignment = next(
            (da for da in self._default_assignments if da.id == assign.id), None
        )
        if not isinstance(assignment, ContentFighterDefaultAssignment):
            raise ValueError(
                f"Default assignment {assign} not found on {self.content_fighter}"
            )

        self.toggle_default_assignment(assignment, enable=False)
        self.assign(
            equipment=assignment.equipment,
            weapon_profiles=assignment.weapon_profiles_field.all(),
            weapon_accessories=assignment.weapon_accessories_field.all(),
            from_default_assignment=assignment,
            cost_override=0,
        )

    @traced("list_fighter_copy_attributes_to")
    def copy_attributes_to(self, target_fighter, include_equipment=True):
        """Copy attributes from this fighter to another fighter.

        Args:
            target_fighter: The fighter to copy attributes to
            include_equipment: Whether to copy equipment assignments (default True)
        """
        from n23.core.models.list.advancement import ListFighterAdvancement
        from n23.core.models.list.campaign_state import ListFighterStatOverride
        from n23.core.models.list.psyker import ListFighterPsykerPowerAssignment

        # Stat overrides are copied as ListFighterStatOverride rows further
        # down; the 12 legacy `<stat>_override` columns are no longer read.
        target_fighter.cost_override = self.cost_override

        # Copy promotion state (category label + type-change access pointer)
        target_fighter.category_override = self.category_override
        target_fighter.promoted_content_fighter = self.promoted_content_fighter

        # Copy XP
        target_fighter.xp_current = self.xp_current
        target_fighter.xp_total = self.xp_total

        # Copy narrative and notes
        target_fighter.narrative = self.narrative
        target_fighter.notes = self.notes
        target_fighter.private_notes = self.private_notes

        target_fighter.save()

        # Copy ManyToMany relationships
        target_fighter.skills.set(self.skills.all())
        target_fighter.disabled_skills.set(self.disabled_skills.all())
        target_fighter.disabled_rules.set(self.disabled_rules.all())
        target_fighter.custom_rules.set(self.custom_rules.all())

        # Copy disabled default assignments (considering conversions)
        disabled_defaults_to_copy = []
        for disabled_default in self.disabled_default_assignments.all():
            # Check if this disabled default has been converted to a direct assignment
            has_direct_assignment = (
                self._direct_assignments()
                .filter(
                    content_equipment=disabled_default.equipment,
                    from_default_assignment=disabled_default,
                )
                .exists()
            )
            if not has_direct_assignment:
                disabled_defaults_to_copy.append(disabled_default)

        target_fighter.disabled_default_assignments.set(disabled_defaults_to_copy)
        target_fighter.disabled_pskyer_default_powers.set(
            self.disabled_pskyer_default_powers.all()
        )

        if include_equipment:
            # Copy equipment assignments, including those converted from default assignments
            for assignment in self._direct_assignments():
                # Clone the assignment, preserving from_default_assignment if present
                # This ensures upgrades and other customizations are preserved
                cloned_assignment = assignment.clone(
                    list_fighter=target_fighter,
                    preserve_from_default_assignment=True,
                )

                # If this assignment was converted from a default, disable the default
                # on the target fighter to match the original state
                if assignment.from_default_assignment is not None:
                    target_fighter.disabled_default_assignments.add(
                        assignment.from_default_assignment
                    )

                # Handle nested linked fighters recursively
                if assignment.child_fighter:
                    original_child_fighter = assignment.child_fighter
                    cloned_child_fighter = cloned_assignment.child_fighter

                    if cloned_child_fighter:
                        # Recursively copy all attributes to the nested linked fighter
                        original_child_fighter.copy_attributes_to(
                            cloned_child_fighter, include_equipment=True
                        )

        # Copy psyker power assignments
        for power_assignment in self.psyker_powers.all():
            ListFighterPsykerPowerAssignment.objects.create(
                list_fighter=target_fighter,
                psyker_power=power_assignment.psyker_power,
            )

        # Copy advancements
        for advancement in self.advancements.all():
            # Create a new advancement for the target fighter. advancement_choice and
            # the promotion FKs must travel too: without them a copied promotion row is
            # unresolvable, and a later deletion's recalc would silently erase the
            # copied fighter's promotion.
            ListFighterAdvancement.objects.create(
                fighter=target_fighter,
                advancement_type=advancement.advancement_type,
                advancement_choice=advancement.advancement_choice,
                stat_increased=advancement.stat_increased,
                skill=advancement.skill,
                equipment_assignment=advancement.equipment_assignment,
                promotion_path=advancement.promotion_path,
                promotion_target=advancement.promotion_target,
                description=advancement.description,
                xp_cost=advancement.xp_cost,
                cost_increase=advancement.cost_increase,
                # Must travel too: the stat overrides copied above already hold
                # what a legacy advancement wrote, so letting the copy default
                # onto the mod system would apply the same improvement twice.
                uses_mod_system=advancement.uses_mod_system,
                owner=target_fighter.owner,
            )

        # Copy stat overrides (new ListFighterStatOverride model)
        for stat_override in self.stat_overrides.all():
            ListFighterStatOverride.objects.create(
                list_fighter=target_fighter,
                content_stat=stat_override.content_stat,
                value=stat_override.value,
                owner=target_fighter.owner,
            )

        # Mark target fighter dirty so facts get recalculated.
        # Set instance attr for in-memory consistency, update() persists to DB without signals.
        target_fighter.dirty = True
        ListFighter.objects.filter(pk=target_fighter.pk).update(dirty=True)

    @traced("list_fighter_clone")
    def clone(self, **kwargs):
        """Clone the fighter, creating a new fighter with the same equipment."""
        from n23.core.models.list.campaign_state import ListFighterStatOverride
        from n23.core.models.list.psyker import ListFighterPsykerPowerAssignment

        values = {
            "name": self.name,
            "content_fighter": self.content_fighter,
            "legacy_content_fighter": self.legacy_content_fighter,
            # Promotion state: the category label and the type-change access pointer
            # both survive cloning (campaign entry clones the whole list; losing a
            # promotion at the campaign door would be silent data loss).
            "category_override": self.category_override,
            "promoted_content_fighter": self.promoted_content_fighter,
            "narrative": self.narrative,
            "notes": self.notes,
            "private_notes": self.private_notes,
            "list": self.list,
            "cost_override": self.cost_override,
            # Stat overrides are cloned as ListFighterStatOverride rows below;
            # the 12 legacy `<stat>_override` columns are no longer read.
            "xp_current": self.xp_current,
            "xp_total": self.xp_total,
            **kwargs,
        }

        clone = ListFighter.objects.create(
            owner=values["list"].owner,
            **values,
        )

        # Clone ManyToMany relationships
        clone.skills.set(self.skills.all())
        clone.disabled_skills.set(self.disabled_skills.all())
        clone.disabled_rules.set(self.disabled_rules.all())
        clone.custom_rules.set(self.custom_rules.all())

        # Don't clone disabled default assignments if they've been converted to direct assignments
        disabled_defaults_to_clone = []
        for disabled_default in self.disabled_default_assignments.all():
            # Check if this disabled default has been converted to a direct assignment
            has_direct_assignment = (
                self._direct_assignments()
                .filter(
                    content_equipment=disabled_default.equipment,
                    from_default_assignment=disabled_default,
                )
                .exists()
            )
            if not has_direct_assignment:
                disabled_defaults_to_clone.append(disabled_default)

        clone.disabled_default_assignments.set(disabled_defaults_to_clone)
        clone.disabled_pskyer_default_powers.set(
            self.disabled_pskyer_default_powers.all()
        )

        # Clone equipment assignments, including those converted from default assignments
        # to preserve upgrades and other customizations
        assignment_clone_map = {}
        for assignment in self._direct_assignments():
            if assignment.linked_equipment_parent is not None:
                # Skip assignments that were auto-created from equipment-equipment links
                # The clone will get these via the signal when the parent equipment is cloned
                continue

            # Clone the assignment, preserving from_default_assignment if present
            cloned_assignment = assignment.clone(
                list_fighter=clone,
                preserve_from_default_assignment=True,
            )
            # Remember old->new so equipment sets (#1853) can be remapped below.
            assignment_clone_map[assignment.id] = cloned_assignment

            # If this assignment was converted from a default, disable the default
            # on the clone to match the original state
            if assignment.from_default_assignment is not None:
                clone.disabled_default_assignments.add(
                    assignment.from_default_assignment
                )

            # If the original assignment has a linked fighter (e.g., vehicle, exotic beast),
            # we need to copy all attributes from that linked fighter to the new linked fighter
            if assignment.child_fighter:
                original_child_fighter = assignment.child_fighter
                cloned_child_fighter = cloned_assignment.child_fighter

                if cloned_child_fighter:
                    # Copy all attributes (including equipment) from the original linked fighter
                    original_child_fighter.copy_attributes_to(
                        cloned_child_fighter, include_equipment=True
                    )

        # Clone equipment sets (Tools of the Trade cards, #1853), remapping each
        # set's membership to the cloned assignments so a fighter's cards survive
        # a campaign clone.
        from n23.core.models.list.equipment_set import ListFighterEquipmentSet

        set_clone_map = {}
        for equipment_set in self.equipment_sets.all():
            cloned_set = ListFighterEquipmentSet.objects.create(
                list_fighter=clone,
                name=equipment_set.name,
                owner=clone.owner,
            )
            cloned_members = [
                assignment_clone_map[a.id]
                for a in equipment_set.assignments.all()
                if a.id in assignment_clone_map
            ]
            if cloned_members:
                cloned_set.assignments.set(cloned_members)
            set_clone_map[equipment_set.id] = cloned_set

        # Preserve which card was active on the original fighter.
        active_set_id = self.active_equipment_set_id
        if active_set_id is not None and active_set_id in set_clone_map:
            clone.active_equipment_set = set_clone_map[active_set_id]
            clone.save(update_fields=["active_equipment_set"])

        # Clone psyker power assignments
        for power_assignment in self.psyker_powers.all():
            ListFighterPsykerPowerAssignment.objects.create(
                list_fighter=clone,
                psyker_power=power_assignment.psyker_power,
            )

        # Clone advancements
        for advancement in self.advancements.all():
            # Use Django model instance copying
            advancement.pk = None  # ty: ignore[invalid-assignment]  # unsaved clone; Django accepts a null pk until save()
            advancement.fighter = clone  # Set to the new fighter
            advancement.campaign_action = None  # Clear campaign action reference
            advancement.save()

        # Clone roll results — like advancements they carry a rating increase,
        # so skipping them would make the clone's rating drift from its cost.
        for roll_result in self.roll_results.all():
            roll_result.pk = None  # ty: ignore[invalid-assignment]  # unsaved clone; Django accepts a null pk until save()
            roll_result.fighter = clone
            roll_result.campaign_action = None
            # roll_token is unique per applied roll; copying it would violate
            # the constraint (and the clone was not produced by that roll)
            roll_result.roll_token = None
            roll_result.save()

        # Clone counter values (e.g. Kill Count carries with the fighter)
        from n23.core.models.list.campaign_state import ListFighterCounter

        for fighter_counter in self.counters.all():
            ListFighterCounter.objects.create(
                fighter=clone,
                counter=fighter_counter.counter,
                value=fighter_counter.value,
                owner=clone.owner,
            )

        # Clone stat overrides (new ListFighterStatOverride model)
        for stat_override in self.stat_overrides.all():
            ListFighterStatOverride.objects.create(
                list_fighter=clone,
                content_stat=stat_override.content_stat,
                value=stat_override.value,
                owner=clone.owner,
            )

        # The clone is born dirty with zero cached rating (neither field is
        # copied). Callers settle it: List.clone() ends with a list-level
        # facts_from_db that descends into dirty fighters; the hire/clone
        # handler propagates the fighter's cost onto the fresh caches.
        return clone

    @property
    def archive_with(self):
        return ListFighter.objects.filter(source_assignment__list_fighter=self)

    @property
    def is_captured(self):
        """Check if this fighter is currently captured."""
        return hasattr(self, "capture_info") and not self.capture_info.sold_to_guilders

    @property
    def is_sold_to_guilders(self):
        """Check if this fighter has been sold to guilders."""
        return hasattr(self, "capture_info") and self.capture_info.sold_to_guilders

    @property
    def captured_state(self):
        """Return the capture state of the fighter."""
        if not hasattr(self, "capture_info"):
            return None
        elif self.capture_info.sold_to_guilders:
            return "sold"
        else:
            return "captured"

    def can_participate(self):
        """Check if the fighter can participate in battles."""
        # Dead fighters can't participate
        if self.injury_state == self.DEAD:
            return False
        # Captured or sold fighters can't participate for their original gang
        if self.is_captured or self.is_sold_to_guilders:
            return False
        # Recovery and convalescence fighters can't participate
        if self.injury_state in [self.RECOVERY, self.CONVALESCENCE]:
            return False
        return True

    def has_info_content(self):
        """Check if the fighter has any content in the info fields (save roll, private notes)."""
        return bool(self.save_roll or self.private_notes)

    def has_lore_content(self):
        """Check if the fighter has any content in the Lore tab."""
        return bool(self.narrative or self.image)

    def has_notes_content(self):
        """Check if the fighter has any content in the Notes tab."""
        return bool(self.notes or self.save_roll or self.private_notes)

    class Meta:
        verbose_name = "List Fighter"
        verbose_name_plural = "List Fighters"

        indexes = [
            # Postgres partial index to help with active fighter queries
            models.Index(
                name="idx_listfighter_list_active",
                fields=["list_id", "id"],
                condition=Q(archived=False),
            ),
        ]

    def __str__(self):
        cf = self.content_fighter
        return f"{self.name} – {cf.type} ({cf.category})"

    @traced("listfighter_clean_fields")
    def clean_fields(self, exclude=None):
        super().clean_fields()
        # Model.clean_fields uses None to mean "exclude nothing".
        if exclude is None:
            exclude = set()
        if "list" not in exclude:
            cf = self.content_fighter
            cf_house = cf.house
            list_house = self.list.content_house
            if cf_house != list_house and not cf_house.generic:
                raise ValidationError(
                    f"{cf.type} cannot be a member of {list_house} list"
                )

        if self.legacy_content_fighter and not self.content_fighter.can_take_legacy:
            raise ValidationError(
                {
                    "legacy_content_fighter": f"Fighters of type {self.content_fighter.type} cannot take a legacy fighter.",
                }
            )

        if (
            self.legacy_content_fighter
            and not self.legacy_content_fighter.can_be_legacy
        ):
            raise ValidationError(
                {
                    "legacy_content_fighter": f"Fighters of type {self.legacy_content_fighter.type} cannot be used as the legacy fighter.",
                }
            )

        # Check if this is a stash fighter and if there's already one in the list
        if self.content_fighter.is_stash:
            existing_stash = (
                ListFighter.objects.filter(
                    list=self.list,
                    content_fighter__is_stash=True,
                )
                .exclude(pk=self.pk)
                .exists()
            )
            if existing_stash:
                raise ValidationError("Each list can only have one stash fighter.")

    # AppBase.objects is a HistoryAwareManager. ListFighterManager is a
    # Manager whose queryset is ListFighterQuerySet, so this annotation is
    # not a subtype of that. The assigned manager is the same object as before.
    objects: ListFighterManager[Self]  # ty: ignore[incompatible-attribute-override]
    if not TYPE_CHECKING:
        objects = ListFighterManager.from_queryset(ListFighterQuerySet)()


def _materialise_child_fighter_defaults(list_fighter) -> int:
    """Materialise a list-fighter's child-spawning default assignments.

    For each default assignment on the fighter's ``content_fighter`` whose
    equipment spawns a child fighter (``ContentEquipmentFighterProfile``) or
    child equipment (``ContentEquipmentEquipmentProfile``), disable the default
    and create a direct assignment with ``cost_override=0``. The direct
    assignment's ``post_save`` (``create_related_objects``) then spawns the
    child fighter / linked equipment.

    Idempotent: skips defaults that are disabled or already materialised, so it
    is safe to call repeatedly (used both at hire time and by the #1725
    propagation task).

    Returns the number of direct assignments created.
    """
    from n23.core.models.list.assignment import ListFighterEquipmentAssignment

    # Find the default assignments where the equipment has a fighter profile
    default_assigns = list_fighter.content_fighter.default_assignments.exclude(
        Q(equipment__contentequipmentfighterprofile__isnull=True)
        & Q(equipment__contentequipmentequipmentprofile__isnull=True)
    )
    created = 0
    for assign in default_assigns:
        # Find disabled default assignments
        is_disabled = list_fighter.disabled_default_assignments.contains(assign)

        # Find assignments on this fighter of that equipment
        exists = (
            list_fighter._direct_assignments()
            .filter(content_equipment=assign.equipment, from_default_assignment=assign)
            .exists()
        )

        if not is_disabled and not exists:
            # Disable the default assignment and assign the equipment directly
            # This will trigger the ListFighterEquipmentAssignment logic to
            # create the linked objects
            list_fighter.toggle_default_assignment(assign, enable=False)
            ListFighterEquipmentAssignment.objects.create_with_facts(
                list_fighter=list_fighter,
                content_equipment=assign.equipment,
                cost_override=0,
                from_default_assignment=assign,
            )
            created += 1
    return created

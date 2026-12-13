import logging
import random
from typing import TYPE_CHECKING

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import validators
from django.core.exceptions import ValidationError
from django.db import models, transaction
from simple_history.models import HistoricalRecords

from gyrinx.base_models import AppBase
from n23.core.validators import HTMLTextMaxLengthValidator

logger = logging.getLogger(__name__)
User = get_user_model()

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager

    from gyrinx.history_aware_manager import HistoryAwareQuerySet
    from n23.core.models.battle import Battle

pylist = list  # Alias for type hinting JSONField to use list type


class Campaign(AppBase):
    actions: RelatedManager[CampaignAction]
    asset_types: RelatedManager[CampaignAssetType]
    attribute_types: RelatedManager[CampaignAttributeType]
    battles: RelatedManager[Battle]
    pack_links: RelatedManager[CampaignContentPack]
    resource_types: RelatedManager[CampaignResourceType]

    # Status choices
    PRE_CAMPAIGN = "pre_campaign"
    IN_PROGRESS = "in_progress"
    POST_CAMPAIGN = "post_campaign"

    STATUS_CHOICES = [
        (PRE_CAMPAIGN, "Pre-Campaign"),
        (IN_PROGRESS, "In Progress"),
        (POST_CAMPAIGN, "Post-Campaign"),
    ]

    name = models.CharField(
        max_length=255, validators=[validators.MinLengthValidator(3)]
    )
    public = models.BooleanField(
        default=True,
        help_text="Public Campaigns are visible to all users.",
        db_index=True,
    )

    admins = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="administered_campaigns",
        blank=True,
        help_text="Users who have shared administrative rights for this campaign.",
    )

    summary = models.TextField(
        blank=True,
        validators=[HTMLTextMaxLengthValidator(300)],
        help_text="A short summary of the campaign. This will be displayed on the campaign list page.",
    )
    narrative = models.TextField(
        blank=True,
        help_text="A longer narrative of the campaign. This will be displayed on the campaign detail page.",
    )
    lists = models.ManyToManyField(
        "List",
        blank=True,
        help_text="Lists that are part of this campaign.",
        related_name="campaigns",
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=PRE_CAMPAIGN,
        help_text="Current status of the campaign.",
        db_index=True,
    )
    budget = models.PositiveIntegerField(
        default=1500,
        help_text="Starting budget for each gang in credits.",
    )
    default_included_crew_categories = models.JSONField(
        default=pylist,
        blank=True,
        help_text=(
            "Fighter categories that start opted in when picking a crew in this "
            "campaign — hangers-on and vehicle crew, which are hidden by default. "
            "Players can still change it per crew. A list of FighterCategoryChoices "
            'values (e.g. ["CREW"] for an Ash-Wastes campaign).'
        ),
    )
    phase = models.CharField(
        max_length=100,
        blank=True,
        help_text="Current campaign phase (e.g., 'Occupation', 'Takeover', 'Dominion')",
    )
    phase_notes = models.TextField(
        blank=True,
        help_text="Notes about the current phase - special rules, conditions, etc.",
    )
    template = models.BooleanField(
        default=False,
        help_text="Template campaigns appear as pre-configured options when copying assets.",
        db_index=True,
    )
    group_attribute_type = models.ForeignKey(
        "CampaignAttributeType",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="The attribute type used to group and visually divide lists in the campaign view. Must be single-select.",
    )
    default_gang_sort = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text=(
            "Default ordering for the gang table on the campaign page — a metric "
            "name, prefixed with '-' for descending: e.g. '-wealth', 'name', or "
            "'-resource:<resource type id>'. Blank means wealth, highest first."
        ),
    )
    packs = models.ManyToManyField(
        "CustomContentPack",
        blank=True,
        related_name="campaigns",
        through="CampaignContentPack",
        help_text="Content packs allowed for this campaign. Empty means no restrictions.",
    )

    # Per-user pins (private) and stars (public, with a count)
    pinned_by = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="pinned_campaigns",
        help_text="Users who have pinned this campaign to their own home page.",
    )
    starred_by = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="starred_campaigns",
        help_text="Users who have starred this campaign.",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campaign"
        verbose_name_plural = "Campaigns"
        ordering = ["-created"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse("core:campaign", args=[str(self.id)])

    @property
    def is_pre_campaign(self):
        return self.status == self.PRE_CAMPAIGN

    @property
    def is_in_progress(self):
        return self.status == self.IN_PROGRESS

    @property
    def has_lists(self):
        """Check if campaign has lists, using prefetch cache if available."""
        prefetch_cache = getattr(self, "_prefetched_objects_cache", {})
        if "lists" in prefetch_cache:
            return bool(prefetch_cache["lists"])
        return self.lists.exists()

    def active_lists(self):
        """Member lists that are ready to use — i.e. not still cloning.

        Excludes campaign-start stubs still being populated in the background
        (``CLONING_IN_PROGRESS``, issue #1222). Use this — not ``lists.all()`` — anywhere a
        member gang must be real and usable: battle participants, action-log targets, asset
        holders, resource seeding, etc. Detail-page rendering keeps using ``lists`` so it can
        show the "Joining…" placeholder for stubs.

        It only removes stubs; it deliberately does not otherwise filter by status, so it
        never excludes a list that the old ``campaign.lists`` code already accepted.
        """
        from n23.core.models.list import List

        return self.lists.exclude(status=List.CLONING_IN_PROGRESS)

    def has_cloning_lists(self):
        """True while any member list is still being populated by a background clone task."""
        from n23.core.models.list import List

        return self.lists.filter(status=List.CLONING_IN_PROGRESS).exists()

    @property
    def is_post_campaign(self):
        return self.status == self.POST_CAMPAIGN

    def can_start_campaign(self):
        """Check if the campaign can be started."""
        return self.status == self.PRE_CAMPAIGN and self.lists.exists()

    def can_end_campaign(self):
        """Check if the campaign can be ended."""
        return self.status == self.IN_PROGRESS

    def can_reopen_campaign(self):
        """Check if the campaign can be reopened."""
        return self.status == self.POST_CAMPAIGN

    def is_admin(self, user):
        """Return True when the authenticated user owns this campaign or is a shared admin.

        Admin ids are memoised per instance (and read from the prefetch cache when
        ``admins`` is prefetched), so this is safe to call repeatedly — e.g. once
        per fighter card — without issuing a query each time.
        """
        if not user or not user.is_authenticated:
            return False
        if self.owner_id == user.pk:
            return True
        admin_ids = getattr(self, "_admin_ids_cache", None)
        if admin_ids is None:
            if "admins" in getattr(self, "_prefetched_objects_cache", {}):
                admin_ids = {admin.pk for admin in self.admins.all()}
            else:
                admin_ids = set(self.admins.values_list("id", flat=True))
            self._admin_ids_cache = admin_ids
        return user.pk in admin_ids

    def _distribute_budget_to_list(self, campaign_list, user=None):
        """Distribute budget credits to a list based on campaign budget and list cost.

        Args:
            campaign_list: The List to distribute budget credits to
            user: The user performing the action (defaults to campaign owner)
        """
        if self.budget > 0:
            # Calculate credits to give: max(0, budget - list cost)
            list_cost = campaign_list.cost_int() - campaign_list.credits_current
            credits_to_add = max(0, self.budget - list_cost)

            if credits_to_add > 0:
                # Record the credit grant through the action system so the
                # credits ledger stays reconcilable (see the balance-sheet
                # invariants in n23/core/cost/balance_sheet.py). Mirrors
                # handlers/campaign_operations._distribute_budget_to_list.
                # apply_credit_delta applies the credits (and credits_earned)
                # even for lists without an action chain, so behaviour is
                # unchanged where actions are disabled.
                from n23.core.models.action import ListActionType

                campaign_list.create_action(
                    user=user or self.owner,
                    action_type=ListActionType.CAMPAIGN_START,
                    subject_app="core",
                    subject_type="Campaign",
                    subject_id=self.id,
                    description=f"Campaign starting budget: Received {credits_to_add}¢ ({self.budget}¢ budget - {list_cost}¢ gang rating)",
                    credits_delta=credits_to_add,
                )
                campaign_list.apply_credit_delta(credits_to_add)

                # Log the credit distribution as a campaign action
                CampaignAction.objects.create(
                    campaign=self,
                    user=self.owner,
                    list=campaign_list,
                    description=f"Campaign starting budget: Received {credits_to_add}¢ ({self.budget}¢ budget - {list_cost}¢ gang rating)",
                    outcome=f"+{credits_to_add}¢ (to {campaign_list.credits_current}¢)",
                    owner=self.owner,
                )

    def has_clone_of_list(self, original_list):
        """Check if the campaign already has a clone of the given list.

        Args:
            original_list: The original list to check for clones

        Returns:
            bool: True if a clone exists, False otherwise
        """
        return self.lists.filter(original_list=original_list).exists()

    def start_campaign(self):
        """Start the campaign (transition from pre-campaign to in-progress).

        This is a convenience method that delegates to handle_campaign_start handler.
        Use handle_campaign_start directly for more control over the process.
        """
        if self.can_start_campaign():
            from n23.core.handlers.campaign_operations import handle_campaign_start

            handle_campaign_start(user=self.owner, campaign=self)
            return True
        return False

    def end_campaign(self):
        """End the campaign (transition from in-progress to post-campaign)."""
        if self.can_end_campaign():
            self.status = self.POST_CAMPAIGN
            self.save()
            return True
        return False

    def reopen_campaign(self):
        """Reopen the campaign (transition from post-campaign back to in-progress)."""
        if self.can_reopen_campaign():
            self.status = self.IN_PROGRESS
            self.save()
            return True
        return False

    def required_packs(self):
        """Return packs marked as required for this campaign."""
        from n23.core.models.pack import CustomContentPack

        return CustomContentPack.objects.filter(
            campaign_links__campaign=self,
            campaign_links__required=True,
        )

    def validate_list_packs(self, list_to_add):
        """Validate that a list's packs are compatible with campaign packs.

        If the campaign has no packs configured (empty M2M), any list is allowed.
        Otherwise, the list's subscribed packs must be a subset of the campaign's
        allowed packs.

        Args:
            list_to_add: The List to validate

        Returns:
            tuple: (is_valid: bool, incompatible_packs: list[CustomContentPack])
        """
        campaign_pack_ids = set(self.packs.values_list("id", flat=True))

        # Empty campaign packs = no restrictions
        if not campaign_pack_ids:
            return True, []

        list_packs = list(list_to_add.packs.all())
        incompatible = [p for p in list_packs if p.id not in campaign_pack_ids]

        return len(incompatible) == 0, incompatible

    def validate_list_required_packs(self, list_to_add):
        """Validate the list is subscribed to every required pack on this campaign.

        Args:
            list_to_add: The List to validate

        Returns:
            tuple: (is_valid: bool, missing_packs: list[CustomContentPack])
        """
        from n23.core.models.pack import CustomContentPack

        required_ids = set(
            self.pack_links.filter(required=True).values_list("pack_id", flat=True)
        )
        if not required_ids:
            return True, []

        list_pack_ids = set(list_to_add.packs.values_list("id", flat=True))
        missing = required_ids - list_pack_ids
        if not missing:
            return True, []

        missing_packs = list(
            CustomContentPack.objects.filter(id__in=missing).order_by("name")
        )
        return False, missing_packs

    def add_list_to_campaign(self, list_to_add, user=None):
        """Add a list to the campaign, cloning if necessary.

        For pre-campaign: adds the list directly.
        For in-progress: clones the list and allocates resources.

        Args:
            list_to_add: The list to add to the campaign
            user: The user performing the action (defaults to campaign owner)

        Returns a tuple (list, was_added) where:
        - list is the added list (original for pre-campaign, clone for in-progress)
        - was_added is True if the list was newly added, False if it already existed

        Raises:
            ValueError: If the list's packs are incompatible with campaign packs
        """
        if user is None:
            user = self.owner

        # Validate pack subset (campaign packs ⊇ list packs). Reads M2M state
        # that isn't mutated by the required-toggle path, so it doesn't need
        # the through-row lock.
        is_valid, incompatible_packs = self.validate_list_packs(list_to_add)
        if not is_valid:
            pack_names = ", ".join(p.name for p in incompatible_packs)
            raise ValueError(
                f"This gang has content packs not allowed by this campaign: {pack_names}. "
                f"Unsubscribe from these packs before joining."
            )

        if not (self.is_pre_campaign or self.is_in_progress):
            # Post-campaign: cannot add lists
            raise ValueError("Cannot add lists to a completed campaign")

        # Take the same row lock as campaign_pack_set_required so a concurrent
        # required-flag flip can't sneak in between validate_list_required_packs
        # and the list write below. Without this, the toggle's "are all
        # current lists compliant?" check would succeed (the list isn't in
        # self.lists yet) and commit required=True, then we'd add a list that
        # lacks the now-required pack.
        with transaction.atomic():
            list(self.pack_links.select_for_update().all())

            has_required, missing_required = self.validate_list_required_packs(
                list_to_add
            )
            if not has_required:
                pack_names = ", ".join(p.name for p in missing_required)
                raise ValueError(
                    f"This gang is missing required Content Packs for this Campaign: {pack_names}. "
                    f"Subscribe to these packs before joining."
                )

            if self.is_pre_campaign:
                # Pre-campaign: check if list is already in campaign
                if list_to_add in self.lists.all():
                    return list_to_add, False
                # Add the list directly
                self.lists.add(list_to_add)
                return list_to_add, True

            # In-progress: clone the list using the handler
            # Check if we already have a clone of this list
            if self.has_clone_of_list(list_to_add):
                logger.warning(
                    f"Campaign {self.id} already has a clone of list {list_to_add.id}, skipping"
                )
                # Return the existing clone
                return self.lists.get(original_list=list_to_add), False

            from n23.core.handlers.list import handle_list_clone

            clone_result = handle_list_clone(
                user=user,
                original_list=list_to_add,
                for_campaign=self,
            )
            campaign_clone = clone_result.cloned_list
            self.lists.add(campaign_clone)

            # Distribute budget credits to the new gang
            self._distribute_budget_to_list(campaign_clone, user=user)

            # Allocate default resources to the new list
            for resource_type in self.resource_types.all():
                CampaignListResource.objects.get_or_create(
                    campaign=self,
                    resource_type=resource_type,
                    list=campaign_clone,
                    defaults={
                        "amount": resource_type.default_amount,
                        "owner": self.owner,  # Campaign owner owns the resource tracking
                    },
                )

            return campaign_clone, True


class CampaignContentPack(models.Model):
    """Through-model for Campaign.packs. The `required` flag means every list
    in the campaign must be subscribed to this pack.

    Intentionally a bare ``models.Model`` (BigAutoField PK, no
    ``HistoricalRecords``) rather than ``AppBase``. Promoting it was considered
    and declined in #1774: ``AppBase`` mandates a UUID PK, which would force a
    risky one-way PK swap on the live ``core_campaign_packs`` table for no
    consumer benefit (nothing FKs to this leaf join, and the lock path keys on
    ``(campaign, pack)``). History would also be near-useless here because
    ``packs.add()/.remove()`` go through ``bulk_create``/bulk-delete and fire no
    signals. If we ever want a `required`-flip audit trail, log a
    ``CampaignAction`` instead."""

    campaign = models.ForeignKey(
        Campaign,
        related_name="pack_links",
        on_delete=models.CASCADE,
    )
    pack = models.ForeignKey(
        "CustomContentPack",
        related_name="campaign_links",
        on_delete=models.CASCADE,
        # Preserve the existing implicit-M2M column name so the data migration
        # is state-only — no table drop/rebuild.
        db_column="customcontentpack_id",
    )
    required = models.BooleanField(
        default=False,
        help_text="If true, every list in this campaign must be subscribed to this pack.",
    )

    class Meta:
        # Keep the table Django implicitly created for the original M2M.
        db_table = "core_campaign_packs"
        unique_together = [("campaign", "pack")]

    def __str__(self):
        return f"{self.campaign.name} ⇒ {self.pack.name}"


class CampaignAction(AppBase):
    """An action taken during a campaign with optional dice rolls"""

    campaign = models.ForeignKey(
        Campaign,
        on_delete=models.CASCADE,
        related_name="actions",
        help_text="The campaign this action belongs to",
        db_index=True,
    )
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name="campaign_actions",
        help_text="The user who performed this action",
        null=True,
        blank=True,
        db_index=True,
    )
    list = models.ForeignKey(
        "List",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="campaign_actions",
        help_text="The list this action is related to",
        db_index=True,
    )
    battle = models.ForeignKey(
        "Battle",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="actions",
        help_text="The battle this action is related to",
        db_index=True,
    )
    template_campaign = models.ForeignKey(
        "Campaign",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="derived_campaign_actions",
        help_text="The template campaign this action refers to, if any",
    )
    description = models.TextField(
        help_text="Description of the action taken",
        validators=[validators.MinLengthValidator(1)],
    )
    outcome = models.TextField(
        blank=True, help_text="Optional outcome or result of the action"
    )

    # Dice roll fields
    dice_count = models.PositiveIntegerField(
        default=0, help_text="Number of D6 dice rolled (0 if no roll)"
    )
    dice_results = models.JSONField(
        default=pylist, blank=True, help_text="Results of each die rolled"
    )
    dice_total = models.PositiveIntegerField(
        default=0, help_text="Total sum of all dice rolled"
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campaign Action"
        verbose_name_plural = "Campaign Actions"
        ordering = ["-created"]  # Most recent first

    def __str__(self):
        user = self.user
        if user is None:
            # SET_NULL allows a missing user. The old code raised AttributeError.
            raise AttributeError("user")
        return f"{user.get_username()}: {self.description[:50]}..."

    def roll_dice(self):
        """Roll the specified number of D6 dice and store results"""
        if self.dice_count > 0:
            self.dice_results = [random.randint(1, 6) for _ in range(self.dice_count)]
            self.dice_total = sum(self.dice_results)
        else:
            self.dice_results = []
            self.dice_total = 0

    def save(self, *args, **kwargs):
        # If dice_count is set but no results yet, roll the dice
        if self.dice_count > 0 and not self.dice_results:
            self.roll_dice()
        super().save(*args, **kwargs)


class CampaignAssetType(AppBase):
    """Type of asset that can be held in a campaign (e.g., Territory, Relic)"""

    assets: RelatedManager[CampaignAsset, HistoryAwareQuerySet[CampaignAsset]]

    campaign = models.ForeignKey(
        Campaign,
        on_delete=models.CASCADE,
        related_name="asset_types",
        help_text="The campaign this asset type belongs to",
    )
    name_singular = models.CharField(
        max_length=100,
        help_text="Singular form of the asset type name (e.g., 'Territory')",
        validators=[validators.MinLengthValidator(1)],
    )
    name_plural = models.CharField(
        max_length=100,
        help_text="Plural form of the asset type name (e.g., 'Territories')",
        validators=[validators.MinLengthValidator(1)],
    )
    description = models.TextField(
        blank=True,
        help_text="Description of this asset type",
    )
    property_schema = models.JSONField(
        default=pylist,
        blank=True,
        help_text="Schema defining available properties for assets of this type. "
        "Format: [{'key': 'boon', 'label': 'Boon'}, ...]",
    )
    sub_asset_schema = models.JSONField(
        default=dict,
        blank=True,
        help_text="Schema defining sub-asset types for this asset type. "
        "Format: {'structure': {'label': 'Structure', 'label_plural': 'Structures', "
        "'property_schema': [{'key': 'benefit', 'label': 'Benefit'}, ...]}, ...}",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campaign Asset Type"
        verbose_name_plural = "Campaign Asset Types"
        unique_together = [("campaign", "name_singular")]
        ordering = ["name_singular"]

    def __str__(self):
        return f"{self.campaign.name} - {self.name_singular}"


class CampaignAsset(AppBase):
    """An asset that can be held by a list in a campaign"""

    sub_assets: RelatedManager[CampaignSubAsset, HistoryAwareQuerySet[CampaignSubAsset]]

    asset_type = models.ForeignKey(
        CampaignAssetType,
        on_delete=models.CASCADE,
        related_name="assets",
        help_text="The type of this asset",
    )
    name = models.CharField(
        max_length=200,
        help_text="Name of the asset (e.g., 'The Sump')",
        validators=[validators.MinLengthValidator(1)],
    )
    description = models.TextField(
        blank=True,
        help_text="Description of this asset",
    )
    holder = models.ForeignKey(
        "List",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="held_assets",
        help_text="The list currently holding this asset",
    )
    properties = models.JSONField(
        default=dict,
        blank=True,
        help_text="Custom properties for this asset (e.g., boons, income, location)",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campaign Asset"
        verbose_name_plural = "Campaign Assets"
        ordering = ["asset_type", "name"]

    def __str__(self):
        return f"{self.name} ({self.asset_type.name_singular})"

    @property
    def properties_with_labels(self):
        """Return properties as a list of (label, value) tuples.

        Looks up the label from the asset_type's property_schema.
        Falls back to the key if no label is defined.
        """
        if not self.properties:
            return []

        # Build a key -> label lookup from the schema
        schema_lookup = {}
        for prop in self.asset_type.property_schema or []:
            key = prop.get("key", "")
            label = prop.get("label", key)
            if key:
                schema_lookup[key] = label

        # Return properties with labels, skipping keys no longer in the schema
        result = []
        for key, value in self.properties.items():
            if value and key in schema_lookup:
                result.append((schema_lookup[key], value))
        return result

    @property
    def sub_asset_counts(self):
        """Return counts of sub-assets by type as a list of (label, count) tuples.

        Example: [("Structures", 3), ("Workers", 2)]
        """
        schema = self.asset_type.sub_asset_schema or {}
        if not schema:
            return []

        # Count sub-assets by type
        from collections import Counter

        type_counts = Counter(
            sub_asset.sub_asset_type for sub_asset in self.sub_assets.all()
        )

        # Build result with labels in schema order
        result = []
        for type_key, type_def in schema.items():
            count = type_counts.get(type_key, 0)
            if count > 0:
                label = type_def.get("label_plural", type_def.get("label", type_key))
                result.append((label, count))

        return result

    def transfer_to(self, new_holder, user, battle=None):
        """Transfer this asset to a new holder and log the action

        Args:
            new_holder: The List that will hold this asset (can be None)
            user: The User performing the transfer (required)
            battle: Optional Battle to attach the logged action to
        """
        if not user:
            raise ValueError("User is required for asset transfers")

        old_holder = self.holder
        self.holder = new_holder
        self.save_with_user(user=user)

        # Create action log entry
        if old_holder or new_holder:
            old_name = old_holder.name if old_holder else "no one"
            new_name = new_holder.name if new_holder else "no one"
            description = f"{self.asset_type.name_singular} Transfer: {self.name} transferred from {old_name} to {new_name}"

            CampaignAction.objects.create(
                campaign=self.asset_type.campaign,
                user=user,
                list=new_holder,
                battle=battle,
                description=description,
                dice_count=0,
                owner=user,
            )


class CampaignResourceType(AppBase):
    list_resources: RelatedManager[CampaignListResource]
    """Type of resource tracked in a campaign (e.g., Meat, Ammo, Credits)"""

    DEFAULT_NAME = "Reputation"

    campaign = models.ForeignKey(
        Campaign,
        on_delete=models.CASCADE,
        related_name="resource_types",
        help_text="The campaign this resource type belongs to",
    )
    name = models.CharField(
        max_length=100,
        help_text="Name of the resource (e.g., 'Meat', 'Credits')",
        validators=[validators.MinLengthValidator(1)],
    )
    description = models.TextField(
        blank=True,
        help_text="Description of this resource type",
    )
    default_amount = models.PositiveIntegerField(
        default=0,
        help_text="Default amount allocated to each list when campaign starts",
    )
    can_go_negative = models.BooleanField(
        default=False,
        help_text="This resource can have a negative amount.",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campaign Resource Type"
        verbose_name_plural = "Campaign Resource Types"
        unique_together = [("campaign", "name")]
        ordering = ["name"]

    def __str__(self):
        return f"{self.campaign.name} - {self.name}"

    @classmethod
    def is_reputation_name(cls, name):
        return bool(name) and name.lower() == cls.DEFAULT_NAME.lower()

    def is_default_reputation(self):
        return self.is_reputation_name(self.name)

    def allows_negative_amounts(self):
        return self.can_go_negative and not self.is_default_reputation()

    def current_lists_have_negative_amount(self):
        # Use the resource row's campaign, not the type's. An admin save that
        # moves the type would otherwise hide a live negative on the old campaign.
        still_in_that_campaign = Campaign.lists.through.objects.filter(
            campaign_id=models.OuterRef("campaign_id"),
            list_id=models.OuterRef("list_id"),
        )
        return (
            self.list_resources.filter(amount__lt=0)
            .filter(models.Exists(still_in_that_campaign))
            .exists()
        )

    def clean(self):
        super().clean()
        if self.is_default_reputation() and self.can_go_negative:
            raise ValidationError(
                {"can_go_negative": "Reputation cannot go below zero."}
            )
        if (
            self.pk
            and not self.can_go_negative
            and type(self).objects.filter(pk=self.pk, can_go_negative=True).exists()
            and self.current_lists_have_negative_amount()
        ):
            raise ValidationError(
                {
                    "can_go_negative": (
                        "You cannot turn this off while a gang has a negative amount. "
                        "Bring every gang's amount to zero or above first."
                    )
                }
            )


class CampaignListResource(AppBase):
    """Tracks the amount of a resource that a list has in a campaign"""

    campaign = models.ForeignKey(
        Campaign,
        on_delete=models.CASCADE,
        related_name="list_resources",
        help_text="The campaign this resource belongs to",
    )
    resource_type = models.ForeignKey(
        CampaignResourceType,
        on_delete=models.CASCADE,
        related_name="list_resources",
        help_text="The type of resource",
    )
    list = models.ForeignKey(
        "List",
        on_delete=models.CASCADE,
        related_name="campaign_resources",
        help_text="The list that has this resource",
    )
    amount = models.IntegerField(
        default=0,
        help_text="Current amount of this resource",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campaign List Resource"
        verbose_name_plural = "Campaign List Resources"
        unique_together = [("campaign", "resource_type", "list")]
        ordering = ["resource_type__name", "list__name"]

    def __str__(self):
        return f"{self.list.name} - {self.resource_type.name}: {self.amount}"

    def would_go_below_floor(self, new_amount):
        """True if ``new_amount`` is below zero and this type cannot go negative."""
        return (
            new_amount is not None
            and new_amount < 0
            and not self.resource_type.allows_negative_amounts()
        )

    def clean(self):
        super().clean()
        if not self.resource_type_id:
            return
        if self.would_go_below_floor(self.amount):
            raise ValidationError(
                {"amount": f"Cannot reduce {self.resource_type.name} below zero."}
            )

    def modify_amount(self, modification, user, battle=None):
        """Modify the resource amount and log the action

        Args:
            modification: Integer amount to add (positive) or subtract (negative)
            user: The User performing the modification
            battle: Optional Battle to attach the logged action to

        Raises:
            ValueError: If the type cannot go negative and the change
                would take the amount below zero
        """
        if not user:
            raise ValueError("User is required for resource modifications")

        new_amount = self.amount + modification
        if self.would_go_below_floor(new_amount):
            raise ValueError(
                f"Cannot reduce {self.resource_type.name} below zero. Current: {self.amount}, Attempted change: {modification}"
            )

        self.amount = new_amount
        self.save_with_user(user=user)

        # Create action log entry
        if modification > 0:
            action = f"gained {modification}"
        else:
            action = f"lost {abs(modification)}"

        description = f"{self.resource_type.name} Update: {self.list.name} {action} {self.resource_type.name} (new total: {new_amount})"

        CampaignAction.objects.create(
            campaign=self.campaign,
            user=user,
            list=self.list,
            battle=battle,
            description=description,
            dice_count=0,
            owner=user,
        )


class CampaignSubAsset(AppBase):
    """A sub-asset belonging to a campaign asset (e.g., Structure in a Settlement)"""

    parent_asset = models.ForeignKey(
        CampaignAsset,
        on_delete=models.CASCADE,
        related_name="sub_assets",
        help_text="The parent asset this sub-asset belongs to",
        db_index=True,
    )
    sub_asset_type = models.CharField(
        max_length=100,
        help_text="Type of sub-asset (key in parent asset type's sub_asset_schema)",
        validators=[validators.MinLengthValidator(1)],
        db_index=True,
    )
    name = models.CharField(
        max_length=200,
        help_text="Name of the sub-asset (e.g., 'Generator Hall')",
        validators=[validators.MinLengthValidator(1)],
    )
    properties = models.JSONField(
        default=dict,
        blank=True,
        help_text="Custom properties for this sub-asset based on schema",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campaign Sub-Asset"
        verbose_name_plural = "Campaign Sub-Assets"
        ordering = ["sub_asset_type", "name"]

    def __str__(self):
        return f"{self.name} ({self.sub_asset_type})"

    @property
    def schema_definition(self):
        """Get the schema definition for this sub-asset type from parent asset type"""
        sub_asset_schemas = self.parent_asset.asset_type.sub_asset_schema or {}
        return sub_asset_schemas.get(self.sub_asset_type, {})

    @property
    def type_label(self):
        """Get the display label for this sub-asset type"""
        return self.schema_definition.get("label", self.sub_asset_type)

    @property
    def properties_with_labels(self):
        """Return properties as list of (label, value) tuples using schema"""
        if not self.properties:
            return []

        schema_def = self.schema_definition
        property_schema = schema_def.get("property_schema", [])

        schema_lookup = {}
        for prop in property_schema:
            key = prop.get("key", "")
            label = prop.get("label", key)
            if key:
                schema_lookup[key] = label

        # Skip keys no longer in the schema
        result = []
        for key, value in self.properties.items():
            if value and key in schema_lookup:
                result.append((schema_lookup[key], value))
        return result


class CampaignAttributeType(AppBase):
    values: RelatedManager[CampaignAttributeValue]
    """Type of attribute for campaign lists (e.g., Faction, Team, Alliance)"""

    campaign = models.ForeignKey(
        Campaign,
        on_delete=models.CASCADE,
        related_name="attribute_types",
        help_text="The campaign this attribute type belongs to",
    )
    name = models.CharField(
        max_length=100,
        help_text="Name of the attribute (e.g., 'Faction', 'Team', 'Alliance')",
        validators=[validators.MinLengthValidator(1)],
    )
    description = models.TextField(
        blank=True,
        help_text="Description of this attribute type",
    )
    is_single_select = models.BooleanField(
        default=True,
        help_text="If True, gangs can select only one value. If False, multiple values allowed.",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campaign Attribute Type"
        verbose_name_plural = "Campaign Attribute Types"
        unique_together = [("campaign", "name")]
        ordering = ["name"]

    def __str__(self):
        select_type = "single-select" if self.is_single_select else "multi-select"
        return f"{self.campaign.name} - {self.name} ({select_type})"


class CampaignAttributeValue(AppBase):
    list_assignments: RelatedManager[CampaignListAttributeAssignment]
    """Value for a campaign attribute type (e.g., 'Order', 'Chaos' for Faction)"""

    attribute_type = models.ForeignKey(
        CampaignAttributeType,
        on_delete=models.CASCADE,
        related_name="values",
        help_text="The attribute type this value belongs to",
    )
    name = models.CharField(
        max_length=100,
        help_text="Name of the value (e.g., 'Order', 'Chaos', 'Team Alpha')",
        validators=[validators.MinLengthValidator(1)],
    )
    description = models.TextField(
        blank=True,
        help_text="Optional description of this value",
    )
    colour = models.CharField(
        max_length=7,
        blank=True,
        help_text="Optional hex colour code (e.g., '#FF5733') for visual identification",
        validators=[
            validators.RegexValidator(
                regex=r"^#([A-Fa-f0-9]{6}|[A-Fa-f0-9]{3})$",
                message="Enter a valid hex colour code (e.g., '#FF5733')",
            )
        ],
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campaign Attribute Value"
        verbose_name_plural = "Campaign Attribute Values"
        unique_together = [("attribute_type", "name")]
        ordering = ["attribute_type__name", "name"]

    def __str__(self):
        return f"{self.attribute_type.name}: {self.name}"


class CampaignListAttributeAssignment(AppBase):
    """Links a list to a campaign attribute value"""

    campaign = models.ForeignKey(
        Campaign,
        on_delete=models.CASCADE,
        related_name="list_attribute_assignments",
        help_text="The campaign this assignment belongs to",
    )
    attribute_value = models.ForeignKey(
        CampaignAttributeValue,
        on_delete=models.CASCADE,
        related_name="list_assignments",
        help_text="The attribute value assigned",
    )
    list = models.ForeignKey(
        "List",
        on_delete=models.CASCADE,
        related_name="campaign_attribute_assignments",
        help_text="The list this attribute is assigned to",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campaign List Attribute Assignment"
        verbose_name_plural = "Campaign List Attribute Assignments"
        unique_together = [("campaign", "attribute_value", "list")]
        ordering = ["attribute_value__attribute_type__name", "list__name"]

    def __str__(self):
        return f"{self.list.name} - {self.attribute_value.attribute_type.name}: {self.attribute_value.name}"

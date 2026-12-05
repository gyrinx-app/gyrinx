"""
Business logic handlers for equipment purchase operations.

These handlers extract the core business logic from views, making them
directly testable without HTTP machinery. All handlers are transactional
and raise ValidationError on failure.
"""

from dataclasses import dataclass

from django.db import transaction

from gyrinx.tracing import traced
from n23.content.models import (
    ContentEquipmentUpgrade,
    ContentWeaponAccessory,
    ContentWeaponProfile,
    VirtualWeaponProfile,
)
from n23.core.cost.pinning import pin_assignment
from n23.core.cost.propagation import Delta, propagate_from_assignment
from n23.core.handlers.equipment.deltas import component_delta
from n23.core.models.action import ListAction, ListActionType
from n23.core.models.campaign import CampaignAction
from n23.core.models.list import (
    List,
    ListFighter,
    ListFighterEquipmentAssignment,
)


@dataclass
class EquipmentPurchaseResult:
    """Result of a successful equipment purchase."""

    assignment: ListFighterEquipmentAssignment
    total_cost: int
    description: str
    list_action: ListAction
    campaign_action: CampaignAction | None


@dataclass
class AccessoryPurchaseResult:
    """Result of a successful weapon accessory purchase."""

    assignment: ListFighterEquipmentAssignment
    accessory_cost: int
    description: str
    list_action: ListAction
    campaign_action: CampaignAction | None


@dataclass
class WeaponProfilePurchaseResult:
    """Result of a successful weapon profile purchase."""

    assignment: ListFighterEquipmentAssignment
    profile_cost: int
    description: str
    list_action: ListAction
    campaign_action: CampaignAction | None


@dataclass
class EquipmentUpgradeResult:
    """Result of a successful equipment upgrade change."""

    assignment: ListFighterEquipmentAssignment
    cost_difference: int
    description: str
    list_action: ListAction
    campaign_action: CampaignAction | None


@traced("handle_equipment_purchase")
@transaction.atomic
def handle_equipment_purchase(
    *,
    user,
    lst: List,
    fighter: ListFighter,
    assignment: ListFighterEquipmentAssignment,
) -> EquipmentPurchaseResult:
    """
    Handle the purchase of equipment for a fighter.

    This handler performs the following operations atomically:
    1. Saves the assignment and M2M relationships
    2. Calculates total cost including profiles, accessories, and upgrades
    3. Spends credits if in campaign mode
    4. Creates CampaignAction if in campaign mode
    5. Creates ListAction to track the purchase

    Args:
        user: The user making the purchase
        lst: The list the fighter belongs to
        fighter: The fighter receiving the equipment
        assignment: The equipment assignment (must be saved with form.save() before calling)

    Returns:
        EquipmentPurchaseResult with assignment, cost, description, and actions

    Raises:
        ValidationError: If the purchase cannot be completed (e.g., insufficient credits)
    """
    # Refetch to get the full cost including profiles, accessories, and upgrades
    assignment.refresh_from_db()
    # Acquisition writes the receipt (#1826 Phase 7): pin the base and every
    # component at their resolved prices. Value-neutral — the cost_int()
    # below reads back exactly the amounts just pinned.
    pin_assignment(assignment)
    total_cost = assignment.cost_int()

    # Build these beforehand so we get the credit values right
    is_stash = fighter.is_stash
    la_args = dict(
        rating_delta=total_cost if not is_stash else 0,
        stash_delta=total_cost if is_stash else 0,
        credits_delta=-total_cost if lst.is_campaign_mode else 0,
        rating_before=lst.rating_current,
        stash_before=lst.stash_current,
        credits_before=lst.credits_current,
    )

    # Handle credit spending for campaign mode
    campaign_action = None
    if lst.is_campaign_mode:
        if total_cost < 0:
            # Negative cost = credit gain
            description = f"Gained {abs(total_cost)}¢ from {assignment.content_equipment.name} for {fighter.name}"
        else:
            description = f"Bought {assignment.content_equipment.name} for {fighter.name} ({total_cost}¢)"
        lst.spend_credits(
            total_cost,
            description=f"Buying {assignment.content_equipment.name}",
        )

        # Create campaign action
        campaign_action = CampaignAction.objects.create(
            user=user,
            owner=user,
            campaign=lst.campaign,
            list=lst,
            description=description,
            outcome=f"Credits remaining: {lst.credits_current}¢",
        )
    else:
        description = f"Added {assignment.content_equipment.name} to {fighter.name} ({total_cost}¢)"

    propagate_from_assignment(assignment, Delta(delta=total_cost, list=lst))

    # Create list action
    list_action = lst.create_action(
        user=user,
        action_type=ListActionType.ADD_EQUIPMENT,
        subject_app="core",
        subject_type="ListFighterEquipmentAssignment",
        subject_id=assignment.id,
        description=description,
        list_fighter=fighter,
        list_fighter_equipment_assignment=assignment,
        **la_args,
    )

    return EquipmentPurchaseResult(
        assignment=assignment,
        total_cost=total_cost,
        description=description,
        list_action=list_action,
        campaign_action=campaign_action,
    )


@traced("handle_accessory_purchase")
@transaction.atomic
def handle_accessory_purchase(
    *,
    user,
    lst: List,
    fighter: ListFighter,
    assignment: ListFighterEquipmentAssignment,
    accessory: ContentWeaponAccessory,
) -> AccessoryPurchaseResult:
    """
    Handle the purchase of a weapon accessory for an equipment assignment.

    This handler performs the following operations atomically:
    1. Calculates the cost of the accessory
    2. Spends credits if in campaign mode
    3. Creates CampaignAction if in campaign mode
    4. Adds the accessory to the assignment
    5. Creates ListAction to track the purchase

    Args:
        user: The user making the purchase
        lst: The list the fighter belongs to
        fighter: The fighter whose equipment is being upgraded
        assignment: The equipment assignment to add the accessory to
        accessory: The weapon accessory to add

    Returns:
        AccessoryPurchaseResult with assignment, cost, description, and actions

    Raises:
        ValidationError: If the purchase cannot be completed (e.g., insufficient credits)
    """
    # Calculate the cost of this accessory
    accessory_cost = assignment.accessory_cost_int(accessory)

    # Book delta is 0 when a total_cost_override pins the assignment (#1925);
    # the credits charge below stays at the accessory's real cost.
    book_delta = component_delta(assignment, accessory_cost)

    # Build these beforehand so we get the credit values right
    is_stash = fighter.is_stash
    la_args = dict(
        rating_delta=book_delta if not is_stash else 0,
        stash_delta=book_delta if is_stash else 0,
        credits_delta=-accessory_cost if lst.is_campaign_mode else 0,
        rating_before=lst.rating_current,
        stash_before=lst.stash_current,
        credits_before=lst.credits_current,
    )

    # Handle credit spending for campaign mode
    campaign_action = None
    if lst.is_campaign_mode:
        lst.spend_credits(accessory_cost, description=f"Buying {accessory.name}")

        # Create campaign action
        campaign_action = CampaignAction.objects.create(
            user=user,
            owner=user,
            campaign=lst.campaign,
            list=lst,
            description=f"Bought {accessory.name} for {assignment.content_equipment.name} on {fighter.name} ({accessory_cost}¢)",
            outcome=f"Credits remaining: {lst.credits_current}¢",
        )

    # Add the accessory to the assignment
    assignment.weapon_accessories_field.add(accessory)
    # Receipt for the new accessory row (#1826 Phase 7); existing pins untouched.
    pin_assignment(assignment)

    description = f"Bought {accessory.name} for {assignment.content_equipment.name} on {fighter.name} ({accessory_cost}¢)"

    propagate_from_assignment(assignment, Delta(delta=book_delta, list=lst))

    # Create ListAction to track the accessory addition
    list_action = lst.create_action(
        user=user,
        action_type=ListActionType.UPDATE_EQUIPMENT,
        subject_app="core",
        subject_type="ListFighterEquipmentAssignment",
        subject_id=assignment.id,
        description=description,
        list_fighter_equipment_assignment=assignment,
        **la_args,
    )

    return AccessoryPurchaseResult(
        assignment=assignment,
        accessory_cost=accessory_cost,
        description=description,
        list_action=list_action,
        campaign_action=campaign_action,
    )


@traced("handle_weapon_profile_purchase")
@transaction.atomic
def handle_weapon_profile_purchase(
    *,
    user,
    lst: List,
    fighter: ListFighter,
    assignment: ListFighterEquipmentAssignment,
    profile: ContentWeaponProfile,
) -> WeaponProfilePurchaseResult:
    """
    Handle the purchase of a weapon profile for an equipment assignment.

    This handler performs the following operations atomically:
    1. Calculates the cost of the profile
    2. Spends credits if in campaign mode
    3. Creates CampaignAction if in campaign mode
    4. Adds the profile to the assignment
    5. Creates ListAction to track the purchase

    Args:
        user: The user making the purchase
        lst: The list the fighter belongs to
        fighter: The fighter whose equipment is being upgraded
        assignment: The equipment assignment to add the profile to
        profile: The weapon profile to add

    Returns:
        WeaponProfilePurchaseResult with assignment, cost, description, and actions

    Raises:
        ValidationError: If the purchase cannot be completed (e.g., insufficient credits)
    """
    # Calculate the cost of this profile
    virtual_profile = VirtualWeaponProfile(profile=profile)
    profile_cost = assignment.profile_cost_int(virtual_profile)

    # Book delta is 0 when a total_cost_override pins the assignment (#1925).
    book_delta = component_delta(assignment, profile_cost)

    # Build these beforehand so we get the credit values right
    is_stash = fighter.is_stash
    la_args = dict(
        rating_delta=book_delta if not is_stash else 0,
        stash_delta=book_delta if is_stash else 0,
        credits_delta=-profile_cost if lst.is_campaign_mode else 0,
        rating_before=lst.rating_current,
        stash_before=lst.stash_current,
        credits_before=lst.credits_current,
    )

    # Handle credit spending for campaign mode
    campaign_action = None
    if lst.is_campaign_mode:
        lst.spend_credits(profile_cost, description=f"Buying {profile.name}")

        # Create campaign action
        campaign_action = CampaignAction.objects.create(
            user=user,
            owner=user,
            campaign=lst.campaign,
            list=lst,
            description=f"Bought {profile.name} for {assignment.content_equipment.name} on {fighter.name} ({profile_cost}¢)",
            outcome=f"Credits remaining: {lst.credits_current}¢",
        )

    # Add the profile to the assignment
    assignment.weapon_profiles_field.add(profile)
    # Receipt for the new profile row (#1826 Phase 7); existing pins untouched.
    pin_assignment(assignment)

    description = f"Bought {profile.name} for {assignment.content_equipment.name} on {fighter.name} ({profile_cost}¢)"

    propagate_from_assignment(assignment, Delta(delta=book_delta, list=lst))

    # Create ListAction to track the profile addition
    list_action = lst.create_action(
        user=user,
        action_type=ListActionType.UPDATE_EQUIPMENT,
        subject_app="core",
        subject_type="ListFighterEquipmentAssignment",
        subject_id=assignment.id,
        description=description,
        list_fighter_equipment_assignment=assignment,
        **la_args,
    )

    return WeaponProfilePurchaseResult(
        assignment=assignment,
        profile_cost=profile_cost,
        description=description,
        list_action=list_action,
        campaign_action=campaign_action,
    )


@traced("handle_equipment_upgrade")
@transaction.atomic
def handle_equipment_upgrade(
    *,
    user,
    lst: List,
    fighter: ListFighter,
    assignment: ListFighterEquipmentAssignment,
    new_upgrades: list[ContentEquipmentUpgrade],
) -> EquipmentUpgradeResult:
    """
    Handle the change of equipment upgrades for an equipment assignment.

    This handler performs the following operations atomically:
    1. Calculates the cost difference between old and new upgrades
    2. Spends credits if in campaign mode and cost increased
    3. Creates CampaignAction if in campaign mode and cost increased
    4. Updates the assignment's upgrades
    5. Creates ListAction to track the change

    Args:
        user: The user making the change
        lst: The list the fighter belongs to
        fighter: The fighter whose equipment is being upgraded
        assignment: The equipment assignment to update
        new_upgrades: The new list of upgrades (can be empty to remove all)

    Returns:
        EquipmentUpgradeResult with assignment, cost difference, description, and actions

    Raises:
        ValidationError: If the purchase cannot be completed (e.g., insufficient credits)
    """
    # Get current upgrades cost
    old_upgrade_cost = assignment.upgrade_cost_int()

    # Calculate new upgrade cost
    new_upgrade_cost = (
        sum(assignment._upgrade_cost_with_override(u) for u in new_upgrades)
        if new_upgrades
        else 0
    )

    cost_difference = new_upgrade_cost - old_upgrade_cost

    # Determine if this involves credit changes:
    # - cost_difference > 0: spending credits (buying positive-cost upgrades)
    # - cost_difference < 0 AND new_upgrade_cost < 0: gaining credits (adding negative-cost upgrades)
    # - cost_difference < 0 AND just removing upgrades (new_upgrades empty or new_upgrade_cost >= 0): no credit change
    involves_credits = cost_difference > 0 or (
        cost_difference < 0 and new_upgrade_cost < 0
    )

    # Book delta is 0 when a total_cost_override pins the assignment (#1925);
    # the credits movement below stays at the real cost difference.
    book_delta = component_delta(assignment, cost_difference)

    # Build these beforehand so we get the credit values right
    is_stash = fighter.is_stash
    la_args = dict(
        rating_delta=book_delta if not is_stash else 0,
        stash_delta=book_delta if is_stash else 0,
        credits_delta=-cost_difference
        if lst.is_campaign_mode and involves_credits
        else 0,
        rating_before=lst.rating_current,
        stash_before=lst.stash_current,
        credits_before=lst.credits_current,
    )

    # Handle credit spending for campaign mode (only when credits are involved)
    campaign_action = None
    if lst.is_campaign_mode and involves_credits:
        if cost_difference < 0:
            spend_description = (
                f"Gaining credits from upgrades for {assignment.content_equipment.name}"
            )
        elif old_upgrade_cost < 0 and new_upgrade_cost >= 0:
            spend_description = f"Paying back credits for removed upgrades for {assignment.content_equipment.name}"
        else:
            spend_description = (
                f"Buying upgrades for {assignment.content_equipment.name}"
            )

        lst.spend_credits(
            cost_difference,
            description=spend_description,
        )

        # Create campaign action
        upgrade_names = ", ".join([u.name for u in new_upgrades])
        if cost_difference < 0:
            description_text = f"Gained {abs(cost_difference)}¢ from upgrades ({upgrade_names}) for {assignment.content_equipment.name} on {fighter.name}"
        else:
            description_text = f"Bought upgrades ({upgrade_names}) for {assignment.content_equipment.name} on {fighter.name} ({cost_difference}¢)"
        campaign_action = CampaignAction.objects.create(
            user=user,
            owner=user,
            campaign=lst.campaign,
            list=lst,
            description=description_text,
            outcome=f"Credits remaining: {lst.credits_current}¢",
        )

    # Update the upgrades. set() on the filtered relation leaves a
    # pack-scoped row in place when it is unchecked, so drop through rows
    # directly and keep the receipts on the ones that stay.
    wanted = {upgrade.pk for upgrade in new_upgrades}
    rows = list(assignment.upgrade_rows.all())
    drop = [row.pk for row in rows if row.contentequipmentupgrade_id not in wanted]
    have = {row.contentequipmentupgrade_id for row in rows}
    if drop:
        assignment.upgrade_rows.filter(pk__in=drop).delete()
    for upgrade in new_upgrades:
        if upgrade.pk not in have:
            assignment.upgrades_field.add(upgrade)
    # Receipts for the new upgrade rows (#1826 Phase 7); removed rows took
    # their pins with them.
    pin_assignment(assignment)

    # Create ListAction to track the upgrade change
    if new_upgrades:
        upgrade_names = ", ".join([u.name for u in new_upgrades])
        if cost_difference < 0:
            description = f"Gained {abs(cost_difference)}¢ from upgrades ({upgrade_names}) for {assignment.content_equipment.name} on {fighter.name}"
        else:
            description = f"Bought upgrades ({upgrade_names}) for {assignment.content_equipment.name} on {fighter.name} ({cost_difference}¢)"
    else:
        description = f"Removed upgrades from {assignment.content_equipment.name} on {fighter.name}"

    propagate_from_assignment(assignment, Delta(delta=book_delta, list=lst))

    list_action = lst.create_action(
        user=user,
        action_type=ListActionType.UPDATE_EQUIPMENT,
        subject_app="core",
        subject_type="ListFighterEquipmentAssignment",
        subject_id=assignment.id,
        description=description,
        list_fighter_equipment_assignment=assignment,
        **la_args,
    )

    return EquipmentUpgradeResult(
        assignment=assignment,
        cost_difference=cost_difference,
        description=description,
        list_action=list_action,
        campaign_action=campaign_action,
    )

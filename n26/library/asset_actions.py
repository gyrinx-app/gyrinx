"""Install two uses of the builder's campaign boon outcome."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from n26.library import authoring
from n26.library.action_builder import _choice
from n26.library.core_campaign import CAMPAIGN_TYPE
from n26.library.models import (
    Action,
    AssetType,
    Modifier,
    Outcome,
    Pickable,
    Picklist,
    Profile,
    ProfileType,
    Slot,
    SlotType,
    Subtype,
)
from n26.library.models.pack import ContentPack, get_default_pack
from n26.library.roll_tables import compile_boon
from n26.library.territory_table import TERRITORY

KEY = "boon-actions"
TITHE = "collect-tithe"
JUMP = "claim-jump"
HOUSE = "Imperial House"
ALLIANCE = "Alliance"
JUMPER = "Claim Jumper"


def _territory():
    return (
        AssetType.objects.in_default_pack()
        .selectable()
        .filter(
            campaign_type__name__iexact=CAMPAIGN_TYPE,
            campaign_type__archived=False,
            campaign_type__staged=False,
            label_singular__iexact=TERRITORY,
            ownership=AssetType.Ownership.HOLDING,
        )
        .select_related("campaign_type")
        .first()
    )


def _find(model, name):
    return model.objects.in_default_pack().filter(name__iexact=name).first()


def _available(row):
    return row and not row.archived and not row.staged


def foundation_modifiers():
    return Q(adds_assignable__action__foundation_key__in=[TITHE, JUMP]) | Q(
        adds_assignable__slot__name=ALLIANCE,
        adds_assignable__slot__slot_type__name=ALLIANCE,
    )


def check():
    kind = _territory()
    if not kind:
        return 0, 4
    actions = (
        Action.objects.in_default_pack()
        .selectable()
        .filter(
            foundation_key__in=[TITHE, JUMP],
            requires_ended_cycle=True,
            timing="post_cycle",
            outcomes__outcome__roll_for_result__results__boon_type=kind,
        )
        .distinct()
    )
    keys = set(actions.values_list("foundation_key", flat=True))
    house = _find(Pickable, HOUSE)
    jumper = _find(Profile, JUMPER)
    granted = 0
    if (
        TITHE in keys
        and _available(house)
        and house.modifiers.selectable()
        .filter(adds_assignable__action__foundation_key=TITHE)
        .exists()
        and kind.campaign_type.modifiers.selectable()
        .filter(adds_assignable__slot__picklist__members__pickable=house)
        .exists()
    ):
        granted += 1
    if (
        JUMP in keys
        and _available(jumper)
        and jumper.modifiers.selectable()
        .filter(adds_assignable__action__foundation_key=JUMP)
        .exists()
    ):
        granted += 1
    return len(keys) + granted, 4


def _action(kind, key, name, **spec):
    action = Action.objects.in_default_pack().filter(foundation_key=key).first()
    if action:
        if (
            not _available(action)
            or not action.requires_ended_cycle
            or action.timing != "post_cycle"
            or not action.outcomes.filter(
                outcome__roll_for_result__results__boon_type=kind
            ).exists()
        ):
            raise ValidationError(
                f"Review the existing {name} action before adding grants."
            )
        return action
    if _find(Action, name) or _find(Outcome, name):
        raise ValidationError(
            f"Review the existing {name} definition before installing this foundation."
        )
    table = compile_boon({"boonType": str(kind.pk), **spec}, _choice)
    outcome = authoring.create_outcome(name, table)
    action = authoring.create_action(
        name,
        "post_cycle",
        outcomes=[outcome],
        requires_ended_cycle=True,
        cycle_fighter_limit=1 if key == TITHE else None,
    )
    authoring.revise(action, foundation_key=key)
    return action


def _grant(carrier, name, target, item):
    if (
        carrier.modifiers.selectable()
        .filter(**{f"adds_assignable__{item._meta.model_name}": item})
        .exists()
    ):
        return
    grant = _find(Modifier, name)
    if grant:
        # A profile can be re-imported while its foundation grant survives.
        if (
            not _available(grant)
            or not grant.adds_assignable
            or getattr(grant.adds_assignable, item._meta.model_name) != item
        ):
            raise ValidationError(f"Review the existing {name} modifier.")
        authoring.attach_modifiers_to(carrier, [grant])
    else:
        authoring.modifier(name, target, authoring.ef_adds(item), attach_to=carrier)


def _alliance():
    slot = _find(Slot, ALLIANCE)
    house = _find(Pickable, HOUSE)
    if slot or house or _find(SlotType, ALLIANCE) or _find(Picklist, "Alliances"):
        if not (
            _available(slot)
            and _available(house)
            and slot.picklist.members.filter(pickable=house).exists()
        ):
            raise ValidationError(
                "Review the existing Alliance choices before adding the Imperial House."
            )
        return slot, house
    kind = authoring.create_slot_type(ALLIANCE, allows_repeats=False)
    house = authoring.create_pickable(HOUSE, kind)
    choices = authoring.create_picklist("Alliances", kind, members=[house])
    return authoring.create_slot(
        ALLIANCE, kind, choices, assigned_to="gang", min_picks=0, max_picks=1
    ), house


@transaction.atomic
def create():
    from n26.library.standard_content import _create_model_characteristics

    ContentPack.objects.select_for_update(no_key=True).get(pk=get_default_pack().pk)
    kind = _territory()
    if not kind:
        return
    tithe = _action(
        kind,
        TITHE,
        "Collect Tithe",
        boonSource="own",
        guidance="Choose the territory appointed by the Imperial House. It must have a battlefield effect.",
    )
    jump = _action(
        kind, JUMP, "Claim Jump", boonSource="opponent", boonDice="d6", threshold=5
    )
    slot, house = _alliance()
    _grant(
        kind.campaign_type,
        "Choose a campaign alliance",
        authoring.targets_gang_alone(),
        slot,
    )
    fighter = _find(ProfileType, "Fighter")
    if not fighter:
        _create_model_characteristics()
        fighter = _find(ProfileType, "Fighter")
    ranks = [
        _find(Subtype, name) or authoring.create_subtype(name)
        for name in ("Leader", "Champion")
    ]
    if not all(_available(row) for row in (fighter, *ranks)):
        raise ValidationError(
            "Make the Fighter profile type and Leader and Champion subtypes available."
        )
    _grant(
        house,
        "Collect Tithe for Imperial House allies",
        authoring.targets_every_model(
            authoring.is_profile_type(fighter), authoring.has_subtypes(*ranks)
        ),
        tithe,
    )
    jumper = _find(Profile, JUMPER)
    if _available(jumper):
        _grant(
            jumper, "Claim Jump for the Claim Jumper", authoring.targets_model(), jump
        )

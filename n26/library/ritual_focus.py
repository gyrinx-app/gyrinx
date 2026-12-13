"""Standard content for fighters volunteering as the focus of a ritual."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from n26.library import authoring
from n26.library.models import (
    Action,
    GangType,
    Modifier,
    Outcome,
    Pickable,
    ProfileType,
)

KEY = "ritual-focus"
NAME = "Ritual Focus"
OUTCOME = "Serve as the ritual focus"
CULT = "Chaos Helot Cult"
VARIANT = "Chaos Corrupted"


def _carriers():
    return (
        GangType.objects.in_default_pack()
        .filter(name__iexact=CULT, qualifier="")
        .first(),
        Pickable.objects.in_default_pack()
        .filter(name__iexact=VARIANT, slot_type__name__iexact="Variant", qualifier="")
        .first(),
    )


def _action():
    actions = Action.objects.in_default_pack()
    return (
        actions.filter(foundation_key=KEY).first()
        or actions.filter(name__iexact=NAME, qualifier="").first()
    )


def _grants(action, fighter):
    return Modifier.objects.in_default_pack().filter(
        adds_assignable__action=action,
        targets_miniature__reach="every_model",
        targets_miniature__is_profile_type__profile_types=fighter,
        targets_miniature__is_profile_type__negate=False,
    )


def foundation_modifiers():
    action = _action()
    fighter = ProfileType.objects.in_default_pack().filter(name="Fighter").first()
    if not action or action.foundation_key not in (None, KEY) or not fighter:
        return Q(pk__in=())
    result = Q(pk__in=())
    for carrier in _carriers():
        if carrier:
            result |= Q(
                pk__in=carrier.modifiers.filter(pk__in=_grants(action, fighter)).values(
                    "pk"
                )
            )
    return result


def _configured(action):
    return (
        action
        and action.foundation_key in (None, KEY)
        and not action.archived
        and not action.staged
        and action.timing == Action.Timing.POST_CYCLE
        and action.requires_ended_cycle
        and action.outcomes.filter(
            outcome__archived=False,
            outcome__staged=False,
            outcome__record_action__isnull=False,
        ).exists()
    )


def check():
    action = _action()
    if not _configured(action):
        return 0, 3
    fighter = (
        ProfileType.objects.in_default_pack()
        .selectable()
        .filter(name="Fighter")
        .first()
    )
    seeded = int(action.foundation_key == KEY)
    if not fighter:
        return seeded, 3
    grants = _grants(action, fighter).selectable()
    return seeded + sum(
        bool(
            carrier
            and not carrier.staged
            and not carrier.archived
            and carrier.modifiers.filter(pk__in=grants).exists()
        )
        for carrier in _carriers()
    ), 3


@transaction.atomic
def create():
    from n26.library.models.pack import ContentPack, get_default_pack
    from n26.library.standard_content import _create_model_characteristics

    # Serialise foundation installs while allowing unrelated foreign keys to the pack.
    ContentPack.objects.select_for_update(no_key=True).get(pk=get_default_pack().pk)
    action = _action()
    if not action:
        outcome = Outcome.objects.in_default_pack().filter(name__iexact=OUTCOME).first()
        if outcome and (
            outcome.archived or outcome.staged or not outcome.record_action_id
        ):
            raise ValidationError(
                "The existing ritual focus outcome uses a different definition."
            )
        outcome = outcome or authoring.create_outcome(
            OUTCOME,
            authoring.record_action(
                "The Leader’s ritual result determines what happens to this fighter."
            ),
        )
        action = authoring.create_action(
            NAME,
            "post_cycle",
            outcomes=[outcome],
            requires_ended_cycle=True,
            cycle_fighter_limit=1,
        )
    if not _configured(action):
        raise ValidationError(
            "The existing Ritual Focus action uses a different definition."
        )
    if action.foundation_key is None:
        authoring.revise(action, foundation_key=KEY)

    fighter = (
        ProfileType.objects.in_default_pack()
        .selectable()
        .filter(name="Fighter")
        .first()
    )
    if not fighter:
        _create_model_characteristics()
        fighter = ProfileType.objects.in_default_pack().get(name="Fighter")
        if fighter.staged or fighter.archived:
            raise ValidationError(
                "Make the Fighter profile type available before creating the Ritual Focus grants."
            )
    cult, variant = _carriers()
    if not cult:
        cult = authoring.create_gang_type(CULT)
    grants = _grants(action, fighter)
    for carrier in (cult, variant):
        if (
            carrier
            and not carrier.staged
            and not carrier.archived
            and not carrier.modifiers.filter(pk__in=grants).exists()
        ):
            name = f"{NAME} for {carrier}"
            if Modifier.objects.in_default_pack().filter(name__iexact=name).exists():
                raise ValidationError(
                    f"The existing {name} modifier uses a different definition."
                )
            authoring.modifier(
                name,
                authoring.targets_every_model(authoring.is_profile_type(fighter)),
                authoring.ef_adds(action),
                attach_to=carrier,
            )

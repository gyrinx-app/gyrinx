"""Read gang grants and propose changes for the host report or cycle.

The caller checks participation and target revisions, persists the accepted
definition and faces, and applies the result under its own operation lock.
A preview never spends a fighter action, writes a change or rolls new dice.
"""

from dataclasses import dataclass

from django.core.exceptions import ValidationError

from n26.core.action_dice import ActionDice, checked_total
from n26.core.card import build_gang_card, build_modifier_index, carriers
from n26.core.effects import compute_gang
from n26.core.operations import LibraryError, Refusal
from n26.core.rolled_results import resolve as resolve_band
from n26.core.select import HasStatus
from n26.core.status import Status
from n26.library.gang_action_content import definition, with_definitions
from n26.library.models import Action, Dice, GangActionOptions, GangChange


@dataclass(frozen=True)
class Grant:
    source_id: str
    action_id: str
    definition: dict


@dataclass(frozen=True)
class Result:
    name: str
    faces: tuple[int, ...] = ()
    total: int = 0
    due: int = 0
    credits: int = 0
    status: str | None = None
    reminder: bool = False
    skipped: bool = False


def grants(gang, timing=None, *, card=None):
    """Return the surviving grants anchored to stored assignments on this gang."""
    if card is None:
        card = build_gang_card(gang, with_statlines=False)
    if card.acquired is None:
        compute_gang(card, build_modifier_index(carriers(card)))
    sources = {
        (item.root_key, item.thing.pk)
        for item in card.acquired
        if (
            isinstance(item.thing, Action)
            and item.thing.subject == Action.Subject.GANG
            and item.root_key is not None
            and (timing is None or item.thing.timing == timing)
        )
    }
    if not sources:
        return []
    actions = Action.objects.filter(pk__in={key for _, key in sources})
    try:
        terms = {action.pk: definition(action) for action in with_definitions(actions)}
    except ValidationError as error:
        raise LibraryError(error.messages[0]) from error
    return [Grant(str(root), str(key), terms[key]) for root, key in sorted(sources)]


def applies(definition, *, result=None, participant_roles=(), enemy_leader_out=False):
    """Draws and unknown results satisfy neither a win nor a loss."""
    role = definition["participantRole"]
    if role and role not in {str(key) for key in participant_roles}:
        return False
    condition = definition["condition"]
    conditions = GangActionOptions.Condition
    if condition == conditions.ENEMY_LEADER_OUT:
        return enemy_leader_out is True
    if condition in (conditions.WON, conditions.LOST):
        return result == condition
    return condition == conditions.ALWAYS


def eligible(definition, fighter, *, participated=False, roles=()):
    """A restricted role can receive a gang result without taking an action."""
    role = definition["targetRole"]
    if role and role not in {str(key) for key in roles}:
        return False
    if definition["target"] == GangActionOptions.Target.RECOVERING:
        return HasStatus(Status.RECOVERY).matches(fighter)
    if definition["target"] == GangActionOptions.Target.PARTICIPANT:
        return participated and HasStatus(Status.ACTIVE).matches(fighter)
    return False


def roll_faces(definition) -> list[int]:
    """Generate once for a stored draft. Review and correction use resolve()."""
    dice = definition["dice"]
    if not dice:
        return []
    if dice == "2d3":
        return [Dice.roll(Dice.D3), Dice.roll(Dice.D3)]
    total, faces = ActionDice().roll(dice)
    return list(faces or [total])


def resolve(definition, *, faces=(), gross=0, skip=False):
    """Propose a result against the remaining gross earnings for this report."""
    if type(gross) is not int or gross < 0:
        raise Refusal("Enter battle earnings of zero or more.")
    if type(skip) is not bool or not isinstance(faces, (list, tuple)):
        raise Refusal("Check the result for this gang action.")
    if skip:
        if not definition["optional"] or faces:
            raise Refusal("Only an optional action without a roll can be skipped.")
        return Result("Skipped", skipped=True)
    dice = definition["dice"]
    if not dice and faces:
        raise Refusal("This action does not use dice.")
    total = checked_total(dice, faces) if dice else 0
    band, _ = resolve_band(definition["results"], total, total)
    changes = band["changes"]
    credits = due = 0
    status = None
    reminder = False
    for change in changes:
        amount = change["amount"] * (total if dice else 1)
        match change["kind"]:
            case GangChange.Kind.PAY:
                due += amount
                paid = min(amount, gross)
                credits -= paid
                gross -= paid
            case GangChange.Kind.CREDITS:
                credits += amount
            case GangChange.Kind.RECOVER:
                status = Status.ACTIVE
            case GangChange.Kind.RECOVERY:
                status = Status.RECOVERY
            case GangChange.Kind.REMINDER:
                reminder = True
            case _:
                raise LibraryError("Unknown change in a gang action.")
    return Result(band["name"], tuple(faces), total, due, credits, status, reminder)

"""Review disjoint purchases together and apply the confirmed selection once."""

from n26.core.departure import apply_departure, departures_for
from n26.core.departure_display import review_for
from n26.core.gang_sheet_changes import SheetChanged, review_signature
from n26.core.models import Assignment
from n26.core.operations import Refusal
from n26.core.owned_actions import refunded_credits
from n26.core.status import Status


def removal_choices(data):
    actions = [
        (key, kind) for kind in ("refund", "delete") for key in data.getlist(kind)
    ]
    ids = {key for key, _ in actions}
    stash = data.getlist("stash")
    if (
        len(actions) != len(ids)
        or len(stash) != len(set(stash))
        or not set(stash) <= ids
    ):
        raise Refusal("Choose one action for each model.")
    return [(key, kind, "stash" if key in stash else "with") for key, kind in actions]


def _amount(gang, kind, refund):
    paid, points = refund
    return [refunded_credits(gang, paid), points] if kind == "refund" else [0, 0]


def review_selection(gang, members, choices, *, confirmation=None):
    roster = {str(member.pk): member for member in members}
    selected = []
    for key, _, _ in choices:
        member = roster.get(key)
        if (
            member is None
            or member.status == Status.DEAD
            or (member.owned_by and str(member.owned_by.pk) in roster)
        ):
            raise Refusal("Select models from this roster, with their pets.")
        # All the memberships came from this gang's roster query.
        member.membership.gang = gang
        selected.append(member)

    departures = departures_for(gang, selected)
    covered = set()
    for departure in departures:
        ids = {item.pk for item in departure.covered}
        if covered & ids:
            raise Refusal(
                "Those models share a purchase. Choose just one model from that purchase."
            )
        covered.update(ids)
    labels = {
        held.pk: held
        for held in Assignment.with_assignables(
            Assignment.objects.filter(
                pk__in={item.pk for departure in departures for item in departure.roots}
            )
        )
    }
    rows = []
    facts = []
    commands = []
    for model, departure, (key, kind, kit) in zip(
        selected, departures, choices, strict=True
    ):
        review, revision = review_for(model, kind, departure, loaded=labels)
        rows.append(
            {
                **review,
                "id": key,
                "returned": _amount(gang, kind, departure.refund),
                "withStash": _amount(gang, kind, departure.stash_refund),
            }
        )
        facts.append((key, kind, model.status_revision, revision))
        commands.append((model, departure, kind, kit))
    signature = review_signature(gang, "card-departures", facts, gang.credits_unlimited)
    # A stale review must offer a reload even if the selected kit has gone.
    if confirmation is not None and signature != confirmation:
        raise SheetChanged(
            "The selected models or their equipment changed. Reload the roster to review them again."
        )
    for row, (model, departure, kind, kit) in zip(rows, commands, strict=True):
        if row["kind"] != kind:
            raise Refusal(
                f"{model.name} has no trade points to refund. Choose Delete to remove this model."
            )
        if kit == "stash" and not departure.stashable:
            raise Refusal(f"{model.name} has no equipment to move to the stash.")
    return {"rows": rows, "confirmation": signature}, commands


def apply_selection(op, gang, members, choices, confirmation):
    _, commands = review_selection(
        gang, members, choices, confirmation=confirmation or ""
    )
    for model, departure, kind, kit in commands:
        apply_departure(op, model, departure, kind, kit)

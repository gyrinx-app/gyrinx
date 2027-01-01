"""The purchase and models removed through a model's Delete or Refund action.

A generated model has no independent purchase. Its departure starts at the
assignment that brought it in, including hidden parts of that assignment.
Separately bought kit on every departing model is included as well.
"""

from collections import defaultdict
from dataclasses import dataclass

from django.db.models import Exists, OuterRef

from n26.core.hire_policy import recruitment_roles
from n26.core.models import Assignment, Miniature
from n26.core.operations import Refusal


@dataclass(frozen=True)
class Departure:
    anchor: Assignment
    models: tuple[Miniature, ...]
    covered: tuple[Assignment, ...]
    after_stash: frozenset
    roots: tuple[Assignment, ...]
    stashable: tuple[Assignment, ...]
    refund: tuple[int, int]
    stash_refund: tuple[int, int]


def _protected_roles(gang):
    """Only a role chosen on the membership's own slot restricts departure."""
    return recruitment_roles(gang).filter(pickable__hire_policy__prevent_departure=True)


def protected_model_ids(gang):
    if not _protected_roles(gang).exists():
        return set()
    assignments, members, walk, _ = _departure_graph(gang)
    protected = {pk for pk, model in members.items() if model.protected}
    blocked = set()
    if protected:
        for model in members.values():
            try:
                anchor = _purchase_anchor(gang, model, assignments, members)
            except Refusal:
                blocked.add(str(model.pk))
                continue
            if protected.intersection(walk(anchor.pk, with_kit=True)):
                blocked.add(str(model.pk))
    return blocked


def _departure_graph(gang):
    """Load the roster and purchases once, including kit on generated models."""
    assignments = {
        held.pk: held
        for held in Assignment.objects.filter(
            gang_root=gang, archived=False
        ).select_related("ledger_entry")
    }
    members = {
        model.membership_id: model
        for model in Miniature.objects.filter(
            membership__gang=gang, membership__archived=False
        )
        .annotate(
            protected=Exists(_protected_roles(gang).filter(miniature_id=OuterRef("pk")))
        )
        .only("id", "name", "membership_id")
    }
    dependants = defaultdict(set)
    kit = defaultdict(set)
    for held in assignments.values():
        for parent_id in (held.parent_id, held.caused_by_id):
            if parent_id in assignments:
                dependants[parent_id].add(held.pk)
        if held.miniature_id and held.parent_id is None:
            kit[held.miniature_id].add(held.pk)

    def walk(start, *, with_kit=False, keeping=frozenset()):
        found = set()
        pending = [start]
        while pending:
            pk = pending.pop()
            if pk in found:
                continue
            found.add(pk)
            pending.extend(dependants[pk])
            if with_kit and (model := members.get(pk)) is not None:
                pending.extend(kit[model.pk] - keeping)
        return found

    def refund_of(pks):
        credits = points = 0
        for pk in pks:
            entry = getattr(assignments[pk], "ledger_entry", None)
            if entry is not None:
                credits += entry.paid
                points += entry.trade_points
        return credits, points

    return assignments, members, walk, refund_of


def _purchase_anchor(gang, miniature, assignments, members):
    # Never cross a membership or the gang's founding to remove a pet.
    anchor = assignments.get(miniature.membership_id)
    if anchor is None:
        raise Refusal(f"{miniature.name} has already left the roster.")
    while anchor.caused_by_id is not None:
        cause = assignments.get(anchor.caused_by_id)
        if cause is None or cause.pk == gang.founding_id or cause.pk in members:
            if anchor.pk == miniature.membership_id:
                raise Refusal(
                    f"You cannot remove {miniature.name} on its own. "
                    "Remove the assignment that brought it into the gang."
                )
            break
        anchor = cause

    return anchor


def trade_point_refund_ids(gang):
    """Return model IDs eligible for Refund on an unlimited-credit gang."""
    if not Assignment.objects.filter(
        gang_root=gang, archived=False, ledger_entry__trade_points__gt=0
    ).exists():
        return set()

    assignments, members, walk, refund_of = _departure_graph(gang)
    eligible = set()
    for model in members.values():
        try:
            anchor = _purchase_anchor(gang, model, assignments, members)
        except Refusal:
            continue
        if refund_of(walk(anchor.pk, with_kit=True))[1] > 0:
            eligible.add(str(model.pk))
    return eligible


def departures_for(gang, miniatures):
    """Build one purchase graph for a selection from the same gang."""
    graph = _departure_graph(gang)
    return [_departure(gang, miniature, graph) for miniature in miniatures]


def departure_for(miniature):
    """Prepare the same departure for its confirmation and its operation."""
    return departures_for(miniature.gang, [miniature])[0]


def _departure(gang, miniature, graph):
    assignments, members, walk, refund_of = graph
    anchor = _purchase_anchor(gang, miniature, assignments, members)
    covered = walk(anchor.pk, with_kit=True)
    if any(members[pk].protected for pk in members.keys() & covered):
        raise Refusal("You cannot delete or refund a model with this recruitment role.")
    roots = tuple(
        held
        for held in assignments.values()
        if held.pk in covered
        and held.parent_id not in covered
        and held.caused_by_id not in covered
    )
    stashable = tuple(
        held
        for held in roots
        if held.pk != anchor.pk and refund_of(walk(held.pk))[0] > 0
    )
    # Moving kit also moves grants hosted beside it. They no longer
    # belong to the departing model's kit after the purchase is stashed.
    relocated = {
        pk
        for held in stashable
        for pk in walk(held.pk)
        if (part := assignments[pk]).parent_id is None
        and part.gang_id is None
        and (part.miniature_id, part.stash_id)
        == (held.miniature_root_id, held.stash_root_id)
    }
    after_stash = walk(anchor.pk, with_kit=True, keeping=relocated)
    return Departure(
        anchor=anchor,
        models=tuple(model for pk, model in members.items() if pk in covered),
        covered=tuple(assignments[pk] for pk in sorted(covered)),
        after_stash=frozenset(after_stash),
        roots=roots,
        stashable=stashable,
        refund=refund_of(covered),
        stash_refund=refund_of(after_stash),
    )


@dataclass(frozen=True)
class Departed:
    kind: str
    paid: int
    points: int
    moved: int


def apply_departure(op, miniature, departure, kind, kit):
    """Apply the reviewed choice in the caller's locked operation."""
    gang = miniature.gang
    moved = 0
    if kit == "stash" and departure.stashable:
        for root in departure.stashable:
            op.move(root, gang.stash, note=f"{miniature.name} left it behind")
            moved += 1
        remaining = departure_for(miniature)
        if {
            a.pk for a in remaining.covered
        } != departure.after_stash or remaining.refund != departure.stash_refund:
            raise Refusal(
                "The equipment could not be stashed as shown. Nothing changed."
            )
        departure = remaining

    # On unlimited gangs only a return of founding points needs a refund.
    if kind == "refund" and gang.credits_unlimited and not departure.refund[1]:
        kind = "delete"
    paid, points = departure.refund if kind == "refund" else (0, 0)
    remove = op.refund if kind == "refund" else op.remove
    for root in departure.roots:
        remove(root)
    return Departed(kind, paid, points, moved)

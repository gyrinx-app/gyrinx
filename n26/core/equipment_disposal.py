"""Decide which equipment packages can leave a fighter after a battle or an action."""

from collections import defaultdict

from n26.core.card import build_card
from n26.core.models import Assignment
from n26.core.operations import Refusal
from n26.core.owned import is_detachable, is_possession


def plan(card, assignments):
    """Find complete equipment packages without crossing another holder's kit.

    Removal and movement follow both parent and cause links. The review uses
    those same links, including attached parts, before any package is moved.
    Computed equipment has no assignment to move or archive.
    """
    gear = {
        str(node.assignment.pk): node.assignment
        for node in card.all_nodes()
        if node.assignment is not None
        and not node.broadcast
        and is_possession(node.assignable)
    }
    children = defaultdict(set)
    for key, assignment in assignments.items():
        for parent in (assignment.parent_id, assignment.caused_by_id):
            if parent is not None:
                children[str(parent)].add(key)

    def descendants(key):
        found = set()
        pending = list(children[key])
        while pending:
            current = pending.pop()
            if current not in found:
                found.add(current)
                pending.extend(children[current])
        return found

    packages = {key: descendants(key) for key in gear}
    nested_gear = set().union(*packages.values()) if packages else set()
    roots = [key for key in gear if key not in nested_gear]
    exclusions = [
        f"{node.name} (provided by a rule)"
        for node in card.all_nodes()
        if node.assignment is None
        and not node.broadcast
        and not node.suppressed
        and is_possession(node.assignable)
    ]
    movable = []
    affected = set()
    for key in roots:
        assignment = gear[key]
        package = {key, *packages[key]}
        if not is_detachable(assignment.assignable):
            exclusions.append(f"{assignment.assignable} (part of another item)")
            continue
        if any(
            assignments[part].miniature_root_id != card.miniature.pk
            or assignments[part].gang_id is not None
            for part in package
        ):
            exclusions.append(
                f"{assignment.assignable} (also affects another model or the gang's equipment)"
            )
            continue
        movable.append(assignment)
        affected.update(package)
    # The card already has the names. The gang-wide dependency graph can
    # contain only IDs, so reading its deferred gear fields would query per item.
    names = [str(gear[key].assignable) for key in sorted(affected & gear.keys())]
    return movable, sorted(affected), names, exclusions


def preview(record, fighter):
    """Snapshot a fighter’s gear and dependencies for action confirmation."""
    card = build_card(fighter)
    assignments = {
        str(row.pk): row
        for row in Assignment.objects.filter(
            gang_root_id=record.gang_id, archived=False
        ).only("id", "caused_by_id", "parent_id", "miniature_root_id", "gang_id")
    }
    roots, affected, names, exclusions = plan(card, assignments)
    return {
        "roots": sorted(str(row.pk) for row in roots),
        "affected": sorted(affected),
        "names": sorted(names),
        "exclusions": sorted(exclusions),
    }


def apply(op, record, fighter, snapshot, disposition):
    """Apply the confirmed choice to the reviewed roots still on this fighter."""
    if disposition == "keep":
        return
    if disposition not in ("stash", "lost"):
        raise ValueError("Unknown equipment disposition.")
    roots = snapshot["roots"]
    if not roots:
        return
    gear = list(
        Assignment.objects.filter(
            pk__in=roots,
            miniature_root=fighter,
            gang_root=record.gang,
            archived=False,
        ).order_by("pk")
    )
    if len(gear) != len(roots):
        raise Refusal("The equipment changed. Review the action again.")
    for root in gear:
        if disposition == "stash":
            op.move(
                root, record.gang.stash, note=str(record.action), action_record=record
            )
        else:
            op.remove(root, note=str(record.action), action_record=record)

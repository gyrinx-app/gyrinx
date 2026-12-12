"""Choose equipment to attach to one carried copy, using the gang's stash or a collection."""

import json
from collections import defaultdict
from dataclasses import dataclass

from django import forms
from django.db.models import prefetch_related_objects

from n26.core.action_flow import ReceiptLine
from n26.core.action_payments import Resource
from n26.core.browse import EQUIPMENT_LIST, browse, usability_for, with_use_notes
from n26.core.card import build_gang_card
from n26.core.operations import Refusal
from n26.core.owned import can_unbolt, is_detachable, thing_key
from n26.core.tier_choices import augmentation_bound_items
from n26.library.models import DefaultAssignment, Slot, Weapon, WeaponAccessory
from n26.library.staged import sees_staged


class FittingForm(forms.Form):
    selection = forms.CharField(max_length=1000, widget=forms.HiddenInput)

    def clean_selection(self):
        try:
            selected = json.loads(self.cleaned_data["selection"])
        except ValueError as error:
            raise forms.ValidationError("Choose the equipment to change.") from error
        if not isinstance(selected, dict) or not all(
            isinstance(selected.get(key, ""), str) for key in ("host", "remove", "fit")
        ):
            raise forms.ValidationError("Choose the equipment to change.")
        return {
            **{key: selected.get(key, "") for key in ("host", "remove", "fit")},
            "override": selected.get("override") is True,
        }


def definition(rule):
    return {
        "host_category": str(rule.host_category_id or ""),
        "fitting_category": str(rule.fitting_category_id or ""),
        "collection": str(rule.collection_id or ""),
        "maximum": rule.maximum,
    }


def matches(rule, host, thing):
    if not is_detachable(thing):
        return False
    if (
        rule.fitting_category_id
        and getattr(thing, "category_id", None) != rule.fitting_category_id
    ):
        return False
    if isinstance(host, Weapon):
        return isinstance(thing, WeaponAccessory) and thing.fits(host)
    return bool(rule.fitting_category_id)


@dataclass
class Fitting:
    key: str
    name: str
    value: int
    ref: object
    source: str
    notes: tuple = ()

    def row(self):
        return dict(
            key=self.key,
            name=self.name,
            value=self.value,
            source=self.source,
            notes=list(self.notes),
        )


def _transfer_rating(part, dependants):
    """A move takes attached children and same-bearer grants, once per stored copy."""
    seen = set()
    pending = [part]
    total = 0
    while pending:
        node = pending.pop()
        if node.key in seen:
            continue
        seen.add(node.key)
        total += node.rating
        pending.extend(dependants.get(node.key, ()))
    return total


def _starting_pick_rating(thing):
    """Project the rated bearer picks made by buy() for this selected purchase."""
    sets = (
        [s.pk for s in thing.resolve_selection(None)]
        if hasattr(thing, "resolve_selection")
        else []
    )
    if thing.built_ins_id:
        sets.append(thing.built_ins_id)

    def subtotal(set_id, ancestors):
        if set_id in ancestors:
            raise Refusal("The equipment has a circular set of built-ins.")
        total = 0
        for member in DefaultAssignment.objects.filter(
            default_set_id=set_id, archived=False
        ).select_related(*DefaultAssignment.ASSIGNABLE_FIELDS, "default_pickable"):
            if (
                member.default_pickable_id
                and member.slot.assigned_to == Slot.WillBeAssignedTo.BEARER
            ):
                total += member.slot.rating_for_pick(member.default_pickable)
            if nested := member.assignable.built_ins_id:
                total += subtotal(nested, ancestors | {set_id})
        return total

    return sum(subtotal(set_id, set()) for set_id in sets)


def roster(record, rule, *, actor=None):
    from n26.core.card import build_modifier_index, carriers
    from n26.core.effects import compute

    gang = build_gang_card(record.gang, with_statlines=False)
    card = gang.members.get(record.fighter_id)
    if card is None:
        return
    computed = compute(card, build_modifier_index(carriers(card)))
    include_staged = sees_staged(actor) if rule.collection_id else False
    lines = []
    if (
        rule.collection_id
        and not rule.collection.pack.archived
        and not rule.collection.archived
        and (include_staged or not rule.collection.staged)
        and rule.collection.prices_its_entries
    ):
        view = browse(
            rule.collection, terms=EQUIPMENT_LIST, include_staged=include_staged
        )
        lines = list(with_use_notes(view, usability_for(computed)).all_lines())
    nodes = list(card.all_nodes())
    stash_nodes = [node for root in gang.stash_roots for node in root.walk()]
    dependants = defaultdict(list)
    for node in (*nodes, *stash_nodes):
        if not node.assignment or node.broadcast:
            continue
        for key in {node.assignment.parent_id, node.caused_by_key} - {None}:
            dependants[key].append(node)
    bound = augmentation_bound_items(
        node.assignment for node in (*nodes, *stash_nodes) if node.assignment
    )
    accessories = [
        node.assignable
        for node in (*nodes, *gang.stash_roots)
        if isinstance(node.assignable, WeaponAccessory)
    ]
    accessories.extend(
        line.thing for line in lines if isinstance(line.thing, WeaponAccessory)
    )
    prefetch_related_objects(accessories, "fits_category")
    defaults = defaultdict(list)
    for node in nodes:
        assignment = node.assignment
        # Purchased built-ins can share the carrier's bearer instead of its parent.
        if (
            assignment
            and assignment.materialised_for_id
            and assignment.materialised_for_id != assignment.parent_id
        ):
            defaults[assignment.materialised_for_id].append(node)
    for host in nodes:
        if (
            not host.assignment
            or host.broadcast
            or host.suppressed
            or host.assignment.removes
            or not is_detachable(host.assignable)
        ):
            continue
        if rule.host_category_id:
            if getattr(host.assignable, "category_id", None) != rule.host_category_id:
                continue
        elif not isinstance(host.assignable, Weapon):
            continue
        fitted = []
        for part in (*host.children, *defaults[host.key]):
            if (
                part.suppressed
                or not part.assignment
                or part.assignment.removes
                or not matches(rule, host.assignable, part.assignable)
            ):
                continue
            source = "Built in"
            if can_unbolt(part.assignment):
                source = "Bound to fighter" if part.key in bound else "Fitted"
            fitted.append(
                Fitting(
                    str(part.key),
                    part.name,
                    _transfer_rating(part, dependants),
                    part.assignment,
                    source,
                )
            )
        additions = [
            Fitting(
                f"stash:{part.key}",
                part.name,
                _transfer_rating(part, dependants),
                part.assignment,
                "Gang stash",
            )
            for part in gang.stash_roots
            if part.assignment
            and not part.suppressed
            and not part.assignment.removes
            and part.key not in bound
            and not part.assignment.caused_by_id
            and matches(rule, host.assignable, part.assignable)
        ]
        additions.extend(
            Fitting(
                f"buy:{thing_key(line.thing)}",
                line.name,
                line.credits,
                line,
                "Purchase",
                tuple(note.text for note in line.notes),
            )
            for line in lines
            if matches(rule, host.assignable, line.thing)
        )
        yield host, fitted, additions


def choices(record, rule, *, actor=None):
    from n26.core.action_records import quote_for

    quote = quote_for(record.fighter, record.action, gang=record.gang)
    credit_line = next(
        (line for line in quote.lines if line.balance.resource == Resource.CREDITS),
        None,
    )
    return {
        "maximum": rule.maximum,
        "credits": credit_line.after_payment
        if credit_line
        else record.gang.recompute_credits(),
        "hosts": [
            {
                "key": str(host.key),
                "name": host.name,
                "parts": [p.row() for p in fitted],
                "options": [p.row() for p in additions],
            }
            for host, fitted, additions in roster(record, rule, actor=actor)
        ],
    }


def _resolve(record, rule, terms, *, actor=None):
    selected = terms.get("fittings", {})
    for host, fitted, additions in roster(record, rule, actor=actor):
        if str(host.key) != selected.get("host"):
            continue
        remove = next(
            (
                p
                for p in fitted
                if p.key == selected.get("remove") and p.source == "Fitted"
            ),
            None,
        )
        fit = next((p for p in additions if p.key == selected.get("fit")), None)
        if (selected.get("fit") and not fit) or (selected.get("remove") and not remove):
            raise Refusal("The available fittings changed. Choose the equipment again.")
        if not (remove or fit):
            raise Refusal("Choose a fitting to remove or attach.")
        after = [p.name for p in fitted if p != remove]
        if fit:
            after.append(fit.name)
        if (
            fit
            and rule.maximum
            and len(after) > rule.maximum
            and selected.get("override") is not True
        ):
            raise Refusal(
                f"Confirm the exception to fit more than {rule.maximum} items."
            )
        return host, remove, fit, after
    raise Refusal("Choose equipment carried by this fighter.")


def preview(record, rule, terms, quote, *, actor=None):
    return _snapshot(record, rule, _resolve(record, rule, terms, actor=actor), quote)


def _snapshot(record, rule, resolved, quote):
    host, remove, fit, after = resolved
    purchased = fit is not None and fit.source == "Purchase"
    price = fit.value if purchased else 0
    balance = record.gang.recompute_credits() if purchased else None
    fee = (
        sum(
            line.amount
            for line in quote.lines
            if line.balance.resource == Resource.CREDITS
        )
        if quote
        else 0
    )
    if price and balance is not None and price + fee > balance:
        raise Refusal("The gang has too few credits for this purchase.")
    rating_change = (fit.value if fit else 0) - (remove.value if remove else 0)
    if purchased:
        rating_change += _starting_pick_rating(fit.ref.thing)
    return {
        "equipment": host.name,
        "host": str(host.key),
        "remove": remove.row() if remove else None,
        "fit": fit.row() if fit else None,
        "after": after,
        "purchase": price,
        "balance": balance if purchased else None,
        "remaining": balance - price - fee
        if purchased and balance is not None
        else None,
        "maximum": rule.maximum,
        "rating_change": rating_change,
    }


def prepare(op, record, rule, quote, reviewed):
    # Use the exact collection line and owned copies checked under the gang lock.
    resolved = _resolve(record, rule, record.terms, actor=op.actor)
    if _snapshot(record, rule, resolved, quote) != reviewed:
        raise Refusal("The equipment or price changed. Review this action again.")
    host, remove, fit, _ = resolved

    def apply():
        if remove:
            op.reassign(remove.ref, record.gang.stash, action_record=record)
        if fit:
            if fit.source == "Purchase":
                op.buy(host.assignment, line=fit.ref, action_record=record)
            else:
                op.reassign(fit.ref, host.assignment, action_record=record)

    return apply


def receipt(record, *, completed=False):
    target = record.review["target"]
    lines = [ReceiptLine("Equipment", target["equipment"], "")]
    if removed := target["remove"]:
        lines.append(
            ReceiptLine(
                "Returned to stash" if completed else "Return to stash",
                removed["name"],
                "",
            )
        )
    if fitted := target["fit"]:
        lines.append(
            ReceiptLine(
                ("Fitted from stash" if completed else "Fit from stash")
                if fitted["source"] == "Gang stash"
                else ("Bought and fitted" if completed else "Buy and fit"),
                fitted["name"],
                "",
            )
        )
        if fitted["source"] == "Purchase":
            lines.append(
                ReceiptLine("Purchase price", f"{target['purchase']}¢", "credits")
            )
            if target["balance"] is not None:
                lines.append(
                    ReceiptLine(
                        "Gang credits",
                        f"{target['balance']}¢ → {target['remaining']}¢",
                        "",
                    )
                )
    lines.append(
        ReceiptLine("Fitted equipment", ", ".join(target["after"]) or "None", "")
    )
    if target["fit"] and target["maximum"] and len(target["after"]) > target["maximum"]:
        lines.append(
            ReceiptLine(
                "Limit exception",
                f"{len(target['after'])} fitted · usual limit {target['maximum']}",
                "",
            )
        )
    if not completed and target["rating_change"]:
        lines.append(
            ReceiptLine("Fighter rating", f"{target['rating_change']:+}¢", "rating")
        )
    return lines

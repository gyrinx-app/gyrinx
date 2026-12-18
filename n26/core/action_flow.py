"""Read-only presentation values for a model's action flows.

Access, earned uses and previous uses are read together for the model's pages.
No allowance is granted and no draft is opened while rendering a page.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

from django.db.models import Case, F, Q, When, Window
from django.db.models.functions import RowNumber
from django.urls import reverse

from n26.core.access import actions_for
from n26.core.action_payments import Balance, Quote, QuotedLine, Resource
from n26.core.allowances import allowance_hold_reason
from n26.core.confirm import Fact
from n26.core.flow import PaymentFigures
from n26.core.models import ActionAllowance, ActionRecord, Assignment
from n26.library.fighter_action_content import TRAIN, is_standard_action
from n26.library.models import Action, ActionPriceComponent


@dataclass(frozen=True)
class ActionUseLink:
    key: str
    label: str
    href: str = ""
    detail: str = ""
    when: datetime | None = None
    #: An earned use the player can mark as applied by hand.
    earned: bool = False
    #: Settled outside Gyrinx: there is no receipt, only an undo.
    applied_by_hand: bool = False
    reopen_href: str = ""
    command_key: str = ""
    revision: int = 0
    undo_href: str = ""
    undoable: bool = False
    problem: str = ""
    variant: str = "primary"
    earned_threshold: str = ""
    report_href: str = ""
    suspended: bool = False


@dataclass
class ActionPanel:
    action_id: str
    name: str
    timing: str
    prices: tuple[PaymentFigures, ...] = ()
    allowance_id: str = ""
    available_uses: int | None = None
    held_uses: int = 0
    hold_reason: str = ""
    problem: str = ""
    start_href: str = ""
    #: Links for the header's action menu, as the action-menu island reads them.
    menu: list[dict] = field(default_factory=list)
    #: Carries the roster's action mark: an earned use, an unfinished draft, or
    #: an affordable counter price.
    flagged: bool = False
    drafts: list[ActionUseLink] = field(default_factory=list)
    completed: list[ActionUseLink] = field(default_factory=list)
    earned_thresholds: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReceiptLine:
    label: str
    value: str
    kind: str


@dataclass(frozen=True)
class PaymentTally:
    """One reviewed payment resource, arranged as a receipt."""

    facts: tuple[Fact, ...]


def earned_threshold(allowance):
    """Name the original threshold, even after the model's progression changes."""
    if allowance is not None and allowance.source_kind == ActionAllowance.Source.BATTLE:
        return f"{allowance.threshold}+ XP in one battle"
    if allowance is None or allowance.source_kind != ActionAllowance.Source.RANK:
        return ""
    return f"{allowance.threshold} {allowance.rank_table.counter}"


def payment_figures(quote):
    """Format the same resolved prices used by final checkout."""

    def display(line, value):
        if value is None:
            return "Unlimited"
        suffix = "¢" if line.balance.resource == Resource.CREDITS else ""
        return f"{value}{suffix}"

    return tuple(
        PaymentFigures(
            label="" if line.balance.resource == Resource.CREDITS else line.name,
            available=display(line, line.available),
            price=display(line, line.amount),
            remaining=display(line, line.after_payment),
        )
        for line in quote.lines
    )


@dataclass(frozen=True)
class UnitCharge:
    quantity: int
    unit_price: int
    discount: int = 0
    discount_source: str = ""

    def breakdown(self, line):
        """Explain a quantity charge, including any fixed price paid from the same balance."""
        if not self.unit_price or not self.quantity:
            return ""
        suffix = "¢" if line.balance.resource == Resource.CREDITS else f" {line.name}"
        fixed = line.amount + self.discount - self.quantity * self.unit_price
        if fixed < 0:
            return ""
        units = f"{self.quantity} × {self.unit_price}{suffix}"
        if self.discount:
            units += f" − {self.discount}{suffix} ({self.discount_source})"
        return f"{fixed}{suffix} + {units}" if fixed else units


def payment_tallies(quote, *, unit_charges=None, breakdowns=None):
    """Stack the reviewed balance, payment and remainder like a receipt."""

    charges = unit_charges or {}
    components = breakdowns or {}

    def with_unit(value, label):
        return f"{value} {label}" if label else value

    return tuple(
        PaymentTally(
            (
                Fact("Available", with_unit(figures.available, figures.label)),
                *components.get(line.balance, ()),
                Fact(
                    "This action",
                    with_unit(figures.price, figures.label),
                    sub=charge.breakdown(line)
                    if (charge := charges.get(line.balance))
                    else "",
                ),
                Fact(
                    "Remaining",
                    with_unit(figures.remaining, figures.label),
                    ruled=True,
                    strong=True,
                ),
            )
        )
        for line, figures in zip(quote.lines, payment_figures(quote), strict=True)
    )


def _action_quote(action, *, balances, credits, gang_id):
    """Quote a displayed action from preloaded balances, without writes."""
    lines = []
    for component in action.use_price.all():
        if component.resource == component.Resource.CREDITS:
            balance = Balance(Resource.CREDITS, str(gang_id))
            held = credits
            name = "Credits"
            minimum = 0
        else:
            matches = balances.get((component.payer, component.counter_id), ())
            if len(matches) != 1:
                return None, f"This model needs one {component.counter} counter."
            assignment = matches[0]
            balance = Balance(Resource.COUNTER, str(gang_id), str(assignment.pk))
            held = assignment.counter_value.value
            name = str(component.counter)
            minimum = component.counter.minimum
        lines.append(
            QuotedLine(
                balance, component.amount, held, component.position, name, minimum
            )
        )
    quote = Quote.coalesce(lines)
    problem = ""
    if not quote.affordable:
        shortfalls = [
            f"{line.amount + line.minimum - line.available} more {line.name}"
            for line in quote.lines
            if line.available is not None
            and line.amount + line.minimum > line.available
        ]
        problem = f"This flow needs {' and '.join(shortfalls)}."
    return quote, problem


def available_action_names(gang, cards, *, counter_tracking_active=True):
    """The actions a roster flags for each model, using bounded reads.

    Only the unusual ones: an earned use waiting to be spent, a draft
    waiting to be finished, or an action priced in a counter the model has
    now built up enough of. An action priced only in credits is always
    there to buy, so it stays on the Edit page and is never flagged.
    """
    fighter_ids = [card.id for card in cards if card.id]
    if not fighter_ids:
        return {}
    flagged = defaultdict(set)
    for fighter_id, action_id in (
        ActionRecord.objects.filter(
            fighter_id__in=fighter_ids, state=ActionRecord.State.STARTED
        )
        .filter(
            Q(allowance__isnull=True)
            | Q(allowance__in=ActionAllowance.objects.eligible())
        )
        .values_list("fighter_id", "action_id")
    ):
        flagged[str(fighter_id)].add(str(action_id))
    if counter_tracking_active:
        for fighter_id, action_id in (
            ActionAllowance.objects.filter(fighter_id__in=fighter_ids)
            .unused()
            .eligible()
            .values_list("fighter_id", "action_id")
        ):
            flagged[str(fighter_id)].add(str(action_id))
        _flag_affordable_counter_prices(gang, cards, flagged)
    action_ids = {action_id for ids in flagged.values() for action_id in ids}
    if not action_ids:
        return {}
    actions = [
        (str(action.pk), str(action))
        for action in Action.objects.filter(pk__in=action_ids).order_by("name", "pk")
    ]
    return {
        card.id: tuple(name for key, name in actions if key in flagged[card.id])
        for card in cards
    }


def _counter_priced(action):
    return any(
        component.resource == component.Resource.COUNTER
        for component in action.use_price.all()
    )


def _flag_affordable_counter_prices(gang, cards, flagged):
    """Flag each card's counter-priced actions it can now afford."""
    candidate_ids = {action_id for card in cards for action_id in card.action_ids}
    if not candidate_ids:
        return
    priced = {
        str(action.pk): action
        for action in Action.objects.filter(
            pk__in=candidate_ids,
            use_price__resource=ActionPriceComponent.Resource.COUNTER,
        )
        .distinct()
        .prefetch_related("use_price__counter")
    }
    if not priced:
        return
    by_holder = defaultdict(lambda: defaultdict(list))
    for assignment in Assignment.objects.filter(
        gang_root=gang, counter__isnull=False, archived=False, removes=False
    ).select_related("counter_value", "counter"):
        if not hasattr(assignment, "counter_value"):
            continue
        if assignment.miniature_root_id:
            holder, payer = str(assignment.miniature_root_id), "fighter"
        elif assignment.gang_id == gang.pk:
            holder, payer = "gang", "gang"
        else:
            continue
        by_holder[holder][(payer, assignment.counter_id)].append(assignment)
    credits = (
        gang.recompute_credits()
        if any(
            component.resource == component.Resource.CREDITS
            for action in priced.values()
            for component in action.use_price.all()
        )
        else None
    )
    for card in cards:
        balances = {**by_holder.get("gang", {}), **by_holder.get(card.id, {})}
        for action_id in card.action_ids:
            if action_id not in priced or action_id in flagged[card.id]:
                continue
            _, problem = _action_quote(
                priced[action_id], balances=balances, credits=credits, gang_id=gang.pk
            )
            if not problem:
                flagged[card.id].add(action_id)


def action_panels(fighter, *, card, computed, counter_tracking_active=True):
    """The effective actions and retained earned uses, with bounded reads."""
    access = actions_for(fighter, card=card, computed=computed)
    allowances = list(
        ActionAllowance.objects.filter(fighter=fighter)
        .unused()
        .eligible()
        .select_related("rank_table__counter")
        .order_by("threshold", "created", "pk")
    )
    drafts = list(
        ActionRecord.objects.filter(fighter=fighter, state=ActionRecord.State.STARTED)
        .select_related("outcome", "allowance__rank_table__counter")
        .order_by("-created", "-pk")
    )
    completed = list(
        ActionRecord.objects.filter(
            fighter=fighter,
            state__in=(
                ActionRecord.State.COMPLETED,
                ActionRecord.State.APPLIED_BY_HAND,
            ),
        )
        .annotate(
            settled_at=Case(
                When(state=ActionRecord.State.APPLIED_BY_HAND, then=F("modified")),
                default=F("created"),
            )
        )
        .annotate(
            action_position=Window(
                expression=RowNumber(),
                partition_by=F("action_id"),
                order_by=(F("settled_at").desc(), F("pk").desc()),
            )
        )
        .filter(action_position__lte=3)
        .select_related(
            "allowance__rank_table__counter",
            "outcome__resolve_advancement",
            "slot_selection__item_assignment__weapon",
            "slot_selection__item_assignment__wargear",
            "slot_selection__intended_pick",
            "advancement_selection__intended_pick",
            "skill_selection__selected_skill",
            "skill_selection__selected_power",
        )
        .order_by("-settled_at", "-pk")
    )
    records = [*drafts, *completed]
    available = defaultdict(list)
    for allowance in allowances:
        available[allowance.action_id].append(allowance)
    draft_allowances = {
        row.pk: row
        for row in ActionAllowance.objects.filter(
            pk__in=[record.allowance_id for record in drafts if record.allowance_id]
        )
        .with_progression_value()
        .select_related("rank_table__counter")
    }
    effective_ids = {found.action.pk for found in access}
    action_ids = (
        effective_ids | set(available) | {record.action_id for record in records}
    )
    if not action_ids:
        return []
    actions = list(
        Action.objects.filter(pk__in=action_ids)
        .select_related(
            "recruitment_allowance_rule", "rank_allowance_rule", "battle_allowance_rule"
        )
        .prefetch_related("use_price__counter")
        .order_by("name", "pk")
    )
    balances = defaultdict(list)
    for assignment in Assignment.objects.filter(
        gang_root=fighter.gang, counter__isnull=False, archived=False, removes=False
    ).select_related("counter_value", "counter"):
        payer = "fighter" if assignment.miniature_root_id == fighter.pk else "gang"
        if payer == "gang" and assignment.gang_id != fighter.gang.pk:
            continue
        if hasattr(assignment, "counter_value"):
            balances[(payer, assignment.counter_id)].append(assignment)
    credits = fighter.gang.recompute_credits()
    by_action = defaultdict(list)
    for record in records:
        by_action[record.action_id].append(record)
    panels = []
    for action in actions:
        sequence_only = is_standard_action(action, TRAIN) or action.requires_ended_cycle
        if sequence_only and not by_action[action.pk]:
            continue
        granted = available[action.pk]
        panel = ActionPanel(
            action_id=str(action.pk),
            name=str(action),
            timing=action.get_timing_display(),
            allowance_id=str(granted[0].pk) if granted else "",
            available_uses=len(granted) if action.allowance_rule else None,
            earned_thresholds=tuple(
                threshold for row in granted if (threshold := earned_threshold(row))
            ),
        )
        quote, panel.problem = _action_quote(
            action, balances=balances, credits=credits, gang_id=fighter.gang.pk
        )
        if quote is not None:
            panel.prices = payment_figures(quote)
        if sequence_only:
            panel.problem = f"Start {action} from an ended cycle’s post-cycle sequence."
        elif action.pk not in effective_ids and not granted:
            panel.problem = "This model cannot start another flow."
        elif not counter_tracking_active and not panel.problem:
            panel.problem = "This flow is temporarily unavailable."
        for record in by_action[action.pk]:
            if record.state == ActionRecord.State.STARTED:
                problem = (
                    allowance_hold_reason(draft_allowances[record.allowance_id])
                    if record.allowance_id
                    else ""
                )
                if problem:
                    panel.held_uses += 1
                    panel.hold_reason = problem
                panel.drafts.append(
                    ActionUseLink(
                        str(record.pk),
                        f"View {action} flow" if problem else f"Resume {action} flow",
                        when=record.created,
                        earned=record.allowance_id is not None,
                        problem=problem,
                        suspended=bool(
                            record.allowance_id
                            and draft_allowances[record.allowance_id].source_kind
                            == ActionAllowance.Source.BATTLE
                            and not draft_allowances[record.allowance_id].is_active
                        ),
                        variant="default" if problem else "primary",
                        earned_threshold=earned_threshold(
                            draft_allowances.get(record.allowance_id)
                        ),
                    )
                )
            elif (
                record.state == ActionRecord.State.APPLIED_BY_HAND
                and len(panel.completed) < 3
            ):
                panel.completed.append(
                    ActionUseLink(
                        str(record.pk),
                        "Applied by hand",
                        when=record.modified,
                        applied_by_hand=True,
                        command_key=str(uuid4()),
                        revision=record.revision,
                        earned_threshold=earned_threshold(record.allowance),
                        report_href=(
                            reverse(
                                "n26-post-battle-receipt",
                                args=[record.allowance.report_id],
                            )
                            if record.allowance and record.allowance.report_id
                            else ""
                        ),
                    )
                )
            elif (
                record.state == ActionRecord.State.COMPLETED
                and len(panel.completed) < 3
            ):
                panel.completed.append(
                    ActionUseLink(
                        str(record.pk),
                        str(record.outcome or action),
                        detail=_completed_detail(record),
                        undoable=record.allowance_id is not None
                        and record.outcome_id is not None
                        and record.outcome.resolve_advancement_id is not None,
                        when=record.created,
                        earned_threshold=earned_threshold(record.allowance),
                        report_href=(
                            reverse(
                                "n26-post-battle-receipt",
                                args=[record.allowance.report_id],
                            )
                            if record.allowance and record.allowance.report_id
                            else ""
                        ),
                    )
                )
        panel.flagged = any(not draft.problem for draft in panel.drafts) or (
            counter_tracking_active
            and (
                bool(granted)
                or (
                    action.pk in effective_ids
                    and not panel.problem
                    and _counter_priced(action)
                )
            )
        )
        panels.append(panel)
    return panels


def _completed_detail(record):
    """Describe the applied selection, never an unconfirmed correction."""
    augmentation = getattr(record, "slot_selection", None)
    if (
        augmentation is not None
        and augmentation.item_assignment_id
        and augmentation.intended_pick_id
    ):
        detail = (
            f"{augmentation.item_assignment.assignable}: {augmentation.intended_pick}"
        )
        # The first completed review can retain useful effect text. A correction
        # replaces that review before it changes the applied selection.
        if not record.review.get("correction"):
            target = record.review.get("target", {})
            selected = target.get("selection", {}) if isinstance(target, dict) else {}
            if selected.get("item_assignment_id") == str(
                augmentation.item_assignment_id
            ) and selected.get("candidate_pick_id") == str(
                augmentation.intended_pick_id
            ):
                effect = selected.get("effect", "")
                if effect:
                    return f"{detail}. {effect[:1].upper()}{effect[1:]}"
        return detail
    advancement = getattr(record, "advancement_selection", None)
    if advancement is not None and advancement.intended_pick_id:
        skill = getattr(record, "skill_selection", None)
        if skill is not None and skill.skill_assignment_id and skill.selected:
            return f"{advancement.intended_pick}: {skill.selected}"
        return str(advancement.intended_pick)
    if record.review.get("correction"):
        return ""
    target = record.review.get("target", {})
    if not isinstance(target, dict):
        return ""
    selection = target.get("selection")
    if selection:
        effect = selection.get("effect", "")
        detail = f"{selection['item_name']}: {selection['candidate_tier']}"
        return f"{detail}. {effect[:1].upper()}{effect[1:]}" if effect else detail
    result = target.get("result")
    if result:
        skill = target.get("skill")
        return f"{result}: {skill}" if skill else str(result)
    return ""


def receipt_lines(record):
    """Read what the action's own ledger moved, including later corrections."""
    from n26.core.action_records import action_changes

    changes = action_changes(record)
    lines = [
        ReceiptLine(
            movement.name,
            f"{movement.before} → {movement.after}",
            "payment" if movement.payment else "counter",
        )
        for movement in changes.counters
        if movement.before != movement.after
    ]
    if changes.credits_paid:
        lines.append(ReceiptLine("Credits paid", f"{changes.credits_paid}¢", "payment"))
    if changes.credits_received:
        lines.append(
            ReceiptLine("Credits to stash", f"{changes.credits_received:+}¢", "credits")
        )
    if changes.rating_delta:
        lines.append(ReceiptLine("Rating", f"{changes.rating_delta:+}¢", "rating"))
    return tuple(lines)

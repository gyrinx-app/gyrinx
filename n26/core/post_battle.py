"""Save working results, then apply one reviewed contribution to a gang's story.

Draft revisions protect concurrent editors. Applied revisions keep the submitted
contribution and its exact occurrences, so correcting XP or income never resets
the gang's later earnings or spending.
"""

import json
from collections import defaultdict
from contextlib import contextmanager
from copy import copy, deepcopy
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from uuid import UUID, uuid4

from django.apps import apps
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import escape

from n26.core import report_actions
from n26.core.battle_permissions import may_record_gang
from n26.core.card import Node, build_gang_card, build_modifier_index, carriers
from n26.core.counter_changes import (
    CounterChange,
    changeable_counter,
    entries,
    held_counters,
    plan_changes,
    project_readings,
    projection_sources,
    read_changes,
)
from n26.core.counter_tracking import is_active
from n26.core.effects import compute, compute_gang, counter_readings
from n26.core.equipment_disposal import plan as equipment_plan
from n26.core.models import Assignment, Battle, Campaign, Gang, LedgerEvent, Miniature
from n26.core.models.assignment import ASSIGNABLE_FIELDS
from n26.core.models.post_battle import PostBattleReport, PostBattleRevision
from n26.core.operations import Refusal, operation, subtree
from n26.core.owned import is_possession
from n26.core.render import build_choice_offer
from n26.core.status import MANUAL_STATUSES, Status, label_for
from n26.library.models import Counter, Pickable, Slot
from n26.library.models.modifier import OpChangesCounter, OpSetsStatus
from n26.library.standard_content import XP_COUNTER
from n26.write_pause import write_guard


@dataclass(frozen=True)
class Option:
    value: str
    label: str
    #: The rolls that land on this option on a roll table, "11-16", or
    #: empty where the list has no dice.
    band: str = ""

    @property
    def text(self):
        """The option as a list shows it: the band first, so a player
        finds their roll by scanning. Ranges take an en dash."""
        if not self.band:
            return self.label
        return f"{self.band.replace('-', '–')} {self.label}"


@dataclass
class ChoiceQuestion:
    key: str
    label: str
    options: list[Option]
    selected: list[str]
    min_picks: int
    max_picks: int
    follows_status: bool = False

    @property
    def multiple(self):
        return self.max_picks > 1


@dataclass
class EffectSlot:
    key: str
    label: str
    options: list[Option]


@dataclass
class EffectResult:
    id: str
    name: str
    slot: str
    pick: str
    questions: list[ChoiceQuestion] = field(default_factory=list)
    statuses: list[str] = field(default_factory=list)
    status_from_follow_up: bool = False

    @property
    def display_name(self):
        outcomes = [
            option.label
            for question in self.questions
            if question.follows_status
            for option in question.options
            if option.value in question.selected
        ]
        return " → ".join([self.name, *outcomes])


@dataclass
class ModelResult:
    id: str
    name: str
    status: str
    status_label: str
    xp_before: int
    xp_after: int
    xp_change: int
    xp_assignment_id: str | None
    xp_blocked: str
    xp_award_assignment_id: str | None = None
    xp_recorded: int = 0
    battle_awards: list[str] = field(default_factory=list)
    battle_xp_award: int = 0
    is_vehicle: bool = False
    is_delegate: bool = False
    profile_name: str = ""
    owned_by: str = ""
    owned_by_id: str = ""
    effect_slots: list[EffectSlot] = field(default_factory=list)
    effects: list[EffectResult] = field(default_factory=list)
    final_status: str = ""
    equipment_names: list[str] = field(default_factory=list)
    equipment_disposition: str = "keep"
    equipment_changed: bool = False
    equipment_affected_names: list[str] = field(default_factory=list)
    equipment_exclusions: list[str] = field(default_factory=list)
    #: A disposition was saved while the model was dead, and the model is
    #: no longer dead. The draft keeps it; this report ignores it.
    equipment_ignored: bool = False
    errors: list[str] = field(default_factory=list)
    field_errors: dict[str, list[str]] = field(default_factory=dict)
    participated: bool = False
    #: Why the final status must be chosen by hand, when it must. Shown
    #: in the model's module as soon as it arises, not only after Check.
    status_conflict: str = ""
    #: The model's counters other than XP: every one it holds, and any a
    #: result creates.
    counters: list[CounterChange] = field(default_factory=list)
    #: The note for the model's notes, as entered.
    note: str = ""
    #: The note this report last added to the model's notes.
    note_recorded: str = ""

    def add_field_error(self, field_name, message):
        self.errors.append(message)
        self.field_errors.setdefault(field_name, []).append(message)

    @property
    def equipment_applies(self):
        return self.final_status == Status.DEAD

    @property
    def note_appends(self):
        """Whether applying adds the note to the model's notes."""
        return bool(self.note) and self.note != self.note_recorded

    @property
    def earlier_note_stays(self):
        """Whether a note this report added stays although it changed."""
        return bool(self.note_recorded) and self.note != self.note_recorded

    @property
    def moving_counters(self):
        return [change for change in self.counters if change.delta or change.effect]

    @property
    def counter_effects(self):
        return any(change.from_results for change in self.counters)

    @property
    def xp_available(self):
        return not self.xp_blocked

    @property
    def xp_blocked_message(self):
        return xp_blocked_message(self.xp_blocked, self.name)


# Why a model cannot take XP in this report, most general first.
XP_TRACKING_OFF = "tracking_off"
XP_ROLE = "recruitment_role"
XP_NO_COUNTER = "no_counter"
XP_SEVERAL_COUNTERS = "several_counters"
_XP_BLOCKED_MESSAGES = {
    XP_ROLE: "{name} cannot earn XP in this role.",
    XP_TRACKING_OFF: "XP cannot be recorded until counter history is switched on.",
    XP_NO_COUNTER: "{name} has no XP counter, so XP cannot be recorded here.",
    XP_SEVERAL_COUNTERS: (
        "{name} has more than one XP counter. Remove the extra one on the "
        "model's edit page, then record XP."
    ),
}


def xp_blocked_message(reason, name):
    if not reason:
        return ""
    return _XP_BLOCKED_MESSAGES[reason].format(name=name)


def _xp_blocked(xp_nodes, active):
    if not active:
        return XP_TRACKING_OFF
    if not xp_nodes:
        return XP_NO_COUNTER
    if len(xp_nodes) > 1:
        return XP_SEVERAL_COUNTERS
    return ""


def signed(number):
    """A change with its sign: "+15", "−15" with a real minus, "+0"."""
    return f"+{number}" if number >= 0 else f"−{-number}"


@dataclass
class PostBattlePlan:
    valid: bool
    errors: list[str]
    models: list[ModelResult]
    credits_before: int | None
    credits_after: int | None
    credits_change: int
    review: str
    inputs: dict
    #: What the lines of credits add up to: the credits from this battle.
    credits_total: int = 0
    gang_actions: dict = field(default_factory=dict)
    action_receipt: dict = field(default_factory=dict)
    delegation: dict = field(default_factory=dict)
    _injuries: dict = field(default_factory=dict, repr=False)
    credit_lines: list = field(default_factory=list)
    #: A line's errors by field: ``{"<line id>-amount": [message, ...]}``.
    credit_field_errors: dict = field(default_factory=dict)
    #: Whether this report corrects one already applied.
    correcting: bool = False
    gang_counters: list[CounterChange] = field(default_factory=list)
    # Resolved objects are private execution data, never template inputs.
    _battle_allowances: list = field(default_factory=list, repr=False)
    _writes: list = field(default_factory=list, repr=False)
    _removals: list = field(default_factory=list, repr=False)
    _status_restores: dict = field(default_factory=dict, repr=False)
    _effect_statuses: dict = field(default_factory=dict, repr=False)
    _status_writes: dict = field(default_factory=dict, repr=False)
    _equipment: dict = field(default_factory=dict, repr=False)
    _retained: dict = field(default_factory=dict, repr=False)
    #: ``(amount, note)`` per credits event: one per line that changes.
    _credit_events: list = field(default_factory=list, repr=False)

    @property
    def total_text(self):
        return f"{signed(self.credits_total)}¢"

    @property
    def change_text(self):
        """A correction's change from the version applied before."""
        return f"{signed(self.credits_change)}¢" if self.correcting else ""

    @property
    def moving_gang_counters(self):
        """The gang counters this report moves when applied."""
        return [
            change for change in self.gang_counters if change.delta or change.effect
        ]

    @property
    def gang_counter_effects(self):
        """Whether any gang counter moves because of a result."""
        return any(change.effect for change in self.gang_counters)


#: The longest note a report adds to one model's notes.
MAX_NOTE = 2000
#: At most this many lines of credits in one report.
MAX_CREDIT_LINES = 20
#: The one line a report saved before lines of credits existed becomes.
LEGACY_LINE = "legacy"


def normalise(payload):
    """A report's values in the current shape, as a copy.

    Reports saved before lines of credits held one amount and one reason.
    They read as a single line whose id is ``legacy``, so a correction
    of an old report changes that line like any other.
    """
    payload = deepcopy(payload) if isinstance(payload, dict) else {}
    credits = payload.pop("credits", "")
    reason = payload.pop("reason", "")
    if "credit_lines" not in payload:
        payload["credit_lines"] = (
            [{"id": LEGACY_LINE, "amount": credits, "reason": reason}]
            if str(credits or "").strip() not in ("", "0") or str(reason or "").strip()
            else []
        )
    payload.setdefault("gang_counters", {})
    payload["schema"] = 2
    return payload


def _credit_lines(raw, errors, field_errors=None):
    """The lines that carry credits, checked. Empty lines are dropped.

    ``field_errors`` collects each line's errors by field, keyed
    ``"<line id>-amount"`` or ``"<line id>-reason"``, so the page can show
    them beside the field as well as in the list at the top.
    """
    field_errors = {} if field_errors is None else field_errors
    if not isinstance(raw, list) or any(not isinstance(line, dict) for line in raw):
        errors.append(
            "A line of credits could not be read. Remove it and add it again."
        )
        return []
    if len(raw) > MAX_CREDIT_LINES:
        errors.append(f"Add up to {MAX_CREDIT_LINES} lines of credits.")
        raw = raw[:MAX_CREDIT_LINES]
    lines = []
    seen = set()
    for line in raw:
        key = str(line.get("id", ""))
        if key != LEGACY_LINE:
            try:
                key = str(UUID(key))
            except ValueError:
                errors.append(
                    "A line of credits has an invalid reference. Remove it and add it again."
                )
                continue
        if key in seen:
            errors.append("Each line of credits needs its own reference.")
            continue
        seen.add(key)
        amount_errors, reason_errors = [], []
        amount = _integer(line.get("amount"), "credits", amount_errors)
        reason = str(line.get("reason") or "").strip()
        if len(reason) > 255:
            reason_errors.append("Keep each credits reason to 255 characters or fewer.")
        if amount and not reason:
            reason_errors.append("Add a reason for each amount of credits.")
        for name, found in (("amount", amount_errors), ("reason", reason_errors)):
            if found:
                field_errors[f"{key}-{name}"] = found
                errors.extend(found)
        if amount:
            lines.append({"id": key, "amount": amount, "reason": reason})
    return lines


def _credit_events(lines, recorded):
    """One credits event per line that changes, against the lines recorded.

    A new line adds its amount. A changed amount adds the difference, and
    a removed line takes its amount back, each under its line's reason, so
    the gang's credit history reads line by line. The history calls an
    event from a later revision a correction.
    """
    old = {line["id"]: line for line in recorded}
    events = []
    for line in lines:
        before = old.pop(line["id"], None)
        if before is None:
            events.append((line["amount"], line["reason"]))
        elif line["amount"] != int(before["amount"] or 0):
            events.append(
                (
                    line["amount"] - int(before["amount"] or 0),
                    line["reason"] or before["reason"],
                )
            )
    for before in old.values():
        if int(before["amount"] or 0):
            events.append((-int(before["amount"]), before["reason"]))
    return events


def can_edit_report(report, actor):
    if report.battle_id and report.battle.archived:
        return False
    return may_record_gang(
        gang=report.gang,
        actor=actor,
        campaign=report.battle.campaign if report.battle_id else None,
    ) and (
        not report.battle_id or report.battle.gangs.filter(pk=report.gang_id).exists()
    )


def _require_editor(report, actor):
    if not can_edit_report(report, actor):
        raise Refusal(
            "Only this gang's owner or its current arbitrator can record these results."
        )


@contextmanager
def _locked(gang, battle=None, report=None):
    """Use the same campaign, gang, battle order as campaign administration."""
    with transaction.atomic(), write_guard():
        if battle is not None:
            Campaign.objects.select_for_update(no_key=True).get(pk=battle.campaign_id)
        gang = Gang.objects.select_for_update().get(pk=gang.pk)
        if battle is not None:
            battle = (
                Battle.objects.select_for_update()
                .select_related("campaign")
                .get(pk=battle.pk)
            )
            if battle.archived:
                raise Refusal(
                    "This battle is archived. Restore it before changing its results."
                )
        if report is not None:
            report = PostBattleReport.objects.select_for_update().get(pk=report.pk)
            report.gang = gang
            report.battle = battle
        yield gang, battle, report


def _uuid(value, label):
    try:
        return UUID(str(value))
    except ValueError, TypeError, AttributeError:
        raise Refusal(
            f"{label} is missing or invalid. Reload this page and try again."
        ) from None


def _draft(payload):
    try:
        encoded = json.dumps(payload, allow_nan=False)
    except TypeError, ValueError:
        raise Refusal("This draft contains a value that cannot be saved.") from None
    if not isinstance(payload, dict) or len(encoded) > 262144:
        raise Refusal("This draft is too large or is not a report.")
    return deepcopy(payload)


def start_report(
    gang, *, actor, battle=None, request_key, date=None, reference="", payload=None
):
    request_key = _uuid(request_key, "The request reference")
    with _locked(gang, battle) as (gang, battle, _):
        candidate = PostBattleReport(gang=gang, battle=battle)
        _require_editor(candidate, actor)
        if battle is not None and not battle.gangs.filter(pk=gang.pk).exists():
            raise Refusal("This gang is not a participant in this battle.")
        existing = PostBattleReport.objects.filter(
            gang=gang, request_key=request_key
        ).first()
        if existing is not None:
            if existing.battle_id != (battle.pk if battle else None):
                raise Refusal("That request reference belongs to a different report.")
            return existing
        if battle is not None:
            existing = PostBattleReport.objects.filter(gang=gang, battle=battle).first()
            if existing is not None:
                return existing
        date = date or (battle.date if battle else timezone.localdate())
        return PostBattleReport.objects.create(
            gang=gang,
            battle=battle,
            creator=actor,
            last_editor=actor,
            request_key=request_key,
            date=date,
            gang_action_terms=report_actions.capture(
                gang, actor=actor, battle=battle, date=date
            ),
            reference=str(reference).strip()[:200],
            draft=_draft(payload or {}),
        )


def _check_version(report, generation, revision):
    if report.state != PostBattleReport.State.DRAFT:
        raise Refusal(
            "These results have already been applied. Open a correction to change them."
        )
    if str(report.generation) != str(generation) or report.draft_revision != revision:
        raise Refusal(
            "This draft changed in another tab. Reload it before saving your changes."
        )


def save_draft(report, *, actor, generation, revision, payload):
    payload = _draft(payload)
    with _locked(report.gang, report.battle, report) as (_, _, report):
        _require_editor(report, actor)
        _check_version(report, generation, revision)
        report.draft = payload
        report.draft_revision += 1
        report.last_editor = actor
        report.save(
            update_fields=["draft", "draft_revision", "last_editor", "modified"]
        )
        return report


def start_correction(
    report, *, actor, expected_sequence=None, expected_generation=None
):
    with _locked(report.gang, report.battle, report) as (_, _, report):
        _require_editor(report, actor)
        # Starting a correction rotates generation. A retry can reopen that draft,
        # but must never open another correction after it has been applied.
        if expected_sequence is not None and (
            report.latest_sequence != expected_sequence
            or not report.latest_sequence
            or (
                report.state != PostBattleReport.State.DRAFT
                and str(report.generation) != expected_generation
            )
        ):
            raise Refusal(
                "The results have changed. Review the latest revision before making a correction."
            )
        if report.state == PostBattleReport.State.DRAFT:
            return report
        report.draft = normalise(
            report.revisions.get(sequence=report.latest_sequence).inputs
        )
        report.generation = uuid4()
        report.draft_revision = 0
        report.state = PostBattleReport.State.DRAFT
        report.last_editor = actor
        report.save(
            update_fields=[
                "draft",
                "generation",
                "draft_revision",
                "state",
                "last_editor",
                "modified",
            ]
        )
        return report


def _integer(value, label, errors):
    try:
        number = int(value or 0)
        if (
            isinstance(value, bool)
            or str(value or 0).strip() != str(number)
            or not 0 <= number <= 1000000
        ):
            raise ValueError
        return number
    except TypeError, ValueError:
        errors.append(f"Enter a whole number from 0 to 1,000,000 for {label}.")
        return 0


def _options(slot, computed):
    return {
        item.key: item
        for group in build_choice_offer(slot, computed).groups
        for item in group.options
        if item.thing is not None
    }


def _selected_content(raw_models):
    """Hydrate submitted identities in batches; eligibility is checked separately."""
    ids = defaultdict(set)
    allowed = {label.lower(): label for label in ASSIGNABLE_FIELDS.values()}
    for model in raw_models:
        for effect in model.get("effects", []):
            ids["library.pickable"].add(str(effect.get("pick", "")))
            answers = effect.get("choices") or {}
            for values in answers.values() if isinstance(answers, dict) else ():
                for value in values if isinstance(values, list) else ():
                    label, _, pk = str(value).partition(":")
                    if label in allowed:
                        ids[label].add(pk)
    things = []
    for label, values in ids.items():
        model = apps.get_model(allowed[label])
        valid = []
        for value in values:
            try:
                valid.append(model._meta.pk.to_python(value))
            except ValidationError, ValueError, TypeError:
                pass
        things.extend(model.objects.filter(pk__in=valid))
    return things


def _fields(obj):
    return {f.attname: str(getattr(obj, f.attname)) for f in obj._meta.concrete_fields}


def _effect_steps(thing, index, errors, facts, active):
    statuses = []
    for modifier, _ in index.for_thing(thing):
        effect = modifier.effect
        facts.append(
            [
                _fields(modifier),
                _fields(effect) if effect else None,
                _fields(modifier.scope),
            ]
        )
        if isinstance(effect, OpSetsStatus):
            statuses.append(effect.status)
        elif isinstance(effect, OpChangesCounter):
            if not active:
                errors.append(
                    f"Counter tracking must be active before applying {thing}."
                )
        elif effect is not None and getattr(effect, "is_stored", False):
            errors.append(
                f"{thing} has a stored effect that cannot be recorded here. Resolve it separately before continuing."
            )
    return statuses


def _project_status(card, statuses):
    for status in statuses:
        if card.miniature.status != status:
            card.miniature.status = status
            card.miniature.status_revision += 1


def _project_effect(
    card, computed, slot, thing, raw, result, index, writes, facts, active
):
    """Add hypothetical nodes and resolve only the questions this occurrence adds."""
    occurrence = result.id
    starting_status_revision = card.current_status_revision
    root_key = f"post-battle:{occurrence}"
    nodes = {root_key}
    starting = compute(card, index)
    earlier_status_choices = {
        (q.anchor.key, q.identity.pk, q.status_revision)
        for q in starting.choices
        if q.status_revision is not None
    }
    card.roots.append(
        Node(
            thing,
            root_key,
            caused_by_key=slot.anchor.key,
            chosen_for_key=slot.anchor.key,
            chosen_for_slot_id=slot.slot.pk,
            chosen_for_status_revision=slot.status_revision,
            acquired=timezone.now(),
        )
    )
    writes.append(
        (
            occurrence,
            root_key,
            slot.anchor.key,
            slot.slot,
            None,
            thing,
            card.miniature,
            slot.anchor.key,
        )
    )
    statuses = _effect_steps(thing, index, result_errors := [], facts, active)
    result.statuses.extend(statuses)
    if statuses:
        result.status_from_follow_up = slot.slot.follows_status
    _project_status(card, statuses)
    answers = raw.get("choices") or {}
    if not isinstance(answers, dict):
        result_errors.append(f"The choices for {thing} are invalid.")
        answers = {}
    asked = set()
    legacy_keys = set()
    for _ in range(5):
        computed = compute(card, index)
        pending = [
            q
            for q in computed.choices
            if (
                q.anchor.key in nodes
                or (
                    q.status_revision is not None
                    and (q.anchor.key, q.identity.pk, q.status_revision)
                    not in earlier_status_choices
                    and not q.is_full
                )
            )
            and (q.anchor.key, q.identity.pk, q.status_revision) not in asked
        ]
        if not pending:
            break
        for question in pending:
            asked.add(
                (question.anchor.key, question.identity.pk, question.status_revision)
            )
            key = f"{question.anchor.key}:{question.identity._meta.model_name}:{question.identity.pk}"
            legacy_chosen = []
            if question.status_revision is not None:
                base_key = key
                # Relative revisions distinguish transitions within this result
                # and keep selections stable when a correction replays it.
                key = f"{root_key}:{base_key}:status-{question.status_revision - starting_status_revision}"
                # Drafts written before revision keys identify only the first
                # use of a status choice, never a later transition's selection.
                if base_key in answers and base_key not in legacy_keys:
                    legacy_keys.add(base_key)
                    legacy_chosen = answers[base_key]
            offered = _options(question, computed)
            chosen = answers.get(key, legacy_chosen)
            if not isinstance(chosen, list) or any(
                not isinstance(value, str) for value in chosen
            ):
                chosen = []
                result_errors.append(f"The choices for {thing} are invalid.")
            result.questions.append(
                ChoiceQuestion(
                    key,
                    question.kind_label,
                    [Option(k, v.name, v.band) for k, v in offered.items()],
                    chosen,
                    question.min_picks,
                    question.max_picks,
                    follows_status=question.status_revision is not None,
                )
            )
            if not question.min_picks <= len(chosen) <= question.max_picks:
                result_errors.append(
                    f"Choose {question.min_picks} to {question.max_picks} {question.kind_label.lower()} for {thing}."
                )
            if (
                question.slot
                and question.slot.assigned_to == Slot.WillBeAssignedTo.GANG
            ) or (question.offer and question.offer.will_be_assigned_to == "gang"):
                result_errors.append(
                    f"{thing} asks for a gang-wide choice. Resolve it separately before continuing."
                )
                continue
            if (
                question.slot
                and not question.slot.slot_type.allows_repeats
                and len(set(chosen)) != len(chosen)
            ):
                result_errors.append(f"Choose different {question.kind_label.lower()}.")
            for number, selected in enumerate(chosen):
                option = offered.get(selected)
                if option is None:
                    result_errors.append(
                        f"Choose an available {question.kind_label.lower()} for {thing}."
                    )
                    continue
                node_key = f"{key}:{number}"
                nodes.add(node_key)
                card.roots.append(
                    Node(
                        option.thing,
                        node_key,
                        caused_by_key=root_key
                        if question.status_revision is not None
                        else question.anchor.key,
                        chosen_for_key=question.anchor.key,
                        chosen_for_status_revision=question.status_revision,
                        chosen_for_slot_id=question.slot.pk if question.slot else None,
                        chosen_for_offer_id=question.offer.pk
                        if question.offer
                        else None,
                        acquired=timezone.now(),
                    )
                )
                writes.append(
                    (
                        occurrence,
                        node_key,
                        question.anchor.key,
                        question.slot,
                        question.offer,
                        option.thing,
                        card.miniature,
                        root_key
                        if question.status_revision is not None
                        else question.anchor.key,
                    )
                )
                statuses = _effect_steps(
                    option.thing, index, result_errors, facts, active
                )
                result.statuses.extend(statuses)
                if statuses:
                    result.status_from_follow_up = question.status_revision is not None
                _project_status(card, statuses)
    else:
        result_errors.append(f"{thing} has too many linked choices to record here.")
    known = {q.key for q in result.questions} | legacy_keys
    if any(value for key, value in answers.items() if key not in known):
        result_errors.append(
            f"Some choices no longer belong to {thing}. Check its choices again."
        )
    return result_errors


def _remove_nodes(nodes, removed):
    kept = []
    for node in nodes:
        if str(node.key) not in removed:
            node.children = _remove_nodes(node.children, removed)
            kept.append(node)
    return kept


def xp_eligible_models(report, *, actor, payload):
    """The ids of models whose XP this report can change."""
    plan = preview_report(report, actor=actor, payload=payload)
    return {model.id for model in plan.models if model.xp_available}


@dataclass
class _ProjectedCounter:
    value: int
    assignment_id: str | None
    counter: Counter


def _project_counters(
    card, index, plan, result, facts, manual=None, *, restrict_xp=False
):
    """Mirror the ordered stored tallies, without writing or hiding a clamp.

    ``manual`` is the change this report still has to make to each counter
    by hand, keyed by assignment id. Returns result deltas for counters other
    than XP, newly created counters, and projected stored balances keyed by
    library counter, and the stored XP change.
    """
    manual = manual or {}
    effect_deltas = defaultdict(int)
    xp_delta = result.xp_change
    created: dict[object, _ProjectedCounter] = {}
    counters: dict[object, list[_ProjectedCounter]] = {}
    by_assignment: dict[str, _ProjectedCounter] = {}
    for node in card.all_nodes():
        if (
            isinstance(node.assignable, Counter)
            and node.assignment
            and not node.broadcast
        ):
            value = getattr(node.assignment, "counter_value", None)
            held = _ProjectedCounter(
                value.value if value else node.assignable.minimum,
                str(node.assignment.pk),
                node.assignable,
            )
            counters.setdefault(node.assignable.pk, []).append(held)
            by_assignment[str(node.assignment.pk)] = held
    reversed_deltas = defaultdict(int)
    for _, root, events in plan._removals:
        for event in events:
            if event.kind == LedgerEvent.Kind.TALLIED and event.counter_delta:
                reversed_deltas[str(event.assignment_id)] -= event.counter_delta
                if (
                    str(root.miniature_root_id) == result.id
                    and event.assignment is not None
                    and event.assignment.counter_id
                    and event.assignment.counter.name.casefold()
                    == XP_COUNTER.casefold()
                ):
                    xp_delta -= event.counter_delta
    for key, delta in reversed_deltas.items():
        held = by_assignment.get(key)
        if held is not None:
            held.value += delta
            if held.counter.name.casefold() != XP_COUNTER.casefold():
                effect_deltas[key] += delta
    if result.xp_assignment_id in by_assignment:
        by_assignment[result.xp_assignment_id].value += result.xp_change
    for key, delta in manual.items():
        if key in by_assignment:
            by_assignment[key].value += delta
            if by_assignment[key].counter.name.casefold() == XP_COUNTER.casefold():
                if restrict_xp and delta > 0:
                    result.errors.append(xp_blocked_message(XP_ROLE, result.name))
                xp_delta += delta
    moved = {key for key, delta in reversed_deltas.items() if delta} | {
        key for key, delta in manual.items() if delta
    }
    if result.xp_change:
        moved.add(result.xp_assignment_id)
    intermediate = [value for key, value in by_assignment.items() if key in moved]
    if any(held.value < 0 for held in intermediate):
        result.errors.append(
            "These corrections would take a counter below zero. Correct its later changes first."
        )
    elif any(held.value < held.counter.minimum for held in intermediate):
        result.errors.append(
            "These corrections would take a counter below its minimum. Correct its later changes first."
        )
    for _, _, _, _, _, thing, miniature, _ in plan._writes:
        if str(miniature.pk) != result.id:
            continue
        for modifier, _ in index.for_thing(thing):
            effect = modifier.effect
            if not isinstance(effect, OpChangesCounter):
                continue
            matches = counters.get(effect.counter_id, [])
            if len(matches) > 1:
                result.errors.append(
                    f"{thing} has more than one matching counter. Resolve it separately."
                )
                continue
            if not matches:
                counter = effect.counter
                matches = [_ProjectedCounter(counter.minimum, None, counter)]
                counters[effect.counter_id] = matches
                created[effect.counter_id] = matches[0]
            held = matches[0]
            before = held.value
            if effect.mode == OpChangesCounter.Mode.ADD:
                held.value = max(held.counter.minimum, held.value + effect.amount)
            elif effect.mode == OpChangesCounter.Mode.SUBTRACT:
                held.value = max(held.counter.minimum, held.value - effect.amount)
            else:
                held.value = max(held.counter.minimum, effect.amount)
            facts.append(
                [
                    "stored-counter",
                    result.id,
                    str(effect.pk),
                    held.assignment_id,
                    held.value - before,
                ]
            )
            if (
                held.counter.name.casefold() != XP_COUNTER.casefold()
                and held.assignment_id is not None
            ):
                effect_deltas[held.assignment_id] += held.value - before
            elif held.counter.name.casefold() == XP_COUNTER.casefold():
                # A correction can undo a loss. Only check new results here.
                if restrict_xp and held.value > before:
                    result.errors.append(xp_blocked_message(XP_ROLE, result.name))
                xp_delta += held.value - before
    local_sources = {
        node.assignable.pk
        for node in card.all_nodes()
        if isinstance(node.assignable, Counter)
        and not node.broadcast
        and not node.suppressed
    }
    return (
        effect_deltas,
        created,
        {
            key: max(values[0].counter.minimum, values[0].value)
            for key, values in counters.items()
            if key in local_sources or key in created
        },
        xp_delta,
    )


def _recorded_notes(report):
    """The note each model last had added to its notes by this report."""
    notes = {}
    if not report.latest_sequence:
        return notes
    for receipt in (
        report.revisions.filter(sequence__lte=report.latest_sequence)
        .order_by("sequence")
        .values_list("receipt", flat=True)
    ):
        for model in receipt.get("models", []):
            if model.get("note_appended"):
                notes[model["id"]] = model["note_appended"]
    return notes


def note_paragraph(report, note):
    """The paragraph a report adds to a model's notes: the battle, its date,
    and the note, escaped, its line breaks kept."""
    title = report.battle.title if report.battle_id else report.reference
    when = date_format(report.date, "j F Y")
    heading = f"{title}, {when}" if title else when
    body = "<br>".join(escape(line) for line in note.splitlines())
    return f"<p><strong>{escape(heading)}:</strong> {body}</p>"


def _manual_xp_sources(report, old_models):
    """Keep an award's original counter, including receipts without a saved pin.

    Historical tallies identify assignments, while frozen model results identify
    their signed changes. Unmodified assignment ownership disambiguates equal
    changes; one remaining model and tally can be paired without trusting the
    assignment's present location. Anything still ambiguous stays unidentified.
    """
    pins = {
        key: model.get("xp_award_assignment_id") for key, model in old_models.items()
    }
    missing = {
        key
        for key, model in old_models.items()
        if model.get("xp", 0) and "xp_award_assignment_id" not in model
    }
    if not missing:
        return pins
    revisions = list(
        report.revisions.filter(sequence__lte=report.latest_sequence).order_by(
            "sequence"
        )
    )
    tallies = defaultdict(list)
    for event in LedgerEvent.objects.filter(
        post_battle_revision__report=report,
        post_battle_revision__sequence__lte=report.latest_sequence,
        kind=LedgerEvent.Kind.TALLIED,
        post_battle_occurrence__isnull=True,
        reversal_of__isnull=True,
    ).select_related("assignment"):
        tallies[event.post_battle_revision_id].append(event)
    historical_pins = {}
    contributions = {}
    for revision in revisions:
        models = {model["id"]: model for model in revision.inputs.get("models", [])}
        changes = {
            key: model.get("xp", 0) - contributions.get(key, 0)
            for key, model in models.items()
        }
        resolved = {}
        for delta in set(changes.values()) - {0}:
            pending_models = {key for key, change in changes.items() if change == delta}
            pending_events = [
                event
                for event in tallies[revision.pk]
                if event.counter_delta == delta and event.assignment_id
            ]
            for key in list(pending_models):
                matches = [
                    event
                    for event in pending_events
                    if str(event.assignment.miniature_root_id) == key
                    and event.assignment.modified <= event.created
                ]
                if len(matches) == 1:
                    event = matches[0]
                    resolved[key] = str(event.assignment_id)
                    pending_models.remove(key)
                    pending_events.remove(event)
            if len(pending_models) == len(pending_events) == 1:
                resolved[pending_models.pop()] = str(pending_events[0].assignment_id)
        for key, model in models.items():
            if "xp_award_assignment_id" in model:
                historical_pins[key] = model["xp_award_assignment_id"]
            elif model.get("xp", 0):
                if not contributions.get(key, 0):
                    historical_pins[key] = resolved.get(key)
                elif changes[key] and resolved.get(key) != historical_pins.get(key):
                    historical_pins[key] = None
            contributions[key] = model.get("xp", 0)
    pins.update({key: historical_pins.get(key) for key in missing})
    return pins


def _recorded_xp_awards(report, previous):
    """Recover a report's cumulative award independently of later XP changes."""
    if previous is None:
        return {}
    models = previous.receipt.get("models", [])
    if all("battle_xp_award" in model for model in models):
        return {model["id"]: model["battle_xp_award"] for model in models}
    awards = {
        model["id"]: model.get("xp", 0) for model in previous.inputs.get("models", [])
    }
    event_models = {
        event_id: occurrence["model_id"]
        for occurrence in previous.receipt.get("occurrences", {}).values()
        for event_id in occurrence.get("event_ids", [])
    }
    for event_id, delta in LedgerEvent.objects.filter(
        pk__in=event_models,
        kind=LedgerEvent.Kind.TALLIED,
        assignment__counter__name__iexact=XP_COUNTER,
    ).values_list("pk", "counter_delta"):
        model_id = event_models[str(event_id)]
        awards[model_id] = awards.get(model_id, 0) + (delta or 0)
    return awards


PARTICIPATION_REQUIRED = "Confirm which models took part before applying these results."


def preview_report(report, *, actor, payload=None):
    from n26.core import alliance_reports
    from n26.core.alliance_injury import plan_injuries
    from n26.core.hire_policy import xp_restricted_ids

    _require_editor(report, actor)
    payload = normalise(_draft(report.draft if payload is None else payload))
    errors = []
    raw_models = payload.get("models", [])
    if (
        not isinstance(raw_models, list)
        or len(raw_models) > 200
        or any(not isinstance(m, dict) for m in raw_models)
    ):
        raw_models = []
        errors.append("The model results are invalid.")
    for raw in raw_models:
        if (
            not isinstance(raw.get("effects", []), list)
            or len(raw.get("effects", [])) > 20
            or any(not isinstance(e, dict) for e in raw.get("effects", []))
        ):
            raw["effects"] = []
            errors.append("A model's results are invalid.")
    previous = (
        report.revisions.filter(sequence=report.latest_sequence).first()
        if report.latest_sequence
        else None
    )
    old = normalise(previous.inputs if previous else {})
    old_models = {m["id"]: m for m in old.get("models", [])}
    recorded_xp_awards = _recorded_xp_awards(report, previous)
    xp_sources = _manual_xp_sources(report, old_models)
    old_occurrences = previous.receipt.get("occurrences", {}) if previous else {}
    # Each model's status before the report was first applied.
    first = (
        report.revisions.filter(sequence=1).only("receipt").first()
        if previous
        else None
    )
    started = {
        m["id"]: m["status_before"]
        for m in (first.receipt.get("models", []) if first else [])
        if m.get("status_before") in Status.values
    }
    credit_field_errors = {}
    lines = _credit_lines(payload.get("credit_lines"), errors, credit_field_errors)
    credit_events = _credit_events(lines, old["credit_lines"])
    inputs = {
        "schema": 2,
        "credit_lines": lines,
        "gang_counters": {},
        "participation_confirmed": payload.get("participation_confirmed") is True,
        "models": [],
    }
    if not inputs["participation_confirmed"]:
        errors.append(PARTICIPATION_REQUIRED)
    change = sum(amount for amount, _ in credit_events)
    credits_after = report.gang.credits + change
    plan = PostBattlePlan(
        False,
        errors,
        [],
        report.gang.credits,
        credits_after,
        change,
        "",
        inputs,
        credits_total=sum(line["amount"] for line in lines),
        credit_lines=lines,
        credit_field_errors=credit_field_errors,
        correcting=previous is not None,
        _credit_events=credit_events,
    )
    if report.gang.credits_unlimited:
        plan.credits_before = plan.credits_after = None
    gang_card = build_gang_card(report.gang)
    restricted_xp = xp_restricted_ids(report.gang)
    from n26.core.alliance_injury import injury_choices
    from n26.core.models.alliance import AllianceAgreement

    delegate_sources = set(
        AllianceAgreement.objects.filter(
            source__gang=report.gang,
        ).values_list("source_id", flat=True)
    )
    # A fresh delegate hired by this report was not a participant. Omit
    # them from corrections, including when reversing the original injury.
    roster = Miniature.objects.filter(
        membership__gang=report.gang, membership__archived=False
    )
    if old_occurrences:
        roster = roster.exclude(
            replacement_for__injury_id__in=[
                item["root_id"] for item in old_occurrences.values()
            ]
        )
    miniatures = {
        m.pk: m
        for m in roster.select_related("membership__caused_by__miniature_root")
        if m.status != Status.LEFT or str(m.pk) in old_models
    }
    gang_card.members = {
        pk: card for pk, card in gang_card.members.items() if pk in miniatures
    }
    for pk, card in gang_card.members.items():
        card.miniature = miniatures[pk]
    selected = _selected_content(raw_models)
    index = build_modifier_index(
        [*carriers(gang_card, *gang_card.members.values()), *selected]
    )
    gang_computed = compute_gang(gang_card, index)
    facts = []
    if report.gang_action_terms is not None and report.battle_id:
        facts.append(
            ["battle", report.battle.pk, report.battle.date, report.battle.revision]
        )
    entered = read_changes(payload.get("gang_counters"), errors)
    recorded = old.get("gang_counters") or {}
    # A result's stored effect tallies the counter of whoever it lands on,
    # and every result here lands on a model, so no result moves a gang
    # counter: the gang's lines have no effect part.
    plan.gang_counters, counter_errors = plan_changes(
        held_counters(gang_card.all_nodes(), gang_computed.counters),
        entered,
        recorded,
        readings=projection_sources(gang_card.all_nodes(), gang_computed.counters),
        names={
            line["assignment_id"]: line["name"]
            for line in (previous.receipt if previous else {}).get("gang_counters", [])
        },
    )
    errors.extend(counter_errors)
    inputs["gang_counters"] = entries(plan.gang_counters, entered, recorded)
    facts.append(
        ["gang-counters", [change.assignment_id for change in plan.gang_counters]]
    )
    submitted = {str(m.get("id")): m for m in raw_models}
    if len(submitted) != len(raw_models):
        errors.append("Each model can appear only once in a report.")
    current_ids = {str(pk) for pk in gang_card.members}
    historical = alliance_reports.former_members(
        report, current_ids, payload, submitted, old_models, errors
    )
    if set(old_models) - set(submitted) - historical:
        errors.append(
            "Include every model from the applied report when making a correction."
        )
    if (set(submitted) | set(old_models)) - current_ids - historical:
        errors.append(
            "A model in this report is no longer on this gang's roster. Restore it before correcting these results."
        )
    recorded_counter_names = {
        model["id"]: {
            line["assignment_id"]: line["name"] for line in model.get("counters", [])
        }
        for model in (previous.receipt if previous else {}).get("models", [])
    }
    recorded_notes = _recorded_notes(report)
    occurrences = set()
    choices_cache = {}
    active = is_active()
    assignments = {
        str(n.key): n.assignment
        for card in [gang_card, *gang_card.members.values()]
        for n in card.all_nodes()
        if n.assignment is not None
    }
    assignments.update(
        {
            str(node.key): node.assignment
            for root in gang_card.stash_roots
            for node in root.walk()
            if node.assignment is not None
        }
    )
    removed = set()
    all_specs = {str(e.get("id")): e for m in raw_models for e in m.get("effects", [])}
    for occurrence, held in old_occurrences.items():
        if held["model_id"] in historical or all_specs.get(occurrence) == held["input"]:
            plan._retained[occurrence] = held
            continue
        root = assignments.get(held["root_id"])
        if (
            root is None
            or root.archived
            or str(root.miniature_root_id) != held["model_id"]
        ):
            errors.append(
                f"{held['name']} has already been removed or moved since it was recorded. Correct it separately first."
            )
            continue
        descendants = {str(a.pk) for a in subtree(root) if not a.archived} | {
            str(root.pk)
        }
        if descendants != set(held["assignment_ids"]):
            errors.append(
                f"{held['name']} has changed since it was recorded. Correct it separately first."
            )
            continue
        events = list(
            LedgerEvent.objects.filter(pk__in=held["event_ids"]).select_related(
                "assignment__counter_value", "assignment__counter"
            )
        )
        for event in events:
            if event.kind == LedgerEvent.Kind.TALLIED and event.counter_delta:
                counter = event.assignment
                value = getattr(counter, "counter_value", None) if counter else None
                if (
                    counter is None
                    or counter.archived
                    or str(counter.pk) in descendants
                    or value is None
                ):
                    errors.append(
                        f"{held['name']} changed a counter that cannot be safely reversed. Correct that counter separately first."
                    )
        plan._removals.append((occurrence, root, events))
        removed.update(descendants)
        facts.append(["remove", occurrence, sorted(descendants)])
    # What results this report applied before added to each model's
    # counters, kept or taken back: part of the reading now, so the
    # counter table can show where each counter started.
    earlier_results = defaultdict(lambda: defaultdict(int))
    kept = {
        event_id: held["model_id"]
        for held in plan._retained.values()
        for event_id in held["event_ids"]
    }
    for event in LedgerEvent.objects.filter(
        pk__in=kept, kind=LedgerEvent.Kind.TALLIED
    ).exclude(counter_delta=0):
        if event.counter_delta is not None:
            earlier_results[kept[str(event.pk)]][str(event.assignment_id)] += (
                event.counter_delta
            )
    for _, root, events in plan._removals:
        for event in events:
            if event.kind == LedgerEvent.Kind.TALLIED and event.counter_delta:
                earlier_results[str(root.miniature_root_id)][
                    str(event.assignment_id)
                ] += event.counter_delta
    status_removals = {
        str(root.miniature_root_id)
        for _, root, events in plan._removals
        if any(event.kind == LedgerEvent.Kind.STATUS_SET for event in events)
    }
    recorded_models = {
        m["id"]: m for m in (previous.receipt if previous else {}).get("models", [])
    }
    # Older receipts need the last report. A departure can only be reversed
    # when its own status event is among the removed results.
    check_last_status = {
        model_id
        for model_id in status_removals
        if model_id in started
        and (
            recorded_models.get(model_id, {}).get("status_revision_after") is None
            or recorded_models.get(model_id, {}).get("status_after") == Status.LEFT
        )
    }
    last_status = {
        str(model_id): (report_id, event_id)
        for model_id, report_id, event_id in LedgerEvent.objects.filter(
            miniature_id__in=check_last_status, kind=LedgerEvent.Kind.STATUS_SET
        )
        .order_by("miniature_id", "-created", "-pk")
        .distinct("miniature_id")
        .values_list("miniature_id", "post_battle_revision__report_id", "pk")
    }
    removed_status_events = {
        event.pk
        for _, _, events in plan._removals
        for event in events
        if event.kind == LedgerEvent.Kind.STATUS_SET
    }
    from n26.core.access import actions_for
    from n26.core.allowances import preview_battle_allowances
    from n26.library.models import Action

    battle_rules = {
        action.pk: action
        for action in Action.objects.filter(
            battle_allowance_rule__isnull=False
        ).select_related("battle_allowance_rule")
    }
    battle_allowances = list(
        report.action_allowances.select_related("action").prefetch_related("records")
    )
    for model_id, card in gang_card.members.items():
        model_id = str(model_id)
        miniature = card.miniature
        owner = miniature.owned_by
        raw = submitted.get(model_id, {})
        before = old_models.get(model_id, {})
        model_errors = []
        card.roots = _remove_nodes(card.roots, removed)
        card.miniature = copy(miniature)
        facts.append(["status-revision", model_id, miniature.status_revision])
        # Re-open a status condition before replacing the result that settled it.
        # This is a real correction transition when applied, not a reuse of an
        # earlier choice revision.
        if model_id in status_removals and model_id in started:
            recorded = recorded_models.get(model_id, {})
            expected_revision = recorded.get("status_revision_after")
            last_report, last_event = last_status.get(model_id, (None, None))
            # Legacy receipts have no revision; their latest status transition
            # must still belong to this report.
            changed_since = (
                miniature.status_revision != expected_revision
                if expected_revision is not None
                else last_report != report.pk
            )
            if miniature.status != recorded.get("status_after") or changed_since:
                model_errors.append(
                    "This model's status has changed since these results. Keep its recorded status results when correcting this report."
                )
            elif (
                miniature.status == Status.LEFT
                and last_event not in removed_status_events
            ):
                model_errors.append(
                    "Correct the departure result before changing this model’s earlier injuries."
                )
            elif (
                miniature.status == Status.LEFT
                and miniature.membership.caused_by_id not in delegate_sources
                and miniature.membership.caused_by is not None
                and miniature.membership.caused_by.archived
            ):
                # A delegation loss has its own reversal that also restores
                # the agreement. An ordinary injury cannot restore a hire.
                model_errors.append(
                    "This temporary hire has ended. Keep the recorded departure."
                )
            else:
                # Restore the status before the earliest removed result.
                # A deferred follow-up starts in its condition's status;
                # removing its earlier parent result also reverses that status.
                # Receipt mappings do not preserve chronological order.
                restore = next(
                    (
                        old_occurrences[occurrence].get(
                            "status_before", started[model_id]
                        )
                        for occurrence, root, events in sorted(
                            plan._removals,
                            key=lambda removal: (removal[1].created, removal[1].pk),
                        )
                        if str(root.miniature_root_id) == model_id
                        and any(
                            event.kind == LedgerEvent.Kind.STATUS_SET
                            for event in events
                        )
                    ),
                    started[model_id],
                )
                plan._status_restores[model_id] = restore
                _project_status(card, [restore])
        computed = compute(card, index)
        xp_nodes = [
            n
            for n in card.all_nodes()
            if isinstance(n.assignable, Counter)
            and n.assignable.name.casefold() == XP_COUNTER.casefold()
            and not n.broadcast
            and n.assignment is not None
            and not n.suppressed
        ]
        xp_blocked = _xp_blocked(xp_nodes, active)
        # Keep a prior award editable so a correction can reduce it.
        restricted = model_id in restricted_xp
        if restricted and not before.get("xp") and not xp_blocked:
            xp_blocked = XP_ROLE
        xp_assignment = xp_nodes[0].assignment if len(xp_nodes) == 1 else None
        xp_readings = [
            r.value
            for r in counter_readings(card, computed)
            if r.thing.name.casefold() == XP_COUNTER.casefold()
        ]
        xp_before = sum(xp_readings)
        xp_errors = []
        xp = _integer(raw.get("xp"), f"{miniature.name}'s XP", xp_errors)
        xp_change = xp - before.get("xp", 0)
        if xp_change and xp_blocked:
            xp_errors.append(xp_blocked_message(xp_blocked, "This model"))
        elif restricted and xp_change > 0:
            xp_errors.append(xp_blocked_message(XP_ROLE, "This model"))
        xp_source = xp_sources.get(model_id)
        if before.get("xp", 0):
            if xp_change and (
                xp_source is None
                or xp_assignment is None
                or str(xp_assignment.pk) != xp_source
                or xp_assignment.miniature_root_id != miniature.pk
                or xp_assignment.gang_root_id != report.gang_id
                or xp_assignment.archived
            ):
                xp_errors.append(
                    "You cannot correct this XP award because its original XP counter is unavailable or has changed. Adjust the XP separately."
                )
        elif xp and xp_assignment is not None:
            xp_source = str(xp_assignment.pk)
        primary = next(
            (n.assignable for n in card.all_nodes() if n.is_primary_profile), None
        )
        vehicle = primary is not None and primary.profile_type.name == "Vehicle"
        result = ModelResult(
            model_id,
            miniature.name,
            miniature.status,
            label_for(miniature.status, vehicle),
            xp_before,
            xp_before + xp_change,
            xp_change,
            str(xp_assignment.pk) if xp_assignment else None,
            xp_blocked,
            xp_award_assignment_id=xp_source,
            xp_recorded=before.get("xp", 0),
            is_vehicle=vehicle,
            profile_name=str(primary) if primary else "",
            owned_by=owner.name if owner else "",
            owned_by_id=str(owner.pk) if owner else "",
            errors=model_errors,
            participated=raw.get("participated") is True,
        )
        for error in xp_errors:
            result.add_field_error("xp", error)
        plan.models.append(result)
        eligible = {}
        choices = computed.choices
        if miniature.membership.caused_by_id in delegate_sources:
            result.is_delegate = True
            choices = [
                *injury_choices(choices),
                *(
                    choice
                    for choice in choices
                    if choice.slot
                    and choice.slot.follows_status
                    and not choice.slot.slot_type.is_lasting_effect
                ),
            ]
        for slot in choices:
            if (
                slot.slot is None
                or not (
                    slot.slot.slot_type.is_lasting_effect or slot.slot.follows_status
                )
                or slot.slot.assigned_to == Slot.WillBeAssignedTo.GANG
            ):
                continue
            anchor = slot.anchor.assignment
            if anchor is None:
                anchor = assignments.get(str(slot.anchor.key))
            if anchor is None:
                continue
            key = f"{anchor.pk}:{slot.slot.pk}"
            if slot.slot.follows_status and slot.is_full:
                result.effect_slots.append(
                    EffectSlot(key, slot.slot.slot_type.name, [])
                )
                continue
            cache_key = str(slot.slot.pk)
            if cache_key not in choices_cache:
                choices_cache[cache_key] = _options(replace(slot, picks=[]), computed)
            options = choices_cache[cache_key]
            eligible[key] = (slot, options)
            result.effect_slots.append(
                EffectSlot(
                    key,
                    # The table's kind, singular: one row is one result.
                    # The slot's own label is the card's heading, often
                    # plural ("Lasting Injuries").
                    slot.slot.slot_type.name,
                    [Option(str(v.thing.pk), v.name, v.band) for v in options.values()],
                )
            )
        normalized_effects = []
        implied = []
        implied_by = []
        implied_follow_ups = []
        new_counts = defaultdict(int)
        for raw_effect in raw.get("effects", []):
            try:
                occurrence = str(UUID(str(raw_effect.get("id"))))
            except ValueError, TypeError, AttributeError:
                model_errors.append(
                    "A result has an invalid reference. Remove it and add it again."
                )
                continue
            if occurrence in occurrences:
                model_errors.append("Each result needs its own reference.")
                continue
            occurrences.add(occurrence)
            spec = {
                "id": occurrence,
                "slot": str(raw_effect.get("slot", "")),
                "pick": str(raw_effect.get("pick", "")),
                "choices": raw_effect.get("choices") or {},
            }
            normalized_effects.append(spec)
            if occurrence in plan._retained:
                held = plan._retained[occurrence]
                if held["model_id"] != model_id:
                    model_errors.append(
                        f"{held['name']} was recorded on another model and cannot move."
                    )
                # A resolved status can hide its table. The recorded result
                # still carries its kind, already hydrated with the gang card.
                root = assignments.get(held["root_id"])
                if (
                    root is not None
                    and root.pickable is not None
                    and not any(s.key == spec["slot"] for s in result.effect_slots)
                ):
                    result.effect_slots.append(
                        EffectSlot(spec["slot"], root.pickable.slot_type.name, [])
                    )
                questions = [
                    ChoiceQuestion(
                        **(
                            q
                            | {"options": [Option(**option) for option in q["options"]]}
                        )
                    )
                    for q in held.get("questions", [])
                ]
                result.effects.append(
                    EffectResult(
                        occurrence,
                        held["name"],
                        spec["slot"],
                        spec["pick"],
                        questions=questions,
                    )
                )
                continue
            slot, offered = eligible.get(spec["slot"], (None, {}))
            option = next(
                (v for v in offered.values() if str(v.thing.pk) == spec["pick"]), None
            )
            if slot is None or option is None or not isinstance(option.thing, Pickable):
                model_errors.append("Choose a result from one of this model's tables.")
                continue
            new_counts[spec["slot"]] += 1
            if len(slot.picks) + new_counts[spec["slot"]] > slot.max_picks:
                model_errors.append(
                    f"There is no space for another {slot.kind_label.lower()}."
                )
            effect = EffectResult(occurrence, option.name, spec["slot"], spec["pick"])
            result.effects.append(effect)
            facts.append(["effect", model_id, spec])
            plan._effect_statuses[occurrence] = card.miniature.status
            model_errors.extend(
                _project_effect(
                    card,
                    computed,
                    slot,
                    option.thing,
                    spec,
                    effect,
                    index,
                    plan._writes,
                    facts,
                    active,
                )
            )
            implied.extend(effect.statuses[-1:])
            implied_by.extend((effect.name, status) for status in effect.statuses[-1:])
            if effect.statuses:
                implied_follow_ups.append(effect.status_from_follow_up)
        explicit = str(raw.get("status", ""))
        if explicit and explicit not in MANUAL_STATUSES:
            result.add_field_error("status", "Choose a valid final status.")
            explicit = ""
        removing_status = model_id in status_removals
        # A result this correction replaces set the status the model has
        # now. The status follows the new results instead: the last one
        # that sets a status, or the status the model had before this
        # report when none does. A kept result may have set it too, so
        # with one on the model the player chooses.
        followed = None
        if removing_status:
            keeps_a_result = any(
                held["model_id"] == model_id for held in plan._retained.values()
            )
            if implied:
                followed = implied[-1]
            elif model_id in plan._status_restores:
                followed = plan._status_restores[model_id]
            elif not keeps_a_result:
                followed = started.get(model_id)
        if Status.LEFT in implied:
            # A departure is terminal even when a second wound also implies Recovery.
            if explicit:
                result.add_field_error(
                    "status",
                    "Remove the departure result before setting a different status.",
                )
            implied = [Status.LEFT]
            followed = Status.LEFT
        elif (
            miniature.status == Status.LEFT
            and not removing_status
            and (explicit or implied)
        ):
            result.add_field_error(
                "status",
                "Correct the departure result before changing this model’s status.",
            )
        current_label = label_for(miniature.status, vehicle)
        if not explicit:
            if len(set(implied)) > 1:
                said = [
                    f"{name} makes {miniature.name} {label_for(status, vehicle)}"
                    for name, status in dict.fromkeys(implied_by)
                ]
                listed = (
                    f"{', '.join(said[:-1])} and {said[-1]}"
                    if len(said) > 1
                    else said[0]
                )
                result.status_conflict = f"{listed}. Choose the final status."
            elif removing_status and followed is None:
                result.status_conflict = (
                    f"The result that made {miniature.name} {current_label} is "
                    "replaced. Choose the final status."
                )
            elif (
                not removing_status
                and miniature.status != Status.ACTIVE
                and Status.LEFT not in implied
                and implied
                and implied[-1] != miniature.status
                and not all(implied_follow_ups)
            ):
                name, status = implied_by[-1]
                verb = "leaves" if status == Status.ACTIVE else "makes"
                result.status_conflict = (
                    f"{name} {verb} {miniature.name} {label_for(status, vehicle)}, "
                    f"but {miniature.name}'s final status is {current_label}. "
                    "Choose the final status."
                )
            if result.status_conflict:
                result.add_field_error("status", result.status_conflict)
        status_changed = explicit and (
            not previous
            or explicit != before.get("status")
            or implied
            or removing_status
        )
        if status_changed:
            final_status = explicit
        elif followed is not None:
            final_status = followed
        else:
            final_status = implied[-1] if implied else miniature.status
        result.final_status = final_status
        if status_changed or implied or removing_status:
            plan._status_writes[model_id] = final_status
            facts.append(["status", model_id, miniature.status, final_status])
        disposition = str(raw.get("equipment", "keep"))
        if disposition not in {"keep", "stash", "lost"}:
            result.add_field_error(
                "equipment", "Choose what happens to this model's equipment."
            )
            disposition = "keep"
        if final_status != Status.DEAD:
            # The choice only applies to a dead model. The draft keeps it,
            # so it comes back if the model dies again; this report
            # records what was recorded before, which changes nothing.
            recorded = before.get("equipment", "keep")
            result.equipment_ignored = disposition != recorded
            disposition = recorded
        if (
            before.get("equipment", "keep") != "keep"
            and disposition != before["equipment"]
        ):
            result.add_field_error(
                "equipment",
                "Equipment already moved or lost cannot be reversed by this report. Correct it separately.",
            )
        gear = [
            n.assignment
            for n in card.all_nodes()
            if n.assignment is not None
            and not n.broadcast
            and is_possession(n.assignable)
            and n.assignment.parent_id is None
        ]
        result.equipment_names = [str(a.assignable) for a in gear]
        result.equipment_disposition = disposition
        if disposition != "keep" and disposition != before.get("equipment", "keep"):
            movable, affected, names, exclusions = equipment_plan(card, assignments)
            result.equipment_changed = True
            result.equipment_affected_names = names
            result.equipment_exclusions = exclusions
            plan._equipment[model_id] = (disposition, movable)
            facts.append(
                [
                    "equipment",
                    model_id,
                    disposition,
                    affected,
                    exclusions,
                ]
            )
        readings = counter_readings(card, computed)
        held = held_counters(card.all_nodes(), readings)
        entered = read_changes(raw.get("counters"), model_errors)
        recorded = before.get("counters") or {}
        held_ids = {counter.id for counter in held}
        # A counter the model no longer holds is not in the form, so what
        # the report recorded for it stands.
        manual = {
            key: (entered.get(key, 0) if key in held_ids else entered.get(key, value))
            - recorded.get(key, 0)
            for key, value in {**recorded, **entered}.items()
        }
        effect_deltas, created, projected, xp_delta = _project_counters(
            card, index, plan, result, facts, manual, restrict_xp=restricted
        )
        sources = projection_sources(card.all_nodes(), readings)
        totals = project_readings(sources, projected)
        xp_before = {}
        for reading in sources:
            if reading.thing.name.casefold() == XP_COUNTER.casefold():
                xp_before.setdefault(reading.thing.pk, reading.value)
        xp_keys = set(xp_before) | {
            key
            for key, projected in created.items()
            if projected.counter.name.casefold() == XP_COUNTER.casefold()
        }
        # Keep separate stored balances when duplicate XP counters are held.
        result.xp_after = result.xp_before + sum(
            totals.get(key, 0) - xp_before.get(key, 0) for key in xp_keys
        )
        result.counters, counter_errors = plan_changes(
            held,
            entered,
            recorded,
            effects=effect_deltas,
            readings=sources,
            projected=projected,
            names=recorded_counter_names.get(model_id, {}),
            change_on=f"{miniature.name}'s card",
            earlier=earlier_results.get(model_id, {}),
        )
        model_errors.extend(counter_errors)
        result.counters.extend(
            CounterChange(
                assignment_id="",
                name=str(projected.counter),
                before=0,
                manual=0,
                effect=projected.value,
                after=projected.value,
            )
            for projected in created.values()
            if projected.value and changeable_counter(projected.counter)
        )
        facts.append(["model-counters", model_id, sorted(held_ids)])
        note = str(raw.get("note") or "").replace("\r\n", "\n").strip()
        if len(note) > MAX_NOTE:
            result.add_field_error(
                "note", f"Keep the note to {MAX_NOTE:,} characters or fewer."
            )
        result.note = note
        result.note_recorded = recorded_notes.get(model_id, "")
        inputs["models"].append(
            {
                "id": model_id,
                "participated": result.participated,
                "xp": xp,
                "xp_award_assignment_id": xp_source,
                "status": explicit,
                "equipment": disposition,
                "effects": normalized_effects,
                "counters": entries(result.counters, entered, recorded),
                "note": note,
            }
        )
        result.battle_xp_award = recorded_xp_awards.get(model_id, 0) + xp_delta
        changes, allowance_facts, allowance_errors = preview_battle_allowances(
            report,
            miniature,
            result.battle_xp_award,
            accesses=actions_for(miniature, card=card, computed=compute(card, index))
            if active and battle_rules
            else [],
            rules=battle_rules if active else {},
            existing=battle_allowances,
        )
        plan._battle_allowances.extend(changes)
        result.battle_awards = [
            f"{'Earns' if allowance is None else 'Restores' if enabled else 'Puts on hold'} one use of {action}."
            for _, action, _, allowance, enabled in changes
        ]
        facts.extend(allowance_facts)
        model_errors.extend(allowance_errors)
        facts.append(["xp", model_id, result.xp_assignment_id])
        errors.extend(f"{miniature.name}: {error}" for error in model_errors)
    report_actions.plan_actions(report, payload, plan, previous, facts, miniatures)
    alliance_reports.validate_results(report, plan, miniatures, facts)
    plan_injuries(report, payload, plan, previous, facts, miniatures)
    if plan.credits_after is not None and plan.credits_after < 0:
        errors.append("The gang does not have enough credits to make this correction.")
    plan.review = sha256(
        json.dumps(facts, sort_keys=True, default=str).encode()
    ).hexdigest()
    if report.gang_action_terms is not None or plan.delegation:
        plan.review = signing.Signer(salt="n26.report-review").signature(
            f"{report.pk}/{report.generation}/{actor.pk}/{plan.review}"
        )
    plan.valid = not errors
    return plan


def apply_report(report, *, actor, generation, revision, submission_key, review):
    from n26.core.alliance_injury import apply_injuries, prepare_injuries

    submission_key = _uuid(submission_key, "The submission reference")
    with _locked(report.gang, report.battle, report) as (gang, _, report):
        _require_editor(report, actor)
        existing = PostBattleRevision.objects.filter(
            submission_key=submission_key
        ).first()
        if existing is not None:
            if existing.report_id != report.pk:
                raise Refusal(
                    "That submission reference belongs to a different report."
                )
            return existing
        _check_version(report, generation, revision)
        plan = preview_report(report, actor=actor)
        if not plan.valid:
            raise Refusal(" ".join(plan.errors))
        if not review or review != plan.review:
            raise Refusal(
                "These results have changed. Check the changes again before applying them."
            )
        saved = PostBattleRevision.objects.create(
            report=report,
            sequence=report.latest_sequence + 1,
            submission_key=submission_key,
            actor=actor,
            inputs=plan.inputs,
        )
        assigned = {}
        roots = {}
        with operation(
            gang, actor=actor, batch=saved.batch, post_battle_revision=saved
        ) as op:
            for amount, note in plan._credit_events:
                op.receive_credits(amount, note)
            counter_changes = [
                (
                    -event.counter_delta,
                    event.assignment,
                    occurrence,
                    event,
                    "Post-battle correction",
                )
                for occurrence, _, events in plan._removals
                for event in events
                if event.kind == LedgerEvent.Kind.TALLIED and event.counter_delta
            ]
            counter_changes.extend(
                (
                    model.xp_change,
                    Assignment.objects.get(pk=model.xp_assignment_id),
                    None,
                    None,
                    "Post-battle XP",
                )
                for model in plan.models
                if model.xp_change
            )
            counter_changes.extend(
                (
                    change.delta,
                    Assignment.objects.get(pk=change.assignment_id),
                    None,
                    None,
                    "Post-battle results",
                )
                for change in plan.gang_counters
                if change.delta
            )
            counter_changes.extend(
                (
                    change.delta,
                    Assignment.objects.get(pk=change.assignment_id),
                    None,
                    None,
                    "Post-battle results",
                )
                for model in plan.models
                for change in model.counters
                if change.assignment_id and change.delta
            )
            # The preview validates their combined balance. Positive adjustments
            # must arrive first so tally's minimum cannot clip a valid total.
            for change, assignment, occurrence, event, note in sorted(
                counter_changes, key=lambda item: -item[0]
            ):
                op.post_battle_occurrence = UUID(occurrence) if occurrence else None
                op.tally(
                    assignment,
                    change,
                    note=note,
                    **({"reversal_of": event} if event else {}),
                )
            op.post_battle_occurrence = None
            prepare_injuries(op, plan)
            for occurrence, root, _ in plan._removals:
                op.post_battle_occurrence = UUID(occurrence)
                op.remove(root, note="Post-battle correction")
            op.post_battle_occurrence = None
            for model_id, status in plan._status_restores.items():
                op.set_status(
                    Miniature.objects.get(pk=model_id),
                    status,
                    note="Post-battle correction",
                    restore_departure=True,
                )
            for (
                occurrence,
                key,
                anchor_key,
                slot,
                offer,
                thing,
                miniature,
                cause_key,
            ) in plan._writes:
                op.post_battle_occurrence = UUID(occurrence)
                anchor = assigned.get(anchor_key)
                if anchor is None:
                    anchor = Assignment.objects.get(
                        pk=anchor_key, archived=False, gang_root=gang
                    )
                assigned[key] = op.choose(
                    anchor,
                    thing,
                    slot=slot,
                    offer=offer,
                    miniature=miniature,
                    caused_by=assigned.get(cause_key, anchor),
                )
                roots.setdefault(occurrence, assigned[key])
            op.post_battle_occurrence = None
            for model_id, status in plan._status_writes.items():
                miniature = Miniature.objects.get(pk=model_id)
                op.set_status(miniature, status, note="Post-battle results")
            report_actions.apply_actions(op, plan)
            apply_injuries(op, plan, roots)
            op.post_battle_occurrence = None
            for model in plan.models:
                if model.note_appends:
                    op.append_note(
                        Miniature.objects.get(pk=model.id),
                        note_paragraph(report, model.note),
                        note="Post-battle results",
                    )
            for disposition, gear in plan._equipment.values():
                for assignment in gear:
                    if disposition == "stash":
                        op.move(assignment, gang.stash, note="Post-battle equipment")
                    else:
                        op.remove(assignment, note="Equipment lost after battle")
            from n26.core.allowances import apply_battle_allowances

            apply_battle_allowances(op, report, plan._battle_allowances)
            op.event(
                None, LedgerEvent.Kind.POST_BATTLE, note="Post-battle results recorded"
            )
        events = list(saved.ledger_events.order_by("created", "pk"))
        occurrences = deepcopy(plan._retained)
        specs = {
            e["id"]: (m["id"], e) for m in plan.inputs["models"] for e in m["effects"]
        }
        effects = {e.id: e for m in plan.models for e in m.effects}
        for occurrence, root in roots.items():
            occurrence_events = [
                e
                for e in events
                if str(e.post_battle_occurrence) == occurrence
                and e.created >= root.created
            ]
            model_id, spec = specs[occurrence]
            occurrences[occurrence] = {
                "input": spec,
                "name": effects[occurrence].name,
                "model_id": model_id,
                "status_before": plan._effect_statuses[occurrence],
                "questions": [asdict(q) for q in effects[occurrence].questions],
                "root_id": str(root.pk),
                "assignment_ids": [
                    str(a.pk) for a in [root, *subtree(root)] if not a.archived
                ],
                "event_ids": [str(e.pk) for e in occurrence_events],
            }
        gang.refresh_from_db()
        # A receipt freezes actual readings, including computed contributions
        # and counters a stored effect created while applying this report.
        final_card = build_gang_card(gang)
        final_index = build_modifier_index(
            carriers(final_card, *final_card.members.values())
        )
        final_gang = compute_gang(final_card, final_index)
        counter_readings_after = {
            counter.id: counter.reading
            for counter in held_counters(final_card.all_nodes(), final_gang.counters)
        }
        prior = (
            report.revisions.get(sequence=report.latest_sequence)
            if report.latest_sequence
            else None
        )
        prior_models = (
            {model["id"]: model for model in prior.receipt.get("models", [])}
            if prior
            else {}
        )
        # A credits-only correction cannot adopt a later status transition
        # as one this report may subsequently reverse.
        changed_statuses = {
            str(event.miniature_id)
            for event in events
            if event.kind == LedgerEvent.Kind.STATUS_SET
        }
        final_states = {
            str(pk): (status, revision)
            for pk, status, revision in Miniature.objects.filter(
                pk__in=[m.id for m in plan.models]
            ).values_list("pk", "status", "status_revision")
        }
        final_readings = {}
        for pk, card in final_card.members.items():
            readings = counter_readings(card, compute(card, final_index))
            final_readings[str(pk)] = sum(
                r.value
                for r in readings
                if r.thing.name.casefold() == XP_COUNTER.casefold()
            )
            counter_readings_after.update(
                (counter.id, counter.reading)
                for counter in held_counters(card.all_nodes(), readings)
            )
        for model in plan.models:
            model.xp_after = final_readings.get(model.id, 0)
            model.final_status = final_states[model.id][0]
        receipt = {
            "gang": gang.name,
            "reference": report.reference,
            "date": str(report.battle.date if report.battle_id else report.date),
            "battle": report.battle.title if report.battle_id else "",
            "credits_before": plan.credits_before,
            "credits_after": None if gang.credits_unlimited else gang.credits,
            "credits_change": plan.credits_change,
            "credits_total": plan.credits_total,
            "credit_lines": plan.credit_lines,
            **report_actions.receipt(plan.action_receipt, events),
            **(
                {"delegation": {"summary": plan.delegation["summary"]}}
                if plan.delegation
                else {}
            ),
            "gang_counters": [
                asdict(
                    replace(
                        change,
                        after=counter_readings_after.get(
                            change.assignment_id, change.after
                        ),
                    )
                )
                for change in plan.moving_gang_counters
            ],
            "models": [
                {
                    "id": m.id,
                    "name": m.name,
                    "participated": m.participated,
                    "xp_before": m.xp_before,
                    "xp_after": m.xp_after,
                    "xp_change": m.xp_change,
                    "xp_award_assignment_id": m.xp_award_assignment_id,
                    "battle_awards": m.battle_awards,
                    "battle_xp_award": m.battle_xp_award,
                    "status_before": m.status,
                    "status_after": m.final_status,
                    "status_revision_after": (
                        final_states[m.id][1]
                        if m.id in changed_statuses or m.id not in prior_models
                        else prior_models[m.id].get("status_revision_after")
                    ),
                    "status_before_label": m.status_label,
                    "status_after_label": label_for(m.final_status, m.is_vehicle),
                    "effects": [e.display_name for e in m.effects],
                    "equipment_disposition": m.equipment_disposition,
                    "equipment_changed": m.equipment_changed,
                    "equipment_names": m.equipment_affected_names,
                    "equipment_exclusions": m.equipment_exclusions,
                    "counters": [
                        asdict(
                            replace(
                                change,
                                after=counter_readings_after.get(
                                    change.assignment_id, change.after
                                ),
                            )
                        )
                        for change in m.moving_counters
                    ],
                    "note_appended": m.note if m.note_appends else "",
                }
                for m in plan.models
            ],
            "occurrences": occurrences,
            "event_ids": [str(e.pk) for e in events],
        }
        PostBattleRevision.objects.filter(pk=saved.pk, receipt={}).update(
            receipt=receipt
        )
        saved.receipt = receipt
        report.latest_sequence = saved.sequence
        report.state = PostBattleReport.State.APPLIED
        report.last_editor = actor
        if report.battle_id:
            report.date = report.battle.date
        report.save(
            update_fields=[
                "latest_sequence",
                "date",
                "state",
                "last_editor",
                "modified",
            ]
        )
        return saved

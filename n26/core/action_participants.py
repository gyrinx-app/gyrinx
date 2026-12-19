"""Read participation from the action receipt, including earlier selection formats."""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Literal

from django.db.models import F, Q
from ulid import ULID


@dataclass(frozen=True)
class Participant:
    fighter_id: str
    name: str
    role: Literal["actor", "selected", "previous"]
    usage: Literal["ordinary", "additional", "earned", "restricted", "none"]
    source: str = ""


@dataclass(frozen=True)
class Participation:
    action_id: ULID
    action_name: str
    outcome_id: ULID | None
    actor: Participant
    selected: Participant | None
    previous: Participant | None
    conflicts: tuple[str, ...]


def _selected(target, actor_id):
    patient = target.get("patient")
    restricted = target.get("restricted_fighter")
    if not restricted and target.get("warn_patient_action"):
        restricted = patient
    subject = target.get("subject") or patient or restricted
    if not subject or subject == actor_id:
        return None
    return Participant(
        subject,
        target.get("subject_name") or target.get("patient_name") or "",
        "selected",
        "restricted" if restricted == subject else "none",
    )


def _previous(target):
    # A sole eligible option was accepted without posting a selection.
    previous = target.get("previous")
    if not previous:
        return None
    selected = target.get("selected", {}).get("participant")
    options = previous.get("options", [])
    for option in options:
        if option["value"] == selected or (not selected and len(options) == 1):
            return Participant(
                option["value"], option["label"], "previous", "none", previous["label"]
            )
    return None


def _actor(fighter_id, name, *, additional, earned=False):
    if earned:
        return Participant(fighter_id, name, "actor", "earned")
    return Participant(
        fighter_id, name, "actor", "additional" if additional else "ordinary"
    )


def participants(record):
    """Read an individual receipt. An undone record still shows who participated."""
    target = record.review.get("target")
    if not isinstance(target, dict):
        target = {}
    actor_id = str(record.fighter_id)
    actor_name = record.fighter.name
    if record.completed_event_id:
        actor_name = target.get("actor") or target.get("acting_name") or actor_name
    return Participation(
        record.action_id,
        record.recorded_name,
        record.outcome_id,
        _actor(
            actor_id,
            actor_name,
            additional=record.review.get("additional_use"),
            earned=record.allowance_id,
        ),
        _selected(target, actor_id),
        _previous(target) if record.completed_event_id else None,
        tuple(target.get("conflicts") or ()),
    )


def cycle_history(completed, *, current=None):
    """Read only fields that affect usage. Earlier roll participants never spend a use."""
    if current:
        actor = current.actor.fighter_id
        relevant = (
            Q(fighter_id=actor)
            | Q(review__target__restricted_fighter=actor)
            | Q(review__target__patient=actor, review__target__warn_patient_action=True)
        )
        if current.selected:
            other = current.selected.fighter_id
            relevant |= (
                Q(fighter_id=other)
                | Q(review__target__patient=other)
                | Q(review__target__subject=other)
            )
        completed = completed.filter(relevant)

    fields = (
        "subject",
        "subject_name",
        "patient",
        "patient_name",
        "restricted_fighter",
        "warn_patient_action",
        "conflicts",
    )
    for row in completed.values(
        "action_id",
        "outcome_id",
        "action__name",
        "fighter_id",
        "fighter__name",
        "review__additional_use",
        "review__action_name",
        "source__name",
        **{key: F(f"review__target__{key}") for key in fields},
    ):
        actor_id = str(row["fighter_id"])
        yield Participation(
            row["action_id"],
            row["review__action_name"] or row["source__name"] or row["action__name"],
            row["outcome_id"],
            _actor(
                actor_id, row["fighter__name"], additional=row["review__additional_use"]
            ),
            _selected(row, actor_id),
            None,
            tuple(row["conflicts"] or ()),
        )


@dataclass
class FighterUsage:
    actions: list[Participation] = field(default_factory=list)
    restricted_by: list[Participation] = field(default_factory=list)

    @property
    def ordinary(self):
        return {row.action_id for row in self.actions if row.actor.usage == "ordinary"}

    def allows_repeat(self, action):
        return action.allow_repeat_in_cycle and self.ordinary == {action.pk}

    def can_use(self, action, outcome_id, *, additional):
        """Whether this outcome has a use left. Review still allows exceptions."""
        if self.restricted_by:
            return False
        if additional:
            return not self.used_additional(action.pk, outcome_id)
        return not self.ordinary or self.allows_repeat(action)

    def used_additional(self, action_id, outcome_id):
        return any(
            row.action_id == action_id
            and row.outcome_id == outcome_id
            and row.actor.usage == "additional"
            for row in self.actions
        )


def fighter_usage(history):
    usage = defaultdict(FighterUsage)
    for row in history:
        usage[row.actor.fighter_id].actions.append(row)
        if row.selected and row.selected.usage == "restricted":
            usage[row.selected.fighter_id].restricted_by.append(row)
    return usage

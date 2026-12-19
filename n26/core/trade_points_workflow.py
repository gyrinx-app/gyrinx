"""Review and change gang and personal Trade Points under the owning gang’s lock."""

import hashlib
import json
from dataclasses import dataclass, replace
from functools import cached_property
from uuid import UUID, uuid5

from django import forms

from n26.core import operations
from n26.core.founding import grants_by_model
from n26.core.models import Activity, LedgerEvent, Miniature
from n26.core.operations import Refusal
from n26.core.reconcile import trade_points_spent_by_model_for_kind
from n26.core.render import roster
from n26.core.trading import computed_members, minted, receipt_for, visitors

VISIT = Activity.Kind.TRADING_POST_VISIT
HIRE_TIME = Activity.Kind.HIRE_TIME
FOUNDING = Activity.Kind.FOUNDING
TRADE_POINT_CEILING = 999
CHANGED = "This action has changed. Review the current Trade Points before continuing."


def _revision(*values):
    return hashlib.sha256(json.dumps(values, default=str).encode()).hexdigest()


@dataclass(frozen=True)
class Allowance:
    model: Miniature
    granted: int
    spent: int

    @property
    def remaining(self):
        return self.granted - self.spent


class TradePoints:
    """One roster and one computation for the two independent activities."""

    def __init__(self, gang):
        self.gang = gang

    @cached_property
    def members(self):
        return roster(self.gang)

    @cached_property
    def computed(self):
        return computed_members(self.gang)

    @cached_property
    def offered(self):
        return visitors(
            self.gang, going=set(), members=self.members, computed=self.computed
        )

    @cached_property
    def receipt(self):
        return receipt_for(self.gang)

    @cached_property
    def allowances(self):
        # Only recruits already present at the first completion can spend
        # founding grants. Later recruits use their own hire-time activity.
        boundary = self.gang.founding_completed_at()
        originals = [
            model
            for model in self.members
            if boundary is None or model.membership.created <= boundary
        ]
        ids = {str(model.pk) for model in originals}
        cards = {pk: card for pk, card in self.computed.items() if str(pk) in ids}
        grants = grants_by_model(cards, models=originals)
        if not any(grants.values()):
            return []
        spent = trade_points_spent_by_model_for_kind(
            self.gang, (FOUNDING, Activity.Kind.HIRE_TIME)
        )
        return [
            Allowance(model, amount, spent.get(model.pk, 0))
            for model in originals
            if (amount := grants.get(str(model.pk), 0)) > 0
        ]

    @property
    def founding_action(self):
        if self.gang.open_activity(FOUNDING):
            return "finish"
        if self.gang.founding_completed_at() is not None:
            return "reopen" if self.allowances else ""
        return "" if self.gang.open_visit else "start"

    @cached_property
    def visit_revision(self):
        visit = self.gang.open_visit
        if visit:
            return _revision(
                self.gang.pk,
                "finish",
                visit.pk,
                self.receipt.available,
                self.receipt.spent,
            )
        # A start from before an entire visit must not open a second one.
        last = (
            Activity.objects.filter(gang=self.gang, kind=VISIT)
            .order_by("-created", "-pk")
            .values_list("pk", flat=True)
            .first()
        )
        return _revision(
            self.gang.pk,
            "start",
            last,
            [(v.key, v.trade_points, v.rank, v.miniature.name) for v in self.offered],
        )

    @cached_property
    def founding_revision(self):
        latest = self.gang.latest_founding_activity()
        return _revision(
            self.gang.pk,
            self.founding_action,
            latest.pk if latest else None,
            [
                (row.model.pk, row.model.name, row.granted, row.spent)
                for row in self.allowances
            ],
        )


class VisitForm(forms.Form):
    visiting = forms.MultipleChoiceField(
        required=False,
        error_messages={
            "invalid_choice": "Select at least one model from the current list."
        },
    )
    brought = forms.CharField(required=False)

    def __init__(self, offered, data):
        super().__init__(data)
        choices = self.fields["visiting"]
        assert isinstance(choices, forms.MultipleChoiceField)
        choices.choices = [(v.key, v.miniature.name) for v in offered]

    def clean_brought(self):
        value = self.cleaned_data["brought"]
        if not value:
            return None
        if value.isdecimal():
            try:
                amount = int(value)
            except ValueError:
                pass
            else:
                if amount <= TRADE_POINT_CEILING:
                    return amount
        raise forms.ValidationError("Trade Points are a whole number, from 0 to 999.")

    def clean(self):
        data = super().clean() or {}
        if not self.errors and not data["visiting"] and data["brought"] is None:
            self.add_error(
                "brought",
                "Select at least one model to visit the Trading Post, or enter a Trade Point amount.",
            )
        return data


class TradeConflict(Refusal):
    """An earlier command or a newer activity prevents this write."""


class Unavailable(Exception):
    """Ownership was lost before the command acquired the lock."""


@dataclass(frozen=True)
class Result:
    message: str
    brought: int | None = None
    replay: bool = False


class _NoChange(Exception):
    """Exit the operation without settling a duplicate command."""


def _visit(op, state, act, data, key, expected_visit):
    gang = state.gang
    if key and state.visit_revision != data.get("revision"):
        raise TradeConflict(CHANGED)
    if act == "finish":
        visit = gang.open_visit
        if visit is None or (expected_visit and str(visit.pk) != expected_visit):
            if key:
                raise TradeConflict(CHANGED)
            raise _NoChange
        if key and str(visit.pk) != data.get("activity"):
            raise TradeConflict(CHANGED)
        left = gang.trade_points_left
        op.leave_trading_post(request_key=key)
        lost = ""
        if left == 1:
            lost = " 1 unspent Trade Point was discarded."
        elif left > 0:
            lost = f" {left} unspent Trade Points were discarded."
        return Result(f"{gang.name} left the Trading Post.{lost}")

    if act != "start" or (key and expected_visit):
        raise TradeConflict(CHANGED)
    if gang.open_visit:
        raise TradeConflict(
            "Complete the open Visit Trading Post action before starting another."
        )
    if not key:
        # Existing native forms count only the selected models that still
        # contribute. The versioned picker instead reviews a changed offer.
        selected = set(data.getlist("visiting"))
        data = data.copy()
        data.setlist("visiting", [v.key for v in state.offered if v.key in selected])
    form = VisitForm(state.offered, data)
    if not form.is_valid():
        raise forms.ValidationError(form.errors.as_data())
    selected = set(form.cleaned_data["visiting"])
    going = [replace(v, visiting=True) for v in state.offered if v.key in selected]
    brought = form.cleaned_data["brought"]
    if brought is None:
        brought = minted(going)
        if brought > 2_147_483_647:
            raise forms.ValidationError(
                {"brought": "Select fewer models or enter a custom amount."}
            )
    op.visit_trading_post(going, brought=brought, request_key=key)
    who = f"{len(going)} model{'' if len(going) == 1 else 's'}" if going else gang.name
    return Result(
        f"{who} visited the Trading Post, adding {brought} Trade Point{'' if brought == 1 else 's'}.",
        brought,
    )


def _founding(op, state, act, data, key):
    gang = state.gang
    if key and (
        act != state.founding_action or state.founding_revision != data.get("revision")
    ):
        raise TradeConflict(CHANGED)
    current = gang.open_activity(FOUNDING)
    expected = data.get("activity")
    if act == "finish":
        if current is None:
            raise _NoChange
        if str(current.pk) != expected:
            raise TradeConflict(
                "This action has changed. Reload the page before completing it."
            )
        op.close_activity(current, request_key=key)
        return Result(f"Completed the {FOUNDING.label} action.")
    if act not in ("start", "reopen"):
        raise TradeConflict(CHANGED)
    if (gang.founding_completed_at() is not None) != (act == "reopen"):
        raise TradeConflict(
            "Founding is complete. Reopen the action from Trade Points to use the remaining points."
        )
    if current is not None:
        raise _NoChange
    if act == "reopen":
        previous = gang.latest_founding_activity()
        if previous is None or str(previous.pk) != expected or not state.allowances:
            raise TradeConflict(
                "This action has changed. Reload the page before reopening it."
            )
    op.open_activity(FOUNDING, request_key=key)
    verb = "Reopened" if act == "reopen" else "Started"
    return Result(f"{verb} the {FOUNDING.label} action.")


def _hire_time(op, model_id, act, data, key):
    if act not in {"start", "reopen", "finish"}:
        raise TradeConflict(CHANGED)
    changed = op.change_hire_time_tp(
        model_id,
        act,
        expected=data.get("activity", "") if act != "start" or key else None,
        revision=data.get("revision", "") if key else None,
        request_key=key,
    )
    if changed is None:
        raise _NoChange
    return Result(
        "Hire-time Trade Points action completed."
        if act == "finish"
        else "Hire-time Trade Points action opened."
    )


def change(
    gang,
    actor,
    kind,
    data,
    *,
    key: UUID | None = None,
    expected_visit="",
    model_id=None,
):
    """Apply one command. Check the journal before re-reading a changed roster.

    The opening or closing event has a unique request key per gang. Its batch
    also identifies the payload so reusing a key for another command is refused.
    A replay leaves both the current allowance and any later visit alone.
    """
    act = data.get("act", "start" if kind == VISIT and not key else "")
    batch = None
    if key:
        payload = [
            (k, data.getlist(k))
            for k in sorted(data)
            if k not in {"csrfmiddlewaretoken", "request_key", "return_url"}
        ]
        subject = str(model_id) if kind == HIRE_TIME else expected_visit
        batch = uuid5(key, json.dumps([str(gang.pk), kind, subject, payload]))
    try:
        with operations.operation(gang, actor=actor, batch=batch) as op:
            gang.refresh_from_db()
            if gang.owner_id != actor.pk or gang.archived:
                raise Unavailable
            if key:
                previous = LedgerEvent.objects.filter(
                    gang=gang, request_key=key
                ).first()
                if previous:
                    if (
                        kind == HIRE_TIME
                        and not Miniature.objects.filter(
                            pk=model_id,
                            membership__gang=gang,
                            membership__archived=False,
                        ).exists()
                    ):
                        raise Unavailable
                    if previous.actor_id != actor.pk or previous.batch != batch:
                        raise TradeConflict(
                            "This request has already been used. Review the current Trade Points."
                        )
                    raise _NoChange
            if kind == HIRE_TIME:
                return _hire_time(op, model_id, act, data, key)
            state = TradePoints(gang)
            if kind == VISIT:
                return _visit(op, state, act, data, key, expected_visit)
            return _founding(op, state, act, data, key)
    except _NoChange:
        return Result(
            "This action was already handled. Here are the current Trade Points.",
            replay=True,
        )

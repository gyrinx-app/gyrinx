from copy import deepcopy
from dataclasses import dataclass
from uuid import uuid4

from django.db.models import (
    Case,
    Exists,
    OuterRef,
    Prefetch,
    Q,
    When,
    prefetch_related_objects,
)

from n26.core import final_tithe, model_checks, rolled_results
from n26.core.access import actions_for
from n26.core.action_payments import Balance, Quote, QuotedLine, Resource
from n26.core.fields import to_ulid
from n26.core.hire_policy import POST_CYCLE_HOLD, role_blocks_action
from n26.core.models import (
    ActionAllowance,
    ActionRecord,
    AdvancementSelection,
    Assignment,
    LedgerEvent,
    Miniature,
)
from n26.core.models.action_record import RESERVING_STATES, SETTLED_STATES
from n26.core.operations import LibraryError, Refusal
from n26.library.models import (
    Action,
    ApplyChange,
    ChangeFittings,
    GenerateGangTactic,
    ImproveWeapon,
    ModelCheck,
    ModifyWeaponProfile,
    RecordAction,
    RemoveSelectedEffects,
    RollForResult,
    TreatModel,
)


@dataclass(frozen=True)
class CounterMovement:
    assignment_id: str
    name: str
    before: int
    after: int
    payment: bool

    @property
    def delta(self):
        return self.after - self.before


@dataclass(frozen=True)
class PickMovement:
    before_assignment_id: str | None
    after_assignment_id: str | None


@dataclass(frozen=True)
class ActionChanges:
    credits_paid: int
    credits_received: int
    rating_delta: int
    counters: tuple[CounterMovement, ...]
    picks: tuple[PickMovement, ...]


def action_changes(record):
    events = list(
        record.ledger_events.select_related(
            "assignment__counter", "before_pick", "after_pick"
        ).order_by("created", "pk")
    )
    counter_groups = {}
    for event in events:
        if event.counter_before is None or event.assignment_id is None:
            continue
        key = (event.assignment_id, event.payment_id is not None)
        group = counter_groups.get(key)
        if group is None:
            counter_groups[key] = [event, event]
        else:
            group[1] = event
    counters = tuple(
        CounterMovement(
            assignment_id=str(first.assignment_id),
            name=str(first.assignment.counter),
            before=first.counter_before,
            after=last.counter_after,
            payment=payment,
        )
        for (_, payment), (first, last) in counter_groups.items()
    )
    amended_before = {
        event.before_pick_id
        for event in events
        if event.kind == LedgerEvent.Kind.AMENDED and event.before_pick_id
    }
    pick_events = [
        event
        for event in events
        if (
            event.kind == LedgerEvent.Kind.AMENDED
            and (event.before_pick_id or event.after_pick_id)
        )
        or (
            event.kind == LedgerEvent.Kind.REMOVED
            and event.before_pick_id
            and event.assignment_id == event.before_pick_id
            and event.before_pick_id not in amended_before
        )
    ]
    picks = tuple(
        PickMovement(
            before_assignment_id=(
                str(event.before_pick_id) if event.before_pick_id else None
            ),
            after_assignment_id=(
                str(event.after_pick_id) if event.after_pick_id else None
            ),
        )
        for event in pick_events
    )
    return ActionChanges(
        credits_paid=sum(
            event.credits_delta for event in events if event.payment_id is not None
        ),
        credits_received=-sum(
            event.credits_delta
            for event in events
            if event.kind == LedgerEvent.Kind.INCOME
        ),
        rating_delta=sum(
            event.rating_delta
            for event in events
            if event.kind
            in {
                LedgerEvent.Kind.ACTION_USE_COMPLETED,
                LedgerEvent.Kind.ACTION_USE_CORRECTED,
                LedgerEvent.Kind.ACTION_USE_UNDONE,
            }
        ),
        counters=counters,
        picks=picks,
    )


def _refuse_unless_owned(op, fighter):
    if (
        fighter.membership_id is None
        or fighter.membership.archived
        or fighter.membership.gang_id != op.gang.pk
    ):
        raise Refusal("That fighter is no longer in this gang.")


def _has_access(fighter, action, *, cycle_id=None, computed=None):
    card = computed.card if computed is not None else None
    return any(
        access.action.pk == action.pk
        for access in actions_for(fighter, card=card, computed=computed)
    ) or final_tithe.permits(fighter, action, cycle_id)


def _source_assignment(fighter, action):
    return (
        Assignment.objects.filter(
            Q(miniature_root=fighter) | Q(gang=fighter.gang),
            action=action,
            archived=False,
        )
        .order_by("created", "pk")
        .first()
    )


def _allowance_source_kind(action):
    if action.recruitment_allowance_rule_id is not None:
        return ActionAllowance.Source.RECRUITMENT
    if action.rank_allowance_rule_id is not None:
        return ActionAllowance.Source.RANK
    if action.battle_allowance_rule_id is not None:
        return ActionAllowance.Source.BATTLE
    return None


def _counter_assignment(gang, fighter, counter, payer, action):
    assignments = Assignment.objects.filter(
        counter=counter, archived=False, gang_root=gang
    )
    if payer == "fighter":
        assignments = assignments.filter(miniature_root=fighter)
    else:
        assignments = assignments.filter(gang=gang)
    matches = list(assignments.select_related("counter_value", "counter")[:2])
    if not matches:
        raise Refusal("That counter is no longer available.")
    if len(matches) != 1 or not hasattr(matches[0], "counter_value"):
        raise LibraryError(f"{action} does not resolve one {counter} balance.")
    return matches[0]


def quote_action(op, fighter, action):
    return quote_for(fighter, action, gang=op.gang)


def quote_for(fighter, action, *, gang=None):
    gang = gang or fighter.gang
    if gang is None:
        raise Refusal("That fighter is no longer in a gang.")
    lines = []
    credits_available = None
    credits_quoted = False
    for component in action.use_price.select_related("counter").all():
        if component.resource == component.Resource.CREDITS:
            balance = Balance(Resource.CREDITS, str(gang.pk))
            if not credits_quoted:
                credits_available = gang.recompute_credits()
                credits_quoted = True
            available = credits_available
            name = "Credits"
        else:
            assignment = _counter_assignment(
                gang,
                fighter,
                component.counter,
                component.payer,
                component.action,
            )
            balance = Balance(Resource.COUNTER, str(gang.pk), str(assignment.pk))
            available = assignment.counter_value.value
            name = str(component.counter)
        lines.append(
            QuotedLine(
                balance=balance,
                amount=component.amount,
                available=available,
                position=component.position,
                name=name,
                minimum=component.counter.minimum if component.counter_id else 0,
            )
        )
    return Quote.coalesce(lines)


def _outcome_quote(record, outcome, terms):
    quote = quote_for(record.fighter, record.action, gang=record.gang)
    configured = outcome.operation
    if isinstance(configured, TreatModel) and configured.medical_care_id:
        from n26.core.medical_care import quote as medical_quote

        return medical_quote(record, configured.medical_care, terms, quote)
    if not isinstance(configured, RemoveSelectedEffects):
        return quote
    effects = terms.get("effects")
    amount = configured.unit_price * len(effects) if isinstance(effects, list) else 0
    if amount and configured.discount_counter_id:
        from n26.core.effect_removal import discount

        reduction, _ = discount(record, configured)
        amount = max(0, amount - reduction)
    fixed_credits = sum(
        line.amount for line in quote.lines if line.balance.resource == Resource.CREDITS
    )
    if fixed_credits + amount > 2_147_483_647:
        raise Refusal(
            "The selected effects require more credits than the stash can hold."
        )
    if not amount:
        return quote
    return Quote.coalesce(
        [
            *quote.lines,
            QuotedLine(
                balance=Balance(Resource.CREDITS, str(record.gang_id)),
                amount=amount,
                available=record.gang.recompute_credits(),
                name="Credits",
            ),
        ]
    )


def outcome_members(action):
    """Load the complete ordered definition once for one review or command."""
    return list(
        action.outcomes.order_by("position", "created").select_related(
            "outcome__augment_carried_item__slot_type",
            "outcome__resolve_advancement__slot",
            "outcome__apply_changes",
            "outcome__remove_selected_effects",
            "outcome__modify_weapon_profile",
            "outcome__change_fittings",
            "outcome__improve_weapon",
            "outcome__model_check",
            "outcome__treat_model",
            "outcome__generate_gang_tactic",
            "outcome__roll_for_result",
            "outcome__record_action",
        )
    )


def eligible_outcomes(action, fighter, *, members=None):
    from n26.core.trading import model_counter_readings

    if members is None:
        members = outcome_members(action)
    if not any(member.eligibility_counter_id for member in members):
        return [member.outcome for member in members]
    readings = model_counter_readings(fighter)
    return [
        member.outcome
        for member in members
        if not member.eligibility_counter_id
        or readings.get(member.eligibility_counter_id, (0, ""))[0] > 0
    ]


def _require_eligible_outcome(record, outcome, *, members=None):
    if outcome not in eligible_outcomes(record.action, record.fighter, members=members):
        raise Refusal("That outcome is not available for this model.")


def _change_rows():
    return ApplyChange.objects.select_related(
        "counter_change__counter",
        "remove_picks__slot_type",
        "give_gang_credits",
        "contribute_trade_points__counter",
    )


def _ordered_changes(operation):
    if hasattr(operation, "ordered_changes"):
        return operation.ordered_changes
    return _change_rows().filter(apply_changes=operation)


def _content_snapshot(action, *, members=None):
    if members is None:
        members = outcome_members(action)
    # All outcomes, including unavailable ones, contribute to the signed
    # definition. The selected outcome uses the same ordered rows for its
    # preview and, after a fresh load under lock, for the application plan.
    prefetch_related_objects(
        [m.outcome.apply_changes for m in members if m.outcome.apply_changes_id],
        Prefetch("changes", queryset=_change_rows(), to_attr="ordered_changes"),
    )
    outcomes = []
    for member in members:
        configured = member.outcome.operation
        if configured is None:
            raise LibraryError(f"{member.outcome} has no operation.")
        outcomes.append(
            {
                "membership": str(member.pk),
                "membership_modified": member.modified.isoformat(),
                **(
                    {"eligibility_counter": str(member.eligibility_counter_id)}
                    if member.eligibility_counter_id
                    else {}
                ),
                **({"additional_use": True} if member.additional_use else {}),
                "outcome": str(member.outcome_id),
                "outcome_modified": member.outcome.modified.isoformat(),
                "operation": type(configured).__name__,
                "operation_id": str(configured.pk),
                "operation_modified": configured.modified.isoformat(),
                "configuration": _operation_snapshot(configured),
            }
        )
    return {
        "action": str(action.pk),
        "action_modified": action.modified.isoformat(),
        "recruitment_allowance_rule": (
            str(action.recruitment_allowance_rule_id)
            if action.recruitment_allowance_rule_id
            else None
        ),
        "rank_allowance_rule": (
            str(action.rank_allowance_rule_id)
            if action.rank_allowance_rule_id
            else None
        ),
        "battle_allowance_rule": str(action.battle_allowance_rule_id)
        if action.battle_allowance_rule_id
        else None,
        "outcomes": outcomes,
    }


def _operation_snapshot(configured):
    from n26.library.models import ApplyChanges, AugmentCarriedItem, ResolveAdvancement

    if isinstance(configured, ChangeFittings):
        from n26.core import fitting_actions

        return fitting_actions.definition(configured)
    if isinstance(configured, (ModifyWeaponProfile, ImproveWeapon)):
        from n26.core import weapon_profile_actions

        return weapon_profile_actions.definition(configured)
    if isinstance(configured, (ModelCheck, TreatModel)):
        return model_checks.definition(configured)
    if isinstance(configured, RollForResult):
        return rolled_results.definition(configured)
    if isinstance(configured, RecordAction):
        return {"guidance": configured.guidance}
    if isinstance(configured, GenerateGangTactic):
        return {}
    if isinstance(configured, RemoveSelectedEffects):
        return {
            "slot_type": str(configured.slot_type_id),
            "unit_price": configured.unit_price,
            "guidance": configured.guidance,
            "clear_critical": configured.clear_critical,
            **(
                {"other_model_type": str(configured.other_model_type_id)}
                if configured.other_model_type_id
                else {}
            ),
            **(
                {"discount_counter": str(configured.discount_counter_id)}
                if configured.discount_counter_id
                else {}
            ),
            **({"exclude_critical": True} if configured.exclude_critical else {}),
        }
    if isinstance(configured, AugmentCarriedItem):
        return {"slot_type": str(configured.slot_type_id)}
    if isinstance(configured, ResolveAdvancement):
        return {"slot": str(configured.slot_id)}
    if isinstance(configured, ApplyChanges):
        values = []
        for member in _ordered_changes(configured):
            if member.contribute_trade_points_id:
                change = member.contribute_trade_points
                value = {
                    "kind": "trade_points",
                    "counter": str(change.counter_id) if change.counter_id else None,
                    "amount": change.amount,
                }
            elif member.give_gang_credits_id:
                change = member.give_gang_credits
                value = {"kind": "credits", "amount": change.amount}
            elif member.counter_change_id:
                change = member.counter_change
                value = {
                    "kind": "counter",
                    "counter": str(change.counter_id),
                    "mode": change.mode,
                    "amount": change.amount,
                }
            else:
                change = member.remove_picks
                value = {"kind": "remove_picks", "slot_type": str(change.slot_type_id)}
            values.append(
                {
                    "membership": str(member.pk),
                    "membership_modified": member.modified.isoformat(),
                    "change": str(change.pk),
                    "change_modified": change.modified.isoformat(),
                    **value,
                }
            )
        return values
    raise LibraryError(f"{type(configured).__name__} is not handled yet.")


def post_payment_counters(quote):
    return {
        line.balance.assignment_id: line.after_payment
        for line in quote.lines
        if line.balance.resource == Resource.COUNTER
    }


def _target_snapshot(record, configured, terms, *, quote=None, actor=None):
    target = _outcome_target_snapshot(
        record, configured, terms, quote=quote, actor=actor
    )
    return _with_participation(record, configured, target)


def _with_participation(record, configured, target):
    if (
        record.cycle_id
        and isinstance(target, dict)
        and (selected := target.get("subject"))
        and selected != str(record.fighter_id)
    ):
        warn = record.action.warn_selected_fighter_action
        if warn is None:
            warn = (
                isinstance(configured, RemoveSelectedEffects)
                or (isinstance(configured, ModelCheck) and configured.pass_result_id)
            ) and configured.warn_patient_action
        if warn:
            target["restricted_fighter"] = selected
            if target.get("patient") == selected:
                target["warn_patient_action"] = True
    return target


def _removable_picks(record, slot_type):
    from n26.core.hire_policy import recruitment_roles

    return (
        Assignment.objects.filter(
            miniature_root=record.fighter, archived=False, pickable__slot_type=slot_type
        )
        .exclude(pk__in=recruitment_roles(record.gang).values("pk"))
        .order_by("created", "pk")
    )


def _outcome_target_snapshot(record, configured, terms, *, quote=None, actor=None):
    from n26.library.models import ApplyChanges, AugmentCarriedItem, ResolveAdvancement

    if isinstance(configured, ChangeFittings):
        from n26.core import fitting_actions

        return fitting_actions.preview(record, configured, terms, quote, actor=actor)
    if isinstance(configured, (ModifyWeaponProfile, ImproveWeapon)):
        from n26.core import weapon_profile_actions

        return weapon_profile_actions.preview(
            record,
            configured,
            terms,
            counter_balances=post_payment_counters(quote)
            if quote is not None
            else None,
        )
    if isinstance(configured, (ModelCheck, TreatModel)):
        return model_checks.preview(record, configured, terms)
    if isinstance(configured, RollForResult):
        return rolled_results.preview(record, configured)
    if isinstance(configured, RecordAction):
        return {
            "record_only": True,
            "outcome_name": record.outcome.name,
            "guidance": configured.guidance,
        }
    if isinstance(configured, GenerateGangTactic):
        from n26.core.tactics import preview_develop

        target, _ = preview_develop(record, terms)
        return target
    if isinstance(configured, RemoveSelectedEffects):
        from n26.core.effect_removal import target

        return target(record, configured, terms)
    if isinstance(configured, ApplyChanges):
        values = []
        applied_bonus = False
        projected = post_payment_counters(quote) if quote is not None else {}
        for member in _ordered_changes(configured):
            if member.contribute_trade_points_id:
                from n26.core.trading import contribution_for

                contribution = contribution_for(
                    record, member.contribute_trade_points, projected
                )
                values.append(
                    {"kind": "trade_points", "change": str(member.pk), **contribution}
                )
            elif member.give_gang_credits_id:
                from n26.core.post_cycle import action_credit_bonuses

                bonuses = [] if applied_bonus else action_credit_bonuses(record)
                applied_bonus = True
                lines = [
                    {
                        "kind": "credits",
                        "name": str(record.action) if bonuses else "Credits to stash",
                        "amount": member.give_gang_credits.amount,
                    },
                    *bonuses,
                ]
                values.extend({**line, "change": str(member.pk)} for line in lines)
            elif member.counter_change_id:
                assignment = _counter_assignment(
                    record.gang,
                    record.fighter,
                    member.counter_change.counter,
                    "fighter",
                    record.action,
                )
                before = projected.get(
                    str(assignment.pk), assignment.counter_value.value
                )
                after = before + _counter_change_delta(member.counter_change, before)
                projected[str(assignment.pk)] = after
                values.append(
                    {
                        "kind": "counter",
                        "assignment": str(assignment.pk),
                        "name": str(member.counter_change.counter),
                        "before": before,
                        "after": after,
                    }
                )
            else:
                picks = _removable_picks(record, member.remove_picks.slot_type)
                values.append(
                    {
                        "kind": "picks",
                        "slot_type": str(member.remove_picks.slot_type),
                        "slot_type_id": str(member.remove_picks.slot_type_id),
                        "removed_count": len(picks),
                        "assignments": [str(row.pk) for row in picks],
                    }
                )
        return values
    if isinstance(configured, AugmentCarriedItem):
        try:
            from n26.core.augmentations import preview_augmentation
        except ModuleNotFoundError as error:
            if error.name != "n26.core.augmentations":
                raise
            raise Refusal(
                "Item augmentation is not available in this build."
            ) from error

        return preview_augmentation(
            record,
            configured,
            deepcopy(terms),
            projected=post_payment_counters(quote) if quote is not None else None,
        )
    if isinstance(configured, ResolveAdvancement):
        try:
            from n26.core.advancements import preview_advancement
        except ModuleNotFoundError as error:
            if error.name != "n26.core.advancements":
                raise
            raise Refusal(
                "Fighter advancement is not available in this build."
            ) from error

        return preview_advancement(record, configured, deepcopy(terms))
    raise LibraryError(f"{type(configured).__name__} is not handled yet.")


def _source_slots(anchor):
    if not isinstance(anchor, Assignment):
        return set()
    seen = set()
    pending = [anchor]
    slots = set()
    while pending:
        parents = set()
        for row in pending:
            seen.add(row.pk)
            if row.slot_id:
                slots.add(row.pk)
            parents.update((row.chosen_for_id, row.caused_by_id))
        parents.discard(None)
        pending = list(
            Assignment.objects.filter(
                pk__in=parents - seen, gang_root_id=anchor.gang_root_id
            ).only("slot_id", "chosen_for_id", "caused_by_id")
        )
    return slots


def guarded_action_for_slot(anchor, *, record=None, writing=False):
    """Route battle results and paused drafts back to their own flow."""
    slots = _source_slots(anchor)
    if not slots:
        return None
    matches = ActionRecord.objects.select_related(
        "allowance", "fighter__membership__gang", "action"
    ).filter(
        advancement_selection__slot_assignment_id__in=slots,
    )
    owner = matches.filter(pk=record.pk).first() if record is not None else None
    if owner is None:
        owner = matches.order_by(
            Case(
                When(
                    state=ActionRecord.State.STARTED,
                    allowance__source_kind=ActionAllowance.Source.BATTLE,
                    allowance__is_active=False,
                    then=1,
                ),
                When(state=ActionRecord.State.STARTED, then=0),
                default=2,
            ),
            "-created",
            "-pk",
        ).first()
    if (
        owner
        and owner.state == ActionRecord.State.STARTED
        and role_blocks_action(owner.fighter, owner.action)
    ):
        if writing:
            raise Refusal(POST_CYCLE_HOLD)
        return owner
    if (
        owner
        and owner.allowance_id
        and owner.allowance.source_kind == ActionAllowance.Source.BATTLE  # ty: ignore[missing-union-attribute]
    ):
        return owner
    return None


def require_slot_access(anchor, *, record=None):
    from n26.core.allowances import require_allowance_available

    owner = guarded_action_for_slot(anchor, record=record, writing=True)
    if owner is None:
        return
    require_allowance_available(owner.allowance)
    if record is None or record.pk != owner.pk:
        raise Refusal("Choose this result through its earned action flow.")


def active_action_record(fighter, action):
    return _active_action_record(fighter, action, _source_assignment(fighter, action))


def _active_action_record(fighter, action, source_assignment):
    return (
        ActionRecord.objects.filter(
            gang=fighter.gang,
            fighter=fighter,
            action=action,
            state=ActionRecord.State.STARTED,
        )
        .exclude(
            allowance__source_kind=ActionAllowance.Source.BATTLE,
            allowance__is_active=False,
        )
        .filter(
            Q(allowance__source_id=fighter.membership_id)
            | Q(
                allowance__isnull=True,
                source_assignment=source_assignment,
            )
        )
        .order_by("created", "pk")
        .first()
    )


def _check_cycle_decisions(
    fighter, action, *, context=None, draft=None, replacing_roll=False
):
    from n26.core.cycle_decisions import action_hold

    if action.timing != Action.Timing.POST_CYCLE:
        return
    if draft is not None:
        cycle = draft.cycle
    else:
        cycle = context.resolve() if context else None
    if reason := action_hold(fighter, cycle):
        # A late report can change eligibility after an irrevocable roll.
        # Only that use may finish, with its original allowance and roll.
        if not replacing_roll and draft is not None and has_recorded_action_roll(draft):
            return
        raise Refusal(reason)


def start_action(
    op,
    fighter,
    action,
    request_key,
    allowance=None,
    *,
    by_hand=False,
    select_single=False,
):
    fighter = Miniature.objects.select_related("membership__gang").get(pk=fighter.pk)
    _refuse_unless_owned(op, fighter)

    def single_outcome():
        outcomes = eligible_outcomes(action, fighter)
        return outcomes[0] if len(outcomes) == 1 else None

    def resume(record):
        if record.state == ActionRecord.State.STARTED:
            _check_cycle_decisions(fighter, action, draft=record)
        # An older draft may now have a single option. Recheck it under its own lock.
        if (
            select_single
            and record.state == ActionRecord.State.STARTED
            and not record.outcome_id
        ):
            if outcome := single_outcome():
                return op.save_action_choices(record, outcome=outcome, terms={})
        return record

    existing = ActionRecord.objects.filter(
        gang=op.gang, request_key=request_key
    ).first()
    if existing is not None:
        context_cycle = op.cycle_context.cycle_id if op.cycle_context else None
        if (
            existing.fighter_id != fighter.pk
            or existing.action_id != action.pk
            or (
                op.cycle_context is not None
                and str(existing.cycle_id or "") != context_cycle
            )
        ):
            raise Refusal("That request key belongs to another action use.")
        if existing.state == ActionRecord.State.STARTED and role_blocks_action(
            fighter, action
        ):
            raise Refusal(POST_CYCLE_HOLD)
        return resume(existing)
    if role_blocks_action(fighter, action):
        raise Refusal(POST_CYCLE_HOLD)
    if not op.counter_tracking_active:
        raise Refusal(
            "Fighter actions are unavailable until counter tracking is active."
        )

    if action.requires_ended_cycle:
        from n26.core.post_cycle import can_use_ended_cycle

        cycle = op.cycle_context.resolve() if op.cycle_context else None
        if not can_use_ended_cycle(op.actor, op.gang, cycle):
            raise Refusal(f"Start {action} from an ended cycle’s post-cycle sequence.")

    rule = action.allowance_rule
    source_kind = _allowance_source_kind(action)
    if allowance is not None:
        allowance = ActionAllowance.objects.select_for_update(of=("self",)).get(
            pk=allowance.pk
        )
        if (
            rule is None
            or allowance.fighter_id != fighter.pk
            or allowance.action_id != action.pk
            or allowance.source_id != fighter.membership_id
            or allowance.source_kind != source_kind
        ):
            raise Refusal("That allowance belongs to another action use.")
    if by_hand and rule is None:
        raise Refusal("Only an earned use can be marked as applied by hand.")
    source_assignment = _source_assignment(fighter, action)
    existing = _active_action_record(fighter, action, source_assignment)
    if existing is not None:
        if (
            op.cycle_context is not None
            and str(existing.cycle_id or "") != op.cycle_context.cycle_id
        ):
            raise Refusal(
                "This action draft belongs to a different cycle. Resume it without changing its cycle."
            )
        if by_hand:
            raise Refusal(
                "This model has a started flow for that action. "
                "Resume it, or mark that flow as applied by hand."
            )
        if existing.allowance_id:
            from n26.core.allowances import require_allowance_available

            require_allowance_available(existing.allowance)
        return resume(existing)
    _check_cycle_decisions(fighter, action, context=op.cycle_context)
    outcome = single_outcome() if select_single else None
    folds = None
    if allowance is not None:
        if not ActionAllowance.objects.filter(pk=allowance.pk).unused().exists():
            raise Refusal("That allowance is already being used.")
    elif rule is not None:
        allowance = (
            ActionAllowance.objects.select_for_update(of=("self",))
            .filter(
                action=action,
                fighter=fighter,
                source=fighter.membership,
                source_kind=source_kind,
            )
            .unused()
            .eligible()
            .order_by("threshold", "created", "pk")
            .first()
        )
        if allowance is None:
            raise Refusal("This fighter has no unused allowance for that action.")
    else:
        # A check needs the whole roster to find its targets. The same cards
        # determine whether the acting fighter has this action.
        if outcome and isinstance(outcome.operation, ModelCheck):
            folds = model_checks.computed_roster(op.gang)
        if not _has_access(
            fighter,
            action,
            cycle_id=op.cycle_context.cycle_id if op.cycle_context else None,
            computed=folds.get(fighter.pk) if folds else None,
        ):
            raise Refusal("That fighter can no longer use this action.")

    from n26.core.allowances import require_allowance_available
    from n26.core.promotions import require_earliest_allowance

    if allowance is not None:
        require_allowance_available(allowance)
    require_earliest_allowance(fighter, action, allowance)
    record = ActionRecord.objects.create(
        gang=op.gang,
        cycle_id=to_ulid(op.cycle_context.cycle_id) if op.cycle_context else None,
        fighter=fighter,
        action=action,
        allowance=allowance,
        request_key=request_key,
        state=(
            ActionRecord.State.APPLIED_BY_HAND
            if by_hand
            else ActionRecord.State.STARTED
        ),
        source_assignment=source_assignment,
        source={
            "action": str(action.pk),
            "name": str(action),
            "requires_ended_cycle": action.requires_ended_cycle,
            "assignment": str(source_assignment.pk) if source_assignment else None,
        },
    )
    if by_hand:
        op.event(
            fighter,
            LedgerEvent.Kind.ACTION_USE_APPLIED_BY_HAND,
            action_record=record,
            note=str(action),
        )
        return record
    record.started_event = op.event(
        fighter,
        LedgerEvent.Kind.ACTION_USE_STARTED,
        action_record=record,
        note=str(action),
    )
    record.save(update_fields=["started_event", "modified"])
    if outcome:
        # This draft and the sole eligible outcome were both established under
        # the gang lock. No player choice or intervening command can change them.
        return _save_choices(op, record, outcome=outcome, terms={}, folds=folds)
    return record


class PostCycleUnavailable(Refusal):
    """The actor cannot access the post-cycle action record."""


def check_record_cycle(actor, gang, record, *, historical):
    pinned = record.source.get(
        "requires_ended_cycle",
        bool(record.cycle_id and record.action.requires_ended_cycle),
    )
    if not pinned and (historical or not record.action.requires_ended_cycle):
        return

    from n26 import flags
    from n26.core.post_cycle import can_use_ended_cycle

    if can_use_ended_cycle(actor, gang, record.cycle):
        return
    if not pinned:
        raise Refusal(
            f"{record.action} now starts from an ended cycle’s post-cycle sequence."
        )
    if (
        record.cycle_id is None
        and actor is not None
        and actor.pk == gang.owner_id
        and not gang.archived
        and flags.post_cycle_enabled(actor)
    ):
        if historical:
            return
        raise Refusal("The campaign for this action was deleted.")
    raise PostCycleUnavailable(
        "Open this action from its ended cycle’s post-cycle sequence."
    )


def _locked(op, record, *, historical=False):
    locked = (
        ActionRecord.objects.select_for_update(of=("self",))
        .select_related("fighter", "fighter__membership", "action", "allowance")
        .filter(pk=record.pk, gang=op.gang)
        .first()
    )
    if locked is None:
        raise Refusal("That action use does not belong to this gang.")
    check_record_cycle(op.actor, op.gang, locked, historical=historical)
    return locked


def _validate_draft_definition(record):
    if role_blocks_action(record.fighter, record.action):
        raise Refusal(POST_CYCLE_HOLD)
    _check_cycle_decisions(record.fighter, record.action, draft=record)
    if record.allowance_id is None:
        if record.action.allowance_rule is not None:
            raise Refusal(
                "That action now requires an earned allowance. Start it again."
            )
        if not _has_access(record.fighter, record.action, cycle_id=record.cycle_id):
            raise Refusal("That fighter can no longer use this action.")
        return
    allowance = record.allowance
    source_kind = _allowance_source_kind(record.action)
    if (
        source_kind is None
        or allowance.source_kind != source_kind
        or allowance.fighter_id != record.fighter_id
        or allowance.action_id != record.action_id
        or allowance.source_id != record.fighter.membership_id
    ):
        raise Refusal("That allowance belongs to another action use.")
    from n26.core.allowances import require_allowance_available

    require_allowance_available(allowance)


def _validate_recorded_outcome(record, outcome):
    from n26.library.models import ResolveAdvancement

    selection = (
        AdvancementSelection.objects.filter(
            action_record=record, slot_assignment__isnull=False
        )
        .select_related("slot_assignment", "promotion")
        .first()
    )
    if selection is None:
        return
    configured = outcome.operation
    if (
        (record.outcome_id is not None and record.outcome_id != outcome.pk)
        or not isinstance(configured, ResolveAdvancement)
        or (
            selection.promotion_id
            and selection.promotion.advancement_id != configured.pk
        )
        or (
            (
                selection.promotion.slot_id
                if selection.promotion_id and not selection.roll_event_id
                else configured.slot_id
            )
            != selection.slot_assignment.slot_id
        )
    ):
        raise Refusal("You cannot change the outcome after starting its advancement.")


def _recorded_action_terms(record):
    return {
        key: deepcopy(record.terms[key])
        for key in (
            "action_roll_request",
            "advancement_table",
            "promotion_rule",
            "decline_promotion",
        )
        if key in record.terms
    }


def review_action(op, record, *, outcome, terms=None):
    record = _locked(op, record)
    _refuse_unless_owned(op, record.fighter)
    if record.state != ActionRecord.State.STARTED:
        raise Refusal("That action use is no longer awaiting confirmation.")
    _validate_draft_definition(record)
    _validate_recorded_outcome(record, outcome)
    _require_eligible_outcome(record, outcome)
    return _save_review(op, record, outcome=outcome, terms=terms)


def _save_review(op, record, *, outcome, terms, target=None):
    record.revision += 1
    record.terms = {
        **deepcopy(terms or {}),
        **_recorded_action_terms(record),
        "outcome": str(outcome.pk),
    }
    record.outcome = outcome
    configured = outcome.operation
    if configured is None:
        raise LibraryError(f"{outcome} has no operation.")
    record.review = preview_changes_review(record, actor=op.actor, target=target)
    record.save(update_fields=["outcome", "revision", "terms", "review", "modified"])
    return record


def preview_changes_review(record, *, target=None, actor=None, members=None):
    quote = _outcome_quote(record, record.outcome, record.terms)
    return {
        "price": quote.snapshot(),
        "content": _content_snapshot(record.action, members=members),
        "target": target
        if target is not None
        else _target_snapshot(
            record, record.outcome.operation, record.terms, quote=quote, actor=actor
        ),
        "terms": deepcopy(record.terms),
    }


def save_action_choices(op, record, *, outcome, terms):
    record = _locked(op, record)
    _refuse_unless_owned(op, record.fighter)
    if record.state != ActionRecord.State.STARTED:
        raise Refusal("That action use is no longer being selected.")
    _validate_draft_definition(record)
    _require_eligible_outcome(record, outcome)
    _validate_recorded_outcome(record, outcome)
    return _save_choices(op, record, outcome=outcome, terms=terms)


def _save_choices(op, record, *, outcome, terms, folds=None):
    supplied = deepcopy(terms)
    supplied.pop("outcome", None)
    previous = record.terms if record.outcome_id == outcome.pk else {}
    record.terms = {
        **previous,
        **supplied,
        **_recorded_action_terms(record),
        "outcome": str(outcome.pk),
    }
    record.outcome = outcome
    record.revision += 1
    record.review = {}
    record.save(update_fields=["outcome", "terms", "revision", "review", "modified"])
    if terms:
        return record
    configured = outcome.operation
    if isinstance(configured, (ModifyWeaponProfile, ImproveWeapon)):
        from n26.core import weapon_profile_actions

        choices = [
            row for row in weapon_profile_actions.choices(record) if not row["reason"]
        ]
        if len(choices) == 1:
            return _save_review(
                op, record, outcome=outcome, terms={"profile": choices[0]["value"]}
            )
    if isinstance(configured, (ModelCheck, TreatModel)):
        if isinstance(configured, TreatModel) and configured.medical_care_id:
            return record
        if isinstance(configured, ModelCheck) and configured.require_target_selection:
            return record
        available, folds = model_checks.candidates(record, configured, folds=folds)
        if len(available) == 1:
            patient = available[0]
            target = None
            if isinstance(configured, ModelCheck):
                target = _with_participation(
                    record,
                    configured,
                    model_checks.preview_check(record, configured, patient, folds),
                )
            return _save_review(
                op,
                record,
                outcome=outcome,
                terms={"subject": str(patient.pk)},
                target=target,
            )
    if isinstance(configured, GenerateGangTactic):
        from n26.core.tactics import develop_tables

        available = [row.value for row in develop_tables(record) if not row.full]
        if len(available) == 1:
            return _save_review(
                op, record, outcome=outcome, terms={"table": available[0]}
            )
    if isinstance(configured, RemoveSelectedEffects):
        from n26.core.effect_removal import single_effect

        if key := single_effect(record, outcome.operation):
            return _save_review(op, record, outcome=outcome, terms={"effects": [key]})
    return record


def _plan_apply_changes(op, record, operation, quote, rewards):
    changes = _ordered_changes(operation)
    planned = []
    simulated = {}
    starting = {}
    projected = post_payment_counters(quote)
    for change in changes:
        if change.contribute_trade_points_id:
            line = next(line for line in rewards if line["change"] == str(change.pk))
            planned.append(("trade_points", line["amount"], line["source"]))
        elif change.give_gang_credits_id:
            planned.extend(
                ("credits", line["amount"], line["name"])
                for line in rewards
                if line["change"] == str(change.pk) and line["amount"]
            )
        elif change.counter_change_id:
            configured = change.counter_change
            assignment = _counter_assignment(
                op.gang,
                record.fighter,
                configured.counter,
                "fighter",
                record.action,
            )
            initial = projected.get(str(assignment.pk), assignment.counter_value.value)
            before = simulated.setdefault(assignment.pk, initial)
            starting.setdefault(assignment.pk, initial)
            delta = _counter_change_delta(configured, before)
            simulated[assignment.pk] = before + delta
            planned.append(("counter", assignment.pk, configured))
        else:
            picks = list(_removable_picks(record, change.remove_picks.slot_type))
            planned.append(("picks", picks, None))
    changed_counter = any(
        after != starting[assignment_id] for assignment_id, after in simulated.items()
    )
    if (
        not any(kind in {"credits", "trade_points"} for kind, _, _ in planned)
        and not changed_counter
        and not any(kind == "picks" and target for kind, target, _ in planned)
    ):
        removed_types = [
            change.remove_picks.slot_type
            for change in changes
            if change.remove_picks_id
        ]
        if len(removed_types) == 1 and all(value == 0 for value in starting.values()):
            raise Refusal(
                f"This model has no {removed_types[0].plural.lower()} to clear."
            )
        raise Refusal("That outcome would not change this fighter.")
    return planned


def _apply_changes(op, record, planned):
    for kind, target, configured in planned:
        if kind == "trade_points":
            op.contribute_to_cycle_visit(record, amount=target, source=configured)
        elif kind == "credits":
            op.receive_credits(target, configured, action_record=record)
        elif kind == "counter":
            assignment = Assignment.objects.select_related(
                "counter_value", "counter"
            ).get(pk=target, gang_root=op.gang, archived=False)
            op.tally(
                assignment,
                _counter_change_delta(configured, assignment.counter_value.value),
                action_record=record,
            )
        else:
            for pick in target:
                op.remove(pick, action_record=record, before_pick=pick)


def _counter_change_delta(configured, before):
    if configured.amount < 0:
        raise LibraryError(f"{configured} has a negative counter amount.")
    minimum = configured.counter.minimum
    if configured.mode == configured.Mode.SET:
        return max(minimum, configured.amount) - before
    if configured.mode == configured.Mode.ADD:
        return max(minimum, before + configured.amount) - before
    return max(minimum, before - configured.amount) - before


def _prepare_outcome(op, record, configured, quote, target, dice):
    from n26.library.models import ApplyChanges, AugmentCarriedItem, ResolveAdvancement

    if isinstance(configured, ChangeFittings):
        from n26.core import fitting_actions

        return fitting_actions.prepare(op, record, configured, quote, target)
    if isinstance(configured, RollForResult):
        target = dict(target)
        selected = target.pop("selected", {})
    if not _review_target_matches(
        record, configured, record.terms, target, quote=quote, manual=dice.manual
    ):
        raise Refusal("The fighter changed. Review this action again.")
    if isinstance(configured, RollForResult):
        return lambda: rolled_results.apply(op, record, target, selected, dice)
    if isinstance(configured, RecordAction):
        return None
    if isinstance(configured, (ModifyWeaponProfile, ImproveWeapon)):
        from n26.core import weapon_profile_actions

        if isinstance(configured, ImproveWeapon):
            from n26.core import weapon_improvements

            return lambda: weapon_improvements.apply(op, record, target)
        return lambda: weapon_profile_actions.apply(record, target)
    if isinstance(configured, (ModelCheck, TreatModel)):
        return lambda: model_checks.apply(op, record, configured, target, dice)
    if isinstance(configured, GenerateGangTactic):
        from n26.core.tactics import apply_develop

        return lambda: apply_develop(op, record, record.terms, dice)
    if isinstance(configured, RemoveSelectedEffects):
        from n26.core.effect_removal import apply

        return lambda: apply(op, record, configured, target)
    if isinstance(configured, ApplyChanges):
        rewards = [
            change for change in target if change["kind"] in {"credits", "trade_points"}
        ]
        planned = _plan_apply_changes(op, record, configured, quote, rewards)
        reward = sum(line["amount"] for line in rewards if line["kind"] == "credits")
        if reward and (balance := op.gang.recompute_credits()) is not None:
            payment = sum(
                line.amount
                for line in quote.lines
                if line.balance.resource == Resource.CREDITS
            )
            if balance - payment + reward > 2_147_483_647:
                raise Refusal("The stash cannot hold that many credits.")

        return lambda: _apply_changes(op, record, planned)
    if isinstance(configured, AugmentCarriedItem):
        try:
            from n26.core.augmentations import apply_augmentation
        except ModuleNotFoundError as error:
            if error.name != "n26.core.augmentations":
                raise
            raise Refusal(
                "Item augmentation is not available in this build."
            ) from error

        return lambda: apply_augmentation(
            op, record, configured, deepcopy(record.terms)
        )
    if isinstance(configured, ResolveAdvancement):
        try:
            from n26.core.advancements import apply_advancement
        except ModuleNotFoundError as error:
            if error.name != "n26.core.advancements":
                raise
            raise Refusal(
                "Fighter advancement is not available in this build."
            ) from error

        return lambda: apply_advancement(op, record, configured, deepcopy(record.terms))
    raise LibraryError(f"{type(configured).__name__} is not handled yet.")


def _pay(op, record, quote):
    payment_id = uuid4() if quote.lines else None
    if payment_id is not None:
        op.event(
            record.fighter,
            LedgerEvent.Kind.ACTION_USE_PAID,
            credits_delta=sum(
                line.amount
                for line in quote.lines
                if line.balance.resource == Resource.CREDITS
            ),
            action_record=record,
            payment_id=payment_id,
            note=str(record.action),
        )
    for line in quote.lines:
        if line.after_payment is not None and line.after_payment < line.minimum:
            raise Refusal(f"There is not enough {line.name} to use this action.")
        if line.balance.resource == Resource.COUNTER:
            assignment = Assignment.objects.select_related(
                "counter_value", "counter"
            ).get(pk=line.balance.assignment_id, gang_root=op.gang, archived=False)
            if (
                assignment.counter_value.value - line.amount
                < assignment.counter.minimum
            ):
                raise Refusal(f"There is not enough {line.name} to use this action.")
            op.tally(
                assignment,
                -line.amount,
                action_record=record,
                payment_id=payment_id,
                note=str(record.action),
            )
    record.payment_id = payment_id


def _review_target_matches(
    record, configured, terms, reviewed, *, quote=None, manual=False
):
    from n26.core.advancements import reviewed_advancement_effect
    from n26.library.models import ResolveAdvancement

    current = _target_snapshot(record, configured, terms, quote=quote)
    # A generated roll uses the latest holdings. A physical roll must still
    # land on the result the player saw, including any required rerolls.
    if (
        isinstance(configured, GenerateGangTactic)
        and not manual
        and isinstance(reviewed, dict)
    ):
        current.pop("dice_prompts", None)
        reviewed = {k: v for k, v in reviewed.items() if k != "dice_prompts"}
    if (
        isinstance(current, list)
        and isinstance(reviewed, list)
        and len(current) == len(reviewed)
    ):
        current = [
            {**now, "visit": None}
            if now["kind"] == "trade_points" and old.get("visit") is None
            else now
            for now, old in zip(current, reviewed, strict=True)
        ]
    if current == reviewed:
        return True
    return (
        isinstance(configured, ResolveAdvancement)
        and isinstance(reviewed, dict)
        and "effect_text_version" not in reviewed
        and {
            **reviewed,
            "effect": current["effect"],  # ty: ignore[invalid-argument-type]
            "effect_text_version": current["effect_text_version"],  # ty: ignore[invalid-argument-type]
        }
        == current
        and "effect" in reviewed
        and reviewed_advancement_effect(reviewed) == current["effect"]
    )


def complete_action(op, record, *, revision, review, outcome, table_dice=""):
    from n26.library.models import ApplyChanges

    record = _locked(op, record)
    if record.state == ActionRecord.State.COMPLETED:
        return record
    _refuse_unless_owned(op, record.fighter)
    if not op.counter_tracking_active:
        raise Refusal(
            "Fighter actions are unavailable until counter tracking is active."
        )
    if record.state != ActionRecord.State.STARTED:
        raise Refusal("That action use is no longer awaiting confirmation.")
    if revision != record.revision or review.get("terms") != record.terms:
        raise Refusal("Review this action again before confirming it.")
    if (
        not isinstance(
            outcome.operation,
            (
                ApplyChanges,
                RemoveSelectedEffects,
                GenerateGangTactic,
                RollForResult,
                RecordAction,
                ChangeFittings,
                ImproveWeapon,
                ModifyWeaponProfile,
                ModelCheck,
                TreatModel,
            ),
        )
        and review != record.review
    ):
        raise Refusal("Review this action again before confirming it.")
    _validate_draft_definition(record)
    if record.terms.get("outcome") != str(outcome.pk):
        raise Refusal("Review this outcome again before confirming it.")
    # Reread every configured outcome under the lock. Eligibility may hide
    # some choices, but any change to the full definition invalidates a review.
    members = outcome_members(record.action)
    outcome_member = next((m for m in members if m.outcome_id == outcome.pk), None)
    if outcome_member is None:
        raise Refusal("That outcome is not available for this action.")
    outcome = outcome_member.outcome
    if outcome_member.eligibility_counter_id:
        _require_eligible_outcome(record, outcome, members=members)
    quote = _outcome_quote(record, outcome, record.terms)
    if not quote.matches(review.get("price", [])):
        raise Refusal("The price changed. Review this action again.")
    if _content_snapshot(record.action, members=members) != review.get("content"):
        raise Refusal("The action changed. Review it again before confirming.")
    configured = outcome.operation
    if configured is None:
        raise LibraryError(f"{outcome} has no operation.")
    from n26.core.action_dice import ActionDice

    dice = ActionDice(table_dice)
    apply_outcome = _prepare_outcome(
        op, record, configured, quote, review.get("target"), dice
    )
    rating_before = record.fighter.recompute_rating()
    _pay(op, record, quote)
    if apply_outcome is not None:
        applied = apply_outcome()
        if isinstance(configured, RollForResult):
            review = {
                **review,
                "rolled_result": applied,
                "action_name": record.action.name,
            }
        if isinstance(configured, (ModelCheck, TreatModel)):
            review = {**review, "model_result": applied}
        elif isinstance(configured, GenerateGangTactic):
            review = {**review, "generated_tactic": applied}
    dice.finish()
    if dice.manual:
        review = {**review, "table_dice": dice.used}
    rating_after = record.fighter.recompute_rating()
    record.outcome = outcome
    record.review = (
        {**review, "additional_use": True} if outcome_member.additional_use else review
    )
    if isinstance(configured, (RecordAction, ApplyChanges)):
        record.review = {**record.review, "action_name": str(record.action)}
    record.state = ActionRecord.State.COMPLETED
    record.completed_event = op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_COMPLETED,
        action_record=record,
        rating_delta=rating_after - rating_before,
        note=str(outcome),
    )
    record.save(
        update_fields=[
            "outcome",
            "review",
            "state",
            "payment_id",
            "completed_event",
            "modified",
        ]
    )
    return record


def has_recorded_action_roll(record):
    return (
        AdvancementSelection.objects.filter(
            action_record=record, roll_event__isnull=False
        ).exists()
        or LedgerEvent.objects.filter(
            action_record=record, kind=LedgerEvent.Kind.ROLLED
        ).exists()
    )


def cancel_action(op, record):
    record = _locked(op, record, historical=True)
    _refuse_unless_owned(op, record.fighter)
    if record.state == ActionRecord.State.CANCELLED:
        return record
    if record.state != ActionRecord.State.STARTED or record.payment_id is not None:
        raise Refusal("That action use can no longer be cancelled.")
    if has_recorded_action_roll(record):
        raise Refusal("A recorded advancement roll must be resumed.")
    from n26.core.promotions import remove_unfinished_promotion

    remove_unfinished_promotion(
        op, record, getattr(record, "advancement_selection", None)
    )
    record.state = ActionRecord.State.CANCELLED
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_CANCELLED,
        action_record=record,
        note=str(record.action),
    )
    record.save(update_fields=["state", "modified"])
    return record


def apply_action_by_hand(op, record):
    record = _locked(op, record)
    _refuse_unless_owned(op, record.fighter)
    if record.state == ActionRecord.State.APPLIED_BY_HAND:
        return record
    if record.state != ActionRecord.State.STARTED:
        raise Refusal("That action use is no longer waiting.")
    if record.allowance_id is None:
        raise Refusal("Only an earned use can be marked as applied by hand.")
    _validate_draft_definition(record)
    _retire_unfinished_slot(op, record)
    record.state = ActionRecord.State.APPLIED_BY_HAND
    record.revision += 1
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_APPLIED_BY_HAND,
        action_record=record,
        note=str(record.action),
    )
    record.save(update_fields=["state", "revision", "modified"])
    return record


def _unfinished_selection(record):
    selection = getattr(record, "advancement_selection", None)
    if (
        selection is None
        or selection.pick_assignment_id
        or selection.slot_assignment_id is None
    ):
        return None
    return selection


def _slot_filled(slot):
    return Assignment.objects.filter(
        caused_by=slot, pickable__isnull=False, archived=False
    ).exists()


def _retire_unfinished_slot(op, record):
    selection = _unfinished_selection(record)
    if (
        selection is None
        or selection.slot_assignment.archived
        or _slot_filled(selection.slot_assignment)
    ):
        return
    added = (
        LedgerEvent.objects.filter(assignment=selection.slot_assignment)
        .order_by("created", "pk")
        .values_list("action_record_id", flat=True)
        .first()
    )
    if added == record.pk:
        op.remove(selection.slot_assignment, action_record=record)


def _refuse_if_slot_filled(record):
    selection = _unfinished_selection(record)
    if selection is None or selection.slot_assignment.archived:
        return
    if _slot_filled(selection.slot_assignment):
        raise Refusal(
            "You cannot undo this. The result slot this flow rolled for "
            "has been filled since."
        )


def _rebind_retired_slot(op, record):
    selection = _unfinished_selection(record)
    if selection is None or not selection.slot_assignment.archived:
        return
    selection.slot_assignment = op.assign(
        selection.slot_assignment.slot,
        miniature=record.fighter,
        caused_by=record.fighter.membership,
        action_record=record,
    )
    selection.save(update_fields=["slot_assignment", "modified"])
    if record.review:
        record.review = {}


def reopen_action(op, record):
    record = _locked(op, record, historical=True)
    _refuse_unless_owned(op, record.fighter)
    if record.state != ActionRecord.State.APPLIED_BY_HAND:
        raise Refusal("That action use was not applied by hand.")
    others = ActionRecord.objects.filter(
        fighter=record.fighter, action=record.action, state__in=RESERVING_STATES
    ).exclude(pk=record.pk)
    if (
        others.filter(state=ActionRecord.State.STARTED)
        .exclude(
            allowance__source_kind=ActionAllowance.Source.BATTLE,
            allowance__is_active=False,
        )
        .exists()
    ):
        raise Refusal(
            "You cannot undo this while another flow for this action is started. "
            "Finish that flow, or mark it as applied by hand, first."
        )
    threshold = (
        record.allowance.threshold
        if record.allowance_id
        and record.allowance.source_kind == ActionAllowance.Source.RANK
        else None
    )
    if (
        threshold is not None
        and others.filter(
            allowance__source_id=record.allowance.source_id,
            allowance__threshold__gt=threshold,
        ).exists()
    ):
        raise Refusal(
            "You cannot undo this. A later earned use of this action is "
            "already taken. Undo that one first."
        )
    started = LedgerEvent.objects.filter(
        action_record=record, kind=LedgerEvent.Kind.ACTION_USE_STARTED
    ).exists()
    if started:
        _refuse_if_slot_filled(record)
        record.state = ActionRecord.State.STARTED
        _rebind_retired_slot(op, record)
    else:
        record.state = ActionRecord.State.CANCELLED
    record.revision += 1
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_REOPENED,
        action_record=record,
        note=str(record.action),
    )
    record.save(update_fields=["state", "review", "revision", "modified"])
    return record


def counter_award_receipt(record):
    """Read the original award even if the author has changed the outcome."""
    target = record.review.get("target")
    if (
        not record.completed_event_id
        or record.allowance_id
        or record.payment_id
        or record.review.get("price")
        or not isinstance(target, list)
        or len(target) != 1
        or target[0].get("kind") != "counter"
    ):
        return None
    for outcome in record.review.get("content", {}).get("outcomes", []):
        if outcome.get("outcome") != str(record.outcome_id):
            continue
        match outcome:
            case {
                "operation": "ApplyChanges",
                "configuration": [
                    {
                        "kind": "counter",
                        "mode": "add",
                        "counter": str(),
                        "amount": int(amount),
                    } as award
                ],
            } if amount > 0:
                return award
    return None


def counter_undo_snapshot(record):
    award = counter_award_receipt(record)
    if record.state != ActionRecord.State.COMPLETED or not award:
        raise Refusal("There is no counter award to undo.")
    target = record.review["target"][0]
    # Display totals combine separate tallies on the same counter.
    effects = list(
        record.ledger_events.exclude(
            kind__in=[
                LedgerEvent.Kind.ACTION_USE_STARTED,
                LedgerEvent.Kind.ACTION_USE_COMPLETED,
            ],
            rating_delta=0,
            credits_delta=0,
            payment_id__isnull=True,
        ).select_related("assignment__counter", "assignment__counter_value")[:2]
    )
    movement = effects[0] if len(effects) == 1 else None
    if (
        movement is None
        or movement.kind != LedgerEvent.Kind.TALLIED
        or movement.payment_id
        or movement.credits_delta
        or movement.rating_delta
        or str(movement.assignment_id) != target.get("assignment")
        or movement.counter_before is None
        or movement.counter_after is None
        or movement.counter_before != target.get("before")
        or movement.counter_after != target.get("after")
        or movement.counter_after - movement.counter_before != award["amount"]
    ):
        raise Refusal("This counter award cannot be undone on its own.")
    assignment = movement.assignment
    if (
        assignment is None
        or assignment.archived
        or assignment.miniature_root_id != record.fighter_id
        or str(assignment.counter_id) != award["counter"]
        or not hasattr(assignment, "counter_value")
    ):
        raise Refusal("This model’s counter is no longer available.")
    counter_name = str(assignment.counter)
    before = assignment.counter_value.value
    after = before - award["amount"]
    if after < assignment.counter.minimum:
        raise Refusal(
            f"This model no longer has enough {counter_name} to undo this action."
        )
    settled = ActionRecord.objects.filter(
        allowance_id=OuterRef("pk"), state__in=SETTLED_STATES
    )
    crossed = (
        ActionAllowance.objects.filter(
            fighter=record.fighter,
            source_kind=ActionAllowance.Source.RANK,
            rank_table__counter_id=assignment.counter_id,
            threshold__gt=after,
            threshold__lte=before,
        )
        .annotate(spent=Exists(settled))
        .order_by("threshold", "pk")
    )
    holds = []
    for spent, active, name, threshold in crossed.values_list(
        "spent", "is_active", "action__name", "threshold"
    ):
        if spent:
            raise Refusal(
                f"Undo the advancement earned with this {counter_name} first."
            )
        if active:
            holds.append(f"{name} will be on hold until {threshold} {counter_name}.")
    return {
        "record": str(record.pk),
        "completed": str(record.completed_event_id),
        "revision": record.revision,
        "counter": str(assignment.pk),
        "name": counter_name,
        "holds": holds,
        "before": before,
        "after": after,
    }


def _undo_counter_award(op, record, expected):
    if (
        record.state == ActionRecord.State.UNDONE
        and str(record.pk) == expected.get("record")
        and str(record.completed_event_id) == expected.get("completed")
        and record.revision == expected.get("revision", -2) + 1
    ):
        return record
    if not op.counter_tracking_active:
        raise Refusal("You cannot undo this award while counter tracking is paused.")
    if expected != counter_undo_snapshot(record):
        raise Refusal(
            "The counter changed. Review it again before undoing this action."
        )
    assignment = Assignment.objects.get(pk=expected["counter"])
    amount = expected["before"] - expected["after"]
    op.tally(assignment, -amount, action_record=record)
    record.state = ActionRecord.State.UNDONE
    record.revision += 1
    record.save(update_fields=["state", "revision", "modified"])
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_UNDONE,
        action_record=record,
        note=f"{amount} {expected['name']} removed"[:255],
    )
    return record


def visit_only_receipt(record):
    target = record.review.get("target")
    return (
        isinstance(target, list)
        and bool(target)
        and not record.payment_id
        and all(line["kind"] == "trade_points" for line in target)
    )


def visit_undo_snapshot(record):
    from n26.core.reconcile import trade_points_spent_for

    if record.state != ActionRecord.State.COMPLETED or not visit_only_receipt(record):
        raise Refusal("This action has no completed contribution to undo.")
    attendance = list(
        record.ledger_events.filter(
            kind=LedgerEvent.Kind.VISITED_TRADING_POST
        ).select_related("trading_post_visit")
    )
    target = record.review["target"]
    if (
        len(attendance) != len(target)
        or len({event.trading_post_visit_id for event in attendance}) != 1
    ):
        raise Refusal("The recorded contribution no longer matches the visit.")
    visit = attendance[0].trading_post_visit
    if visit is None or visit.closed_id or visit.gang_id != record.gang_id:
        raise Refusal("This Trading Post visit has already ended.")
    amount = sum(line["amount"] for line in target)
    if visit.trade_points - trade_points_spent_for(visit) < amount:
        raise Refusal(
            "Refund the purchases that used these Trade Points before undoing this contribution."
        )
    return {
        "record": str(record.pk),
        "completed": str(record.completed_event_id),
        "revision": record.revision,
        "visit": str(visit.pk),
        "amount": amount,
    }


def _undo_visit(op, record, expected):
    from n26.core.models import Activity

    if (
        record.state == ActionRecord.State.UNDONE
        and str(record.completed_event_id) == expected.get("completed")
        and record.revision == expected.get("revision", -2) + 1
    ):
        return record
    if expected != visit_undo_snapshot(record):
        raise Refusal("Review the Trading Post contribution again.")
    visit = Activity.objects.get(pk=expected["visit"], gang=op.gang)
    visit.trade_points -= expected["amount"]
    visit.save(update_fields=["trade_points", "modified"])
    op.gang.forget_open_activities()
    record.state = ActionRecord.State.UNDONE
    record.revision += 1
    record.save(update_fields=["state", "revision", "modified"])
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_UNDONE,
        action_record=record,
        trading_post_visit=visit,
        note=f"{expected['amount']} TP removed",
    )
    return record


def record_only_receipt(record):
    target = record.review.get("target")
    return (
        isinstance(target, dict)
        and target.get("record_only") is True
        and record.completed_event_id is not None
    )


def undoable_record_only_receipt(record):
    return record_only_receipt(record) and not (
        record.payment_id or record.allowance_id
    )


def record_only_undo_snapshot(record):
    if record.state != ActionRecord.State.COMPLETED or not undoable_record_only_receipt(
        record
    ):
        raise Refusal("There is no completed action to undo.")
    return {
        "record": str(record.pk),
        "completed": str(record.completed_event_id),
        "revision": record.revision,
    }


def _undo_record_only(op, record, expected):
    if (
        record.state == ActionRecord.State.UNDONE
        and str(record.pk) == expected.get("record")
        and str(record.completed_event_id) == expected.get("completed")
        and expected.get("revision") == record.revision - 1
    ):
        return record
    if expected != record_only_undo_snapshot(record):
        raise Refusal("This action changed. Review it again before undoing it.")
    record.state = ActionRecord.State.UNDONE
    record.revision += 1
    record.save(update_fields=["state", "revision", "modified"])
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_UNDONE,
        action_record=record,
        note=record.review["action_name"][:255],
    )
    return record


def credit_only_receipt(record):
    target = record.review.get("target")
    return (
        isinstance(target, list)
        and bool(target)
        and not record.payment_id
        and all(line["kind"] == "credits" for line in target)
    )


def credit_undo_snapshot(record):
    if record.state != ActionRecord.State.COMPLETED:
        raise Refusal("This action has no completed payout to undo.")
    changes = action_changes(record)
    amount = changes.credits_received
    if (
        amount <= 0
        or changes.credits_paid
        or changes.picks
        or changes.counters
        or changes.rating_delta
    ):
        raise Refusal("This action’s credits cannot be undone on their own.")
    balance = record.gang.recompute_credits()
    if balance is not None and balance < amount:
        raise Refusal(f"The stash needs {amount}¢ to undo this action.")
    return {
        "record": str(record.pk),
        "completed": str(record.completed_event_id),
        "revision": record.revision,
        "credits": amount,
    }


def _undo_credit_action(op, record, expected):
    if (
        record.state == ActionRecord.State.UNDONE
        and str(record.completed_event_id) == expected.get("completed")
        and record.revision == expected.get("revision", -2) + 1
    ):
        return record
    if expected != credit_undo_snapshot(record):
        raise Refusal("The payout changed. Review it again before undoing the action.")
    op.receive_credits(
        -expected["credits"], f"Undo {record.action}", action_record=record
    )
    record.state = ActionRecord.State.UNDONE
    record.revision += 1
    record.save(update_fields=["state", "revision", "modified"])
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_UNDONE,
        action_record=record,
        note=str(record.action),
    )
    return record


def undo_action(op, record, *, expected):
    from n26.core.advancements import advancement_undo_snapshot, undo_advancement_result
    from n26.library.models import ResolveAdvancement

    record = _locked(op, record, historical=True)
    _refuse_unless_owned(op, record.fighter)
    if record_only_receipt(record):
        return _undo_record_only(op, record, expected)
    if counter_award_receipt(record):
        return _undo_counter_award(op, record, expected)
    from n26.core import weapon_profile_actions
    from n26.core.effect_removal import treatment_receipt, undo

    if weapon_profile_actions.receipt(record):
        return weapon_profile_actions.undo(op, record, expected)
    if treatment_receipt(record):
        return undo(op, record, expected)
    if visit_only_receipt(record):
        return _undo_visit(op, record, expected)
    if credit_only_receipt(record):
        return _undo_credit_action(op, record, expected)
    if (
        record.state == ActionRecord.State.STARTED
        and str(record.completed_event_id) == expected.get("completed")
        and record.revision == expected.get("revision", -2) + 1
    ):
        return record
    if record.outcome_id is None or not isinstance(
        record.outcome.operation, ResolveAdvancement
    ):
        raise Refusal(
            "You cannot undo this action. Only completed earned advancements can be undone."
        )
    if expected != advancement_undo_snapshot(record):
        raise Refusal("The advancement changed. Review it again before undoing it.")
    rating_before = record.fighter.recompute_rating()
    detail = undo_advancement_result(op, record)
    rating_after = record.fighter.recompute_rating()
    record.state = ActionRecord.State.STARTED
    record.review = {}
    record.revision += 1
    record.save(update_fields=["state", "review", "revision", "modified"])
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_UNDONE,
        action_record=record,
        rating_delta=rating_after - rating_before,
        note=detail[:255],
    )
    return record


def review_action_correction(op, record, *, terms):
    record = _locked(op, record)
    _refuse_unless_owned(op, record.fighter)
    if (
        record.state != ActionRecord.State.COMPLETED
        or record.outcome_id is None
        or record_only_receipt(record)
    ):
        raise Refusal("That action use has no completed result to correct.")
    configured = record.outcome.operation
    from n26.library.models import AugmentCarriedItem, ResolveAdvancement

    if not isinstance(configured, (AugmentCarriedItem, ResolveAdvancement)):
        raise Refusal("That action result cannot be corrected here.")
    proposed = deepcopy(terms)
    record.revision += 1
    record.review = {
        "correction": True,
        "additional_use": record.review.get("additional_use", False),
        "content": _content_snapshot(record.action),
        "target": _target_snapshot(record, configured, proposed),
        "terms": proposed,
    }
    record.save(update_fields=["revision", "review", "modified"])
    return record


def correct_action(op, record, *, revision, review, terms):
    record = _locked(op, record)
    _refuse_unless_owned(op, record.fighter)
    if (
        record.state != ActionRecord.State.COMPLETED
        or record.outcome_id is None
        or record_only_receipt(record)
    ):
        raise Refusal("That action use has no completed result to correct.")
    proposed = deepcopy(terms)
    if (
        revision != record.revision
        or review != record.review
        or record.review.get("correction") is not True
        or proposed != record.review.get("terms")
    ):
        raise Refusal("Review this correction again before confirming it.")
    configured = record.outcome.operation
    if _content_snapshot(record.action) != record.review.get("content"):
        raise Refusal("The action changed. Review this correction again.")
    if not _review_target_matches(
        record, configured, proposed, record.review.get("target")
    ):
        raise Refusal("The fighter changed. Review this correction again.")
    from n26.library.models import AugmentCarriedItem, ResolveAdvancement

    rating_before = record.fighter.recompute_rating()
    if isinstance(configured, AugmentCarriedItem):
        from n26.core.augmentations import correct_augmentation

        result = correct_augmentation(op, record, configured, proposed)
    elif isinstance(configured, ResolveAdvancement):
        from n26.core.advancements import correct_advancement

        result = correct_advancement(op, record, configured, proposed)
    else:
        raise Refusal("That action result cannot be corrected here.")
    rating_after = record.fighter.recompute_rating()
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_CORRECTED,
        action_record=record,
        rating_delta=rating_after - rating_before,
        note=str(record.outcome),
    )
    record.terms = {**proposed, **_recorded_action_terms(record)}
    record.review = {
        "correction_completed": True,
        "revision": record.revision,
        "additional_use": record.review.get("additional_use", False),
    }
    record.save(update_fields=["terms", "review", "modified"])
    return record, result

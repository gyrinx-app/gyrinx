import json
from collections.abc import Mapping
from contextlib import nullcontext
from copy import copy
from dataclasses import dataclass, field, replace
from urllib.parse import urlencode
from uuid import uuid4

from django.core import signing
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse

from n26 import flags
from n26.core import fitting_actions, rolled_results, weapon_profile_actions
from n26.core.access import actions_for
from n26.core.action_flow import (
    ReceiptLine,
    UnitCharge,
    earned_threshold,
    payment_figures,
    payment_tallies,
    receipt_lines,
)
from n26.core.action_forms import (
    ActionOutcomeForm,
    ActionSelectionForm,
    ApplyByHandForm,
    ConfirmActionForm,
    EffectSelectionForm,
    EmptyActionForm,
    StartActionForm,
    with_start_fields,
)
from n26.core.action_payments import Balance, Quote, QuotedLine, Resource
from n26.core.action_records import (
    PostCycleUnavailable,
    active_action_record,
    check_record_cycle,
    counter_award_receipt,
    counter_undo_snapshot,
    credit_only_receipt,
    credit_undo_snapshot,
    eligible_outcomes,
    outcome_members,
    preview_changes_review,
    quote_for,
    record_only_receipt,
    record_only_undo_snapshot,
    undoable_record_only_receipt,
    visit_only_receipt,
    visit_undo_snapshot,
)
from n26.core.counter_tracking import is_active as counter_tracking_is_active
from n26.core.effect_removal import (
    treatment_receipt,
)
from n26.core.effect_removal import (
    undo_snapshot as treatment_undo_snapshot,
)
from n26.core.flow import FlowStep
from n26.core.hire_policy import POST_CYCLE_HOLD, role_blocks_action
from n26.core.models import ActionAllowance, ActionRecord, LedgerEvent, SkillSelection
from n26.core.operations import Refusal
from n26.core.tactics import TacticTableUnavailable
from n26.core.trading import ConflictingVisit
from n26.library.models import (
    Action,
    ApplyChanges,
    AugmentCarriedItem,
    ChangeFittings,
    GenerateGangTactic,
    ImproveWeapon,
    ModelCheck,
    ModifyWeaponProfile,
    RecordAction,
    RemoveSelectedEffects,
    ResolveAdvancement,
    RollForResult,
    TreatModel,
)

_REVIEW_WITHOUT_SELECTION = (ApplyChanges, RecordAction, RollForResult)


@dataclass
class StageInput:
    data: Mapping[str, str]
    query: Mapping[str, str]
    actor: object
    submitted: bool = False
    op: object = None
    notices: list = field(default_factory=list)

    def notice(self, tone, text):
        self.notices.append({"tone": tone, "text": text})


@dataclass
class StagePage:
    context: dict


class ReviewChanged(Refusal):
    """Confirmation needs a fresh view of the action."""


@dataclass
class StageNavigation:
    href: str
    notices: list = field(default_factory=list)
    skill_attempt: dict | None = None


def navigate(destination, *, skill_attempt=None, **kwargs):
    return StageNavigation(
        reverse(destination, kwargs=kwargs) if kwargs else destination,
        skill_attempt=skill_attempt,
    )


REVIEW_SALT = "n26.fighter-action-review"
UNDO_SALT = "n26.fighter-action-undo"


def flow_url(fighter, record, step):
    return flow_url_for(fighter, record.pk, step)


def flow_url_for(fighter, record_id, step):
    return reverse("n26-action-flow", args=[fighter.pk, record_id, step])


def link_action_panels(fighter, panels):
    for panel in panels:
        if (
            not panel.problem
            and panel.available_uses != 0
            and not any(not draft.suspended for draft in panel.drafts)
        ):
            panel.start_href = reverse(
                "n26-action-start", args=[fighter.pk, panel.action_id]
            )
            if panel.allowance_id:
                panel.start_href += f"?allowance={panel.allowance_id}"
                panel.menu = [
                    {
                        "label": "Mark as applied",
                        "threshold": panel.allowance_threshold,
                        "target": {
                            "target_kind": "by-hand",
                            "target_id": panel.action_id,
                            "target_allowance": panel.allowance_id,
                            "target_allowance_present": "1",
                        },
                        "href": reverse(
                            "n26-action-by-hand", args=[fighter.pk, panel.action_id]
                        )
                        + f"?allowance={panel.allowance_id}",
                    }
                ]
        panel.menu += [
            {
                "label": "Mark as applied"
                if len(panel.drafts) == 1
                else f"Mark flow {number} as applied",
                "href": flow_url_for(fighter, draft.key, "by-hand"),
                "threshold": draft.earned_threshold,
                "target": {
                    "target_kind": "flow",
                    "target_id": draft.key,
                    "target_step": "by-hand",
                    "revision": str(draft.revision),
                },
            }
            for number, draft in enumerate(panel.drafts, start=1)
            if draft.earned and not draft.problem
        ]
        panel.drafts = [
            replace(draft, href=flow_url_for(fighter, draft.key, "resume"))
            for draft in panel.drafts
        ]
        panel.completed = [
            replace(
                completed, reopen_href=flow_url_for(fighter, completed.key, "reopen")
            )
            if completed.applied_by_hand
            else replace(
                completed,
                href=flow_url_for(fighter, completed.key, "done"),
                undo_href=flow_url_for(fighter, completed.key, "undo")
                if completed.undoable
                else "",
            )
            for completed in panel.completed
        ]
    return panels


def split_action_panels(panels):

    return (
        [
            panel
            for panel in panels
            if panel.start_href or panel.drafts or panel.held_uses
        ],
        [panel for panel in panels if panel.completed],
    )


def _outcomes(action):
    return [member.outcome for member in outcome_members(action)]


def draft_step(record):
    """Open the saved draft at the next decision, or review if none remain."""
    if not record.outcome_id:
        return "outcome"
    if record.review:
        return "review"
    configured = record.outcome.operation
    if isinstance(configured, _REVIEW_WITHOUT_SELECTION):
        return "review"
    if isinstance(configured, ResolveAdvancement) and record.terms.get("pickable_id"):
        return "skill"
    return "choose"


def _has_outcome_choice(outcomes, record):
    return len(outcomes) != 1 or (
        record is not None and record.outcome_id not in (None, outcomes[0].pk)
    )


def _description(outcome):
    configured = outcome.operation
    if isinstance(configured, ChangeFittings):
        return "Move a fitting to the gang stash or fit equipment to a carried item."
    if isinstance(configured, (ModifyWeaponProfile, ImproveWeapon)):
        return (
            "Improve every profile on a carried or stashed weapon."
            if isinstance(configured, ImproveWeapon)
            else "Choose an equipped weapon profile to modify."
        )
    if isinstance(configured, (ModelCheck, TreatModel)):
        return "Choose another fighter and resolve the check."
    if isinstance(configured, RollForResult):
        return str(configured)
    if isinstance(configured, RecordAction):
        return configured.guidance
    if isinstance(configured, GenerateGangTactic):
        return "Generate one Gang Tactic from a table available to the gang."
    if isinstance(configured, RemoveSelectedEffects):
        return configured.guidance
    if isinstance(configured, AugmentCarriedItem):
        return "Raise the level of one carried item by one tier."
    if isinstance(configured, ApplyChanges):
        return ""
    return "Gain an advancement."


def _steps(
    record=None,
    *,
    action=None,
    stage="start",
    correction=False,
    promotion=None,
    links=None,
    outcomes=None,
):
    if stage in {"undo", "on-hold", "reopen"}:
        return []
    action = action or (record.action if record else None)
    if outcomes is None:
        outcomes = _outcomes(action) if action else []
    only_outcome = outcomes[0] if len(outcomes) == 1 else None
    outcome = record.outcome if record and record.outcome_id else only_outcome
    configured = outcome.operation if outcome else None
    choice = [("start", "Choice")] if _has_outcome_choice(outcomes, record) else []
    skipped = {}
    if stage == "done" and record and record_only_receipt(record):
        stages = [*choice, ("review", "Review"), ("done", "Completed")]
    elif isinstance(configured, ResolveAdvancement):
        from n26.core.promotions import replaces_roll

        if promotion is None:
            promotion = record is not None and replaces_roll(record, configured)
        stages = []
        if not correction:
            stages.extend(choice)
            stages.append(("roll", "Roll"))
        stages += [
            ("advancement", "Promotion" if promotion else "Advancement"),
            ("skill", "Skill or power"),
            ("review", "Review"),
            ("done", "Completed"),
        ]
        if promotion:
            skipped["roll"] = "This promotion replaces the 2D6 roll."
        target = record.review.get("target", {}) if record else {}
        skill = getattr(record, "skill_selection", None)
        takes_a_skill = (
            stage == "skill"
            or (stage == "review" and isinstance(target, dict) and target.get("skill"))
            or (
                stage == "done"
                and skill
                and skill.skill_assignment_id
                and not skill.skill_assignment.archived
            )
        )
        if stage in {"review", "done"} and not takes_a_skill:
            skipped["skill"] = "This result does not grant a skill or power."
    else:
        middle = (
            [("choose", "Item and tier")]
            if isinstance(configured, AugmentCarriedItem)
            else (
                [("choose", "Selection")]
                if configured is None
                and any(
                    not (
                        item.apply_changes_id
                        or item.record_action_id
                        or item.roll_for_result_id
                    )
                    for item in outcomes
                )
                else []
            )
        )
        if isinstance(configured, (ModelCheck, TreatModel)):
            middle = [("choose", "Choose fighter")]
        if isinstance(configured, (ModifyWeaponProfile, ImproveWeapon)):
            middle = [
                (
                    "choose",
                    "Weapon and improvement"
                    if isinstance(configured, ImproveWeapon)
                    else "Weapon profile",
                )
            ]
        if isinstance(configured, ChangeFittings):
            middle = [("choose", "Equipment changes")]
        if isinstance(configured, GenerateGangTactic):
            middle = [("choose", "Choose table")]
        if isinstance(configured, RemoveSelectedEffects):
            middle = [("choose", "Select effects")]
        stages = [("correct", "Choose tier")] if correction else [*choice, *middle]
        stages += [("review", "Review"), ("done", "Completed")]
    keys = [key for key, _ in stages]
    current = keys.index(stage) if stage in keys else None
    return [
        FlowStep(
            label,
            current=index == current,
            complete=current is not None and index < current and key not in skipped,
            skipped=key in skipped,
            skip_reason=skipped.get(key, ""),
            href=links.get(key, "")
            if links and current is not None and index < current and key not in skipped
            else "",
        )
        for index, (key, label) in enumerate(stages)
    ]


def _record_or_404(fighter, key):
    try:
        record = get_object_or_404(
            ActionRecord.objects.select_related(
                "action",
                "outcome",
                "cycle__campaign",
                "advancement_selection",
                "skill_selection",
                "completed_event",
                "allowance__rank_table__counter",
            ),
            pk=key,
            fighter=fighter,
            gang=fighter.gang,
        )
        # The workflow already loaded these along with the fighter's membership.
        record.fighter = fighter
        record.gang = fighter.gang
        return record
    except ValidationError:
        raise Http404("No such action use") from None


def _review_identity(record):
    if not record._state.adding:
        return str(record.pk)
    return [
        str(record.fighter_id),
        str(record.action_id),
        str(record.allowance_id or ""),
        str(record.request_key),
    ]


def _review_token(record, *, warning=""):
    return signing.dumps(
        {
            "record": _review_identity(record),
            "revision": record.revision,
            "review": record.review,
            **({"post_cycle_warning": warning} if warning else {}),
        },
        salt=REVIEW_SALT,
        compress=True,
    )


def _submitted_review(record, token):
    try:
        reviewed = signing.loads(token, salt=REVIEW_SALT)
    except signing.BadSignature:
        raise Refusal("Review this action again before confirming it.") from None
    if reviewed.get("record") != _review_identity(record):
        raise Refusal("That confirmation belongs to another action use.")
    return reviewed


def _review_payments(record):
    target = record.review.get("target")
    unit_charges = {}
    breakdowns = {}
    free_payment = ()
    if isinstance(target, dict) and target.get("care") and target["plan"] != "decline":
        from n26.core.action_flow import Fact, PaymentTally
        from n26.core.medical_care import treatment_charges

        cost = next(
            (
                part["amount"]
                for part in record.review.get("price", [])
                if part["resource"] == "credits"
            ),
            0,
        )
        charges = treatment_charges(target)
        extra = cost - target["price"]
        if extra > 0:
            charges.append(Fact("Action price", f"{extra}¢"))
        # A single charge repeats the total without explaining it.
        if len(charges) == 1:
            charges = []
        if cost:
            breakdowns[Balance(Resource.CREDITS, str(record.gang_id))] = charges
        else:
            free_payment = (
                PaymentTally(
                    (*charges, Fact("This action", "0¢", ruled=True, strong=True))
                ),
            )
    if isinstance(target, dict) and target.get("effects") and "unit_price" in target:
        unit_charges[Balance(Resource.CREDITS, str(record.gang_id))] = UnitCharge(
            len(target["effects"]),
            target["unit_price"],
            target.get("discount", 0),
            target.get("discount_source", ""),
        )
    if (
        isinstance(target, dict)
        and target.get("effects")
        and target.get("discount")
        and not any(
            part["resource"] == "credits" for part in record.review.get("price", [])
        )
    ):
        from n26.core.action_flow import Fact, PaymentTally

        free_payment = (
            PaymentTally(
                (
                    Fact(
                        "Selection price",
                        f"{len(target['effects'])} × {target['unit_price']}¢",
                    ),
                    Fact(target["discount_source"], f"−{target['discount']}¢"),
                    Fact("This action", "0¢", ruled=True, strong=True),
                )
            ),
        )
    return free_payment + payment_tallies(
        Quote(
            tuple(
                QuotedLine(
                    Balance(
                        Resource(part["resource"]),
                        part["gang_id"],
                        part["assignment_id"],
                    ),
                    part["amount"],
                    part["available"],
                    part["position"],
                    part["name"],
                )
                for part in record.review.get("price", [])
            )
        ),
        unit_charges=unit_charges,
        breakdowns=breakdowns,
    )


def record_home(fighter, record, actor):
    if (
        record
        and record.cycle_id
        and record.action.timing == Action.Timing.POST_CYCLE
        and flags.post_cycle_enabled(actor)
    ):
        from n26.core.post_cycle import can_open, ending_for

        campaign = record.cycle.campaign
        entry = ending_for(campaign, record.cycle_id)
        if entry and can_open(actor, campaign, record.gang, entry):
            return reverse(
                "n26-post-cycle",
                args=[campaign.pk, record.gang_id, record.cycle_id],
            )
    return reverse("n26-edit-fighter", args=[fighter.pk])


def _page(
    command,
    fighter,
    action,
    *,
    record=None,
    preview=None,
    allowance=None,
    stage="start",
    correction=False,
    promotion=None,
    available_outcomes=None,
    **context,
):
    back = record_home(fighter, record, command.actor)
    sequence = back != reverse("n26-edit-fighter", args=[fighter.pk])
    if available_outcomes is None:
        available_outcomes = eligible_outcomes(action, fighter)
    direct = (
        stage in {"review", "done"}
        and not correction
        and not _has_outcome_choice(available_outcomes, record)
        and isinstance(available_outcomes[0].operation, _REVIEW_WITHOUT_SELECTION)
    )
    current = record or preview
    if direct and current and isinstance(available_outcomes[0].operation, ApplyChanges):
        target = current.review.get("target")
        if (
            isinstance(target, list)
            and target
            and all(line["kind"] in {"counter", "credits"} for line in target)
        ):
            context["show_outcome"] = False
    cancel_href = flow_url(fighter, record, "cancel") if _can_cancel(record) else ""
    outcome_href = (
        flow_url(fighter, record, "outcome")
        if _can_cancel(record)
        and not correction
        and stage not in {"start", "done", "cancel", "by-hand", "on-hold"}
        and _has_outcome_choice(available_outcomes, record)
        else ""
    )
    done_href = ""
    if stage == "done":
        done_href = back + "?actions=recorded" if sequence else back
        back_href = context.get("correct_href", "")
        back_label = "Change result" if back_href else ""
    elif stage == "undo":
        back_href = flow_url(fighter, record, "done")
        back_label = "← Back to result"
    elif direct and sequence:
        back_href = ""
        back_label = ""
    elif stage == "cancel":
        back_href = flow_url(fighter, record, "resume")
        back_label = "Save and return later"
    elif stage == "skill":
        back_href = flow_url(fighter, record, "correct" if correction else "choose")
        if correction:
            back_href += "?" + urlencode({"pick": context["selected_pick"]})
        back_label = "← Back"
    elif stage == "review" and record is not None and context.get("change_href"):
        target = record.review.get("target", {})
        if isinstance(target, dict) and target.get("skill"):
            back_href = flow_url(fighter, record, "skill")
            if correction:
                back_href += "?" + urlencode(
                    {"pick": record.review["terms"]["pickable_id"]}
                )
        else:
            back_href = context["change_href"]
        back_label = "← Back"
    elif (
        stage == "advancement"
        and record is not None
        and not correction
        and context.get("roll_value")
        and not record.completed_event_id
    ):
        back_href = flow_url(fighter, record, "roll")
        back_label = "← Back"
    elif outcome_href:
        back_href = outcome_href
        back_label = "← Back"
    else:
        back_href = back
        back_label = "Back to post-cycle sequence" if sequence else "← Back to model"
    links = {}
    if record and stage in {
        "roll",
        "advancement",
        "skill",
        "choose",
        "correct",
        "review",
    }:
        choose = flow_url(fighter, record, "correct" if correction else "choose")
        links = {
            "start": outcome_href,
            "choose": choose,
            "correct": choose,
            "advancement": back_href if stage == "skill" else choose,
            "skill": back_href if stage == "review" else "",
        }
        if not correction and not record.completed_event_id:
            links["roll"] = flow_url(fighter, record, "roll")
    return StagePage(
        {
            "miniature": fighter,
            "gang": fighter.gang,
            "action": action,
            "record": record,
            "earned_threshold": earned_threshold(
                record.allowance if record is not None else allowance
            ),
            "stage": stage,
            "correction": correction,
            "steps": []
            if direct
            else _steps(
                current,
                action=action,
                stage=stage,
                correction=correction,
                promotion=promotion,
                links=links,
                outcomes=available_outcomes,
            ),
            "back": back,
            "post_cycle_href": back if sequence else "",
            "post_cycle_name": record.cycle.name
            if record is not None and sequence
            else "",
            "back_href": back_href,
            "resume_href": flow_url(fighter, record, "resume") if record else "",
            "back_label": back_label,
            "done_href": done_href,
            "cancel_href": cancel_href,
            "selection_summary": _selection_summary(record, stage),
            "outcome_href": outcome_href,
            **context,
        },
    )


def _completed_visit(record, actor, visit_only):
    visit_href = ""
    visit_note = ""
    can_undo_visit = False
    target = record.review.get("target")
    if isinstance(target, list) and any(
        line["kind"] == "trade_points" for line in target
    ):
        open_visit = record.ledger_events.filter(
            kind=LedgerEvent.Kind.VISITED_TRADING_POST,
            trading_post_visit__isnull=False,
            trading_post_visit__closed__isnull=True,
        ).exists()
        if not open_visit:
            visit_note = "This Trading Post visit has ended."
        elif record.gang.owner_id == actor.pk:
            visit_href = reverse("n26-gang-trade-points", args=[record.gang_id])
        else:
            visit_note = "The gang owner can spend these Trade Points or finish the visit from Actions on the gang page."
        if visit_only and open_visit:
            try:
                visit_undo_snapshot(record)
                can_undo_visit = True
            except Refusal as refusal:
                visit_note = " ".join(filter(None, (visit_note, str(refusal))))
    return visit_href, visit_note, can_undo_visit


def _refusal_page(command, fighter, action, refusal, *, record=None, correction=False):
    if command.submitted:
        raise refusal
    if isinstance(refusal, ConflictingVisit):
        manage_href = ""
        if fighter.gang.owner_id == command.actor.pk:
            manage_href = reverse("n26-gang-trade-points", args=[fighter.gang.pk])
            if record:
                manage_href += "?" + urlencode(
                    {
                        "return_url": flow_url(fighter, record, "resume"),
                        "visit": str(refusal.visit_id),
                    }
                )
        return _page(
            command,
            fighter,
            action,
            record=record,
            stage="visit-blocked",
            form=EmptyActionForm(),
            blocked_visit_href=manage_href,
        )
    form = EmptyActionForm({})
    form.add_error(None, str(refusal))
    return _page(
        command,
        fighter,
        action,
        record=record,
        stage="unavailable",
        correction=correction,
        form=form,
        submit_label="",
    )


def _can_cancel(record):
    if record is None or record.state != ActionRecord.State.STARTED:
        return False
    advancement = getattr(record, "advancement_selection", None)
    skill = getattr(record, "skill_selection", None)
    return not (advancement and advancement.roll_event_id) and not (
        skill and skill.random_attempts
    )


def _selection_summary(record, stage):
    if record is None:
        return ""
    if stage == "review":
        target = record.review.get("target", {})
        selected = target.get("selection") if isinstance(target, dict) else None
        if selected:
            effect = selected["effect"]
            return f"{selected['item_name']}: {selected['candidate_tier']}. {effect[:1].upper()}{effect[1:]}"
        if isinstance(target, dict) and target.get("result"):
            return (
                f"{target['result']}: {target['skill']}"
                if target.get("skill")
                else target["result"]
            )
    if stage == "done" and (earned := record.review.get("generated_tactic")):
        return earned["name"]
    if stage in {"done", "undo"}:
        selection = getattr(record, "slot_selection", None)
        if selection and selection.item_assignment and selection.intended_pick:
            return f"{selection.item_assignment.assignable}: {selection.intended_pick}."
        advancement = getattr(record, "advancement_selection", None)
        if advancement and advancement.intended_pick:
            skill = getattr(record, "skill_selection", None)
            return (
                f"{advancement.intended_pick}: {skill.selected}."
                if skill
                and skill.selected
                and skill.skill_assignment_id
                and not skill.skill_assignment.archived
                else str(advancement.intended_pick)
            )
    return ""


def _saved_skill_roll(record, *, pickable_id, skill_id, skill_kind):
    selection = getattr(record, "skill_selection", None)
    if selection is None:
        return None
    return next(
        (
            attempt["roll"]
            for attempt in reversed(selection.random_attempts)
            if attempt.get("is_available")
            and attempt.get("pickable_id") == pickable_id
            and attempt.get("skill_id") == skill_id
            and attempt.get("skill_kind", "skill") == skill_kind
        ),
        None,
    )


def _review_choice(record, *, include_roll=True):
    choice = _outcome_choice(record, include_roll=include_roll)
    if choice and record.review.get("table_dice"):
        choice = {**choice, "manualDice": True}
    return choice


def _outcome_choice(record, *, include_roll=True):

    target = record.review.get("target", {})
    if not isinstance(target, dict):
        return None
    if target.get("roll_table"):
        return rolled_results.summary(target, record.review.get("rolled_result"))
    if target.get("record_only") is True:
        return {
            "label": "",
            "title": target["outcome_name"],
            "description": target["guidance"],
            "meta": "",
        }
    if "expires_with" in target:
        return {
            "label": "",
            "title": f"{target['weapon']} · {target['profile']}",
            "description": target["fighter"],
            "meta": "",
        }
    if "subject" in target and isinstance(
        record.outcome.operation, (ModelCheck, TreatModel)
    ):
        from n26.core.model_checks import roll_receipts, summary

        result = record.review.get("model_result")
        return {**summary(target, result), "rolls": roll_receipts(target, result)}
    if "table_name" in target and isinstance(
        record.outcome.operation, GenerateGangTactic
    ):
        from n26.library.models import Dice

        gained = record.review.get("generated_tactic")
        attempts = record.review.get("table_dice", [])
        rerolls = []
        for faces in attempts[:-1]:
            number = (
                10 * faces[0] + faces[1] if target["dice"] == Dice.D66 else sum(faces)
            )
            rerolls.append(
                {
                    "label": f"Rerolled {number}",
                    "value": target["dice_prompts"]["reroll"][str(number)],
                }
            )
        return {
            **({"rollContext": rerolls} if rerolls else {}),
            "label": "Gang Tactic" if gained else "Gang Tactics table",
            "title": gained["name"] if gained else target["table_name"],
            "rolls": [
                {
                    "dice": target["dice_label"],
                    "total": gained["roll"],
                    "faces": attempts[-1]
                    if attempts
                    else list(Dice.faces(target.get("dice"), gained["roll"])),
                    "description": target["table_name"],
                }
            ]
            if gained
            else [],
            "description": (
                ""
                if gained
                else f"Roll {target['dice_label']} and add one new tactic to the gang."
            ),
            "meta": "",
        }
    if target.get("effects"):
        reviewing = record.state == ActionRecord.State.STARTED
        title = "Effects to remove" if reviewing else "Effects removed"
        if target.get("patient_name"):
            verb = "will treat" if reviewing else "treated"
            title = f"{target.get('acting_name', record.fighter.name)} {verb} {target['patient_name']}"
        return {
            "label": "",
            "title": title,
            "details": [row["label"] for row in target["effects"]],
            "description": "The model returns to Active."
            if target["clear_critical"]
            else "",
            "meta": "",
        }
    selected = target.get("selection")
    if selected:
        return {
            "label": "Selection",
            "title": f"{selected['item_name']}: {selected['candidate_tier']}",
            "description": selected["effect"],
            "meta": (
                f"Model rating {selected['rating_before']}¢ → "
                f"{selected['rating_after']}¢"
            ),
        }
    if target.get("result"):
        from n26.core.advancements import reviewed_advancement_effect

        skill = target.get("skill")
        roll = None
        effect = ""
        if include_roll and skill and target.get("skill_mode") == "random":
            roll = _saved_skill_roll(
                record,
                pickable_id=target["pickable_id"],
                skill_id=target["skill_id"],
                skill_kind=target.get("skill_kind", "skill"),
            )
        if not skill and target.get("effect"):
            effect = reviewed_advancement_effect(target)
        stashed = target.get("promotion", {}) or {}
        equipment = stashed.get("stash", [])
        equipment_note = (
            "Move to stash: " + ", ".join(item["name"] for item in equipment)
            if equipment
            else ""
        )
        return {
            "label": "",
            "title": skill or target["result"],
            "roll": roll,
            "source": f"From {target['result']}" if skill else "",
            "description": " ".join(
                text.rstrip(". ") + "."
                for text in [
                    effect,
                    target.get("promotion_result"),
                    equipment_note,
                ]
                if text
            ),
            "meta": f"Rating {target['rating']:+}¢" if target.get("rating") else "",
        }
    return None


def _visit_receipt_lines(changes):
    return [
        ReceiptLine(line["source"], f"+{line['amount']} TP", "trade_points")
        for line in changes
        if line["kind"] == "trade_points"
    ]


def _applied_facts(record):
    from n26.core.advancements import advancement_effect_text

    receipt = receipt_lines(record)
    rating = next((line.value for line in receipt if line.kind == "rating"), "")
    configured = record.outcome.operation
    applied_review = (
        not record.review.get("correction")
        and record.review.get("terms") == record.terms
    )
    credit_action = credit_only_receipt(record)
    target = (
        record.review.get("target", [])
        if applied_review and isinstance(configured, ApplyChanges)
        else []
    )
    credit_rewards = [change for change in target if change["kind"] == "credits"]
    receipt = (*receipt, *_visit_receipt_lines(target))
    if len(credit_rewards) > 1:
        receipt = (
            *(
                ReceiptLine(line["name"], f"{line['amount']:+}¢", "credits")
                for line in credit_rewards
            ),
            *(
                ReceiptLine("Total to stash", line.value, "credit_total")
                if line.kind == "credits"
                else line
                for line in receipt
            ),
        )
    if isinstance(configured, (ModifyWeaponProfile, ImproveWeapon)):
        receipt = (
            *receipt,
            *weapon_profile_actions.receipt_lines(record, completed=True),
        )
    if isinstance(configured, ChangeFittings):
        receipt = (*receipt, *fitting_actions.receipt(record, completed=True))
    choice = _review_choice(record, include_roll=False) if applied_review else None

    advancement = (
        getattr(record, "advancement_selection", None)
        if isinstance(configured, ResolveAdvancement)
        else None
    )
    if advancement and advancement.intended_pick_id:
        pick = advancement.intended_pick
        skill: SkillSelection | None = getattr(record, "skill_selection", None)
        selected = (
            skill.selected if skill is not None and skill.skill_assignment_id else None
        )
        roll = None
        if skill is not None and selected and skill.mode == skill.Mode.RANDOM:
            roll = _saved_skill_roll(
                record,
                pickable_id=str(pick.pk),
                skill_id=str(selected.pk),
                skill_kind=selected._meta.model_name,
            )
        choice = {
            "label": "",
            "title": str(selected or pick),
            "description": choice["description"]
            if choice
            else ("" if selected else advancement_effect_text(pick)),
            "meta": f"Rating {rating}" if rating else "",
            "source": f"From {pick}" if selected else "",
            "roll": roll,
        }
    elif isinstance(configured, AugmentCarriedItem) and choice is None:
        slot = getattr(record, "slot_selection", None)
        if slot and slot.item_assignment_id and slot.intended_pick_id:
            choice = {
                "label": "Selection",
                "title": f"{slot.item_assignment.assignable}: {slot.intended_pick}",
                "description": advancement_effect_text(slot.intended_pick),
                "meta": f"Rating {rating}" if rating else "",
            }
    return {
        "review_choice": choice,
        "receipt": receipt,
        "payment_tallies": _review_payments(record)
        if applied_review and (record.payment_id or not record.review.get("price"))
        else (),
        "change_preview": [
            change
            for change in target
            if change["kind"] not in {"counter", "credits", "trade_points"}
        ],
        "post_cycle_warning": record.review.get("cycle_warning", ""),
        "show_outcome": not isinstance(
            configured,
            (
                RemoveSelectedEffects,
                RollForResult,
                RecordAction,
                GenerateGangTactic,
                ModelCheck,
                TreatModel,
                ChangeFittings,
                ImproveWeapon,
                ModifyWeaponProfile,
            ),
        )
        and not credit_action
        and (not isinstance(configured, ResolveAdvancement) or choice is None),
        "outcome_description": _description(record.outcome),
    }


def action_start(command, fighter, action_id):
    gang = fighter.gang
    try:
        action = get_object_or_404(Action, pk=action_id)
    except ValidationError:
        raise Http404("No such action") from None
    if command.submitted:
        try:
            request_key = StartActionForm.base_fields["request_key"].clean(
                command.data.get("request_key")
            )
        except ValidationError:
            request_key = None
        existing = (
            ActionRecord.objects.filter(
                gang=gang, fighter=fighter, action=action, request_key=request_key
            ).first()
            if request_key
            else None
        )
        if existing:
            return navigate(flow_url(fighter, existing, "resume"))
    existing = active_action_record(fighter, action)
    if existing:
        return navigate(flow_url(fighter, existing, "resume"))
    if action.requires_ended_cycle:
        raise Http404("Start this action from its ended cycle.")
    allowances = list(
        ActionAllowance.objects.filter(fighter=fighter, action=action)
        .unused()
        .with_progression_value()
        .select_related("rank_table__counter")
        .order_by("threshold", "created", "pk")
    )
    if not allowances and action.pk not in {
        access.action.pk for access in actions_for(fighter)
    }:
        raise Http404("No such action")
    if role_blocks_action(fighter, action):
        return _role_hold(command, fighter, action)
    if not counter_tracking_is_active():
        form = EmptyActionForm({})
        form.add_error(
            None,
            "This flow is temporarily unavailable.",
        )
        try:
            prices = payment_figures(quote_for(fighter, action))
        except Refusal as refusal:
            if command.submitted:
                raise
            form.add_error(None, str(refusal))
            prices = ()
        return _page(
            command,
            fighter,
            action,
            form=form,
            prices=prices,
            tracking_unavailable=True,
            submit_label="",
            submit_variant="primary",
        )
    from n26.core.allowances import allowance_hold_reason

    held = [row for row in allowances if allowance_hold_reason(row)]
    allowances = [row for row in allowances if not allowance_hold_reason(row)]
    if not allowances and held:
        return _held_page(command, fighter, action, allowance_hold_reason(held[0]))
    outcomes = eligible_outcomes(action, fighter)
    initial = {
        "request_key": uuid4(),
        "outcome": str(outcomes[0].pk) if len(outcomes) == 1 else "",
        "allowance": command.query.get("allowance")
        or (str(allowances[0].pk) if allowances else ""),
    }
    form = StartActionForm(
        command.data or None, initial=initial, outcomes=outcomes, allowances=allowances
    )
    if len(outcomes) == 1:
        return _start_single_outcome(
            command, fighter, action, outcomes[0], allowances, form
        )
    if command.submitted and form.is_valid():
        outcome = next(
            item for item in outcomes if str(item.pk) == form.cleaned_data["outcome"]
        )
        allowance = next(
            (
                item
                for item in allowances
                if str(item.pk) == form.cleaned_data["allowance"]
            ),
            None,
        )
        try:
            with nullcontext(command.op) as op:
                record = op.start_action(
                    fighter,
                    action,
                    form.cleaned_data["request_key"],
                    allowance=allowance,
                )
                if record.state != ActionRecord.State.STARTED:
                    return navigate(flow_url(fighter, record, "done"))
                if (
                    record.outcome_id is not None
                    or record.request_key != form.cleaned_data["request_key"]
                ):
                    return navigate(flow_url(fighter, record, "resume"))
                record = op.save_action_choices(record, outcome=outcome, terms={})
                if isinstance(outcome.operation, _REVIEW_WITHOUT_SELECTION):
                    record = op.review_action(
                        record, outcome=outcome, terms=record.terms
                    )
            return navigate(flow_url(fighter, record, "resume"))
        except Refusal as refusal:
            if command.submitted:
                raise
            form.add_error(None, str(refusal))
    try:
        quote = quote_for(fighter, action)
    except Refusal as refusal:
        return _refusal_page(command, fighter, action, refusal)
    return _page(
        command,
        fighter,
        action,
        form=form,
        allowance=next(
            (
                row
                for row in allowances
                if str(row.pk) == str(form["allowance"].value())
            ),
            None,
        ),
        prices=payment_figures(quote),
        available_outcomes=outcomes,
        outcomes=[
            {
                "key": str(item.pk),
                "name": str(item),
                "description": _description(item),
                "checked": str(form["outcome"].value()) == str(item.pk),
            }
            for item in outcomes
        ],
        submit_label="Continue",
        submit_variant="primary",
    )


def _start_single_outcome(command, fighter, action, outcome, allowances, start_form):
    allowance = next(
        (
            row
            for row in allowances
            if str(row.pk) == str(start_form["allowance"].value())
        ),
        None,
    )
    preview = ActionRecord(
        gang=fighter.gang,
        fighter=fighter,
        action=action,
        outcome=outcome,
        allowance=allowance,
        request_key=start_form["request_key"].value(),
        terms={"outcome": str(outcome.pk)},
    )

    def start(values, *, terms=None):
        record = command.op.start_action(
            fighter, action, values["request_key"], allowance=allowance
        )
        return command.op.save_action_choices(
            record, outcome=outcome, terms=terms or {}
        )

    try:
        response = _single_outcome_step(
            command, fighter, preview, start_form=start_form, start=start
        )
        if isinstance(response, StagePage) and response.context["stage"] != "review":
            response.context["prices"] = payment_figures(quote_for(fighter, action))
    except Refusal as refusal:
        if command.submitted:
            raise
        return _refusal_page(command, fighter, action, refusal)
    return response


def _single_outcome_step(command, fighter, record, *, start, start_form=None):
    from n26.core.advancement_stages import advancement_step

    configured = record.outcome.operation
    if isinstance(configured, _REVIEW_WITHOUT_SELECTION):
        return _review(
            command,
            fighter,
            record,
            correction=False,
            start_form=start_form,
            start=start,
        )
    if isinstance(configured, AugmentCarriedItem):
        return _choose_augmentation(
            command,
            fighter,
            record,
            configured,
            correction=False,
            start_form=start_form,
            start=start,
        )
    if isinstance(configured, ChangeFittings):
        return _choose_fittings(
            command, fighter, record, start=start, start_form=start_form
        )
    if isinstance(configured, (ModifyWeaponProfile, ImproveWeapon)):
        return _choose_weapon(
            command, fighter, record, start=start, start_form=start_form
        )
    if isinstance(configured, (ModelCheck, TreatModel)):
        return _choose_model(
            command, fighter, record, start=start, start_form=start_form
        )
    if isinstance(configured, GenerateGangTactic):
        return _choose_tactic_table(
            command, fighter, record, start=start, start_form=start_form
        )
    if isinstance(configured, RemoveSelectedEffects):
        from n26.core.effect_removal import single_effect

        key = None if command.submitted else single_effect(record, configured)
        if key:
            record.terms = {**record.terms, "effects": [key]}
        if key or command.data.get("review"):
            return _review(
                command,
                fighter,
                record,
                correction=False,
                start=start,
                start_form=start_form,
            )
        return _choose_effects(
            command, fighter, record, configured, start=start, start_form=start_form
        )
    return advancement_step(
        command, fighter, record, start_form=start_form, start=start
    )


def action_by_hand(command, fighter, action_id):
    try:
        action = get_object_or_404(Action, pk=action_id)
    except ValidationError:
        raise Http404("No such action") from None
    try:
        allowance = (
            ActionAllowance.objects.filter(
                pk=command.query.get("allowance"), fighter=fighter, action=action
            )
            .select_related("rank_table__counter")
            .first()
            if command.query.get("allowance")
            else None
        )
    except ValidationError:
        allowance = None
    form = ApplyByHandForm(command.data or None, initial={"request_key": uuid4()})
    if command.submitted and form.is_valid():
        # Unlike a direct visit, an editor confirmation names one specific use.
        if command.data.get("surface") == "fighter-edit" and allowance is None:
            raise Refusal(
                "This earned use is no longer available. Check the current action."
            )
        try:
            with nullcontext(command.op) as op:
                record = op.apply_allowance_by_hand(
                    fighter, action, form.cleaned_data["request_key"], allowance
                )
            if record.state == ActionRecord.State.APPLIED_BY_HAND:
                command.notice("success", f"{action} marked as applied by hand.")
            else:
                command.notice("info", "This form is out of date. Nothing changed.")
            return navigate("n26-edit-fighter", pk=fighter.pk)
        except Refusal as refusal:
            if command.submitted:
                raise
            form.add_error(None, str(refusal))
    if allowance is None:
        allowance = (
            ActionAllowance.objects.filter(fighter=fighter, action=action)
            .unused()
            .eligible()
            .select_related("rank_table__counter")
            .order_by("threshold", "created", "pk")
            .first()
        )
    if allowance and role_blocks_action(fighter, action):
        return _role_hold(command, fighter, action)
    return _by_hand_page(command, fighter, action, form, allowance=allowance)


def _by_hand_page(command, fighter, action, form, *, record=None, allowance=None):
    return _page(
        command,
        fighter,
        action,
        record=record,
        allowance=allowance,
        stage="by-hand",
        form=form,
        submit_label="Mark as applied",
        submit_variant="success",
    )


def action_flow(command, fighter, record_id, step):
    record = _record_or_404(fighter, record_id)
    historical = step in {"cancel", "undo", "reopen", "done"} or (
        step == "resume" and record.state != ActionRecord.State.STARTED
    )
    try:
        check_record_cycle(command.actor, fighter.gang, record, historical=historical)
    except PostCycleUnavailable as unavailable:
        raise Http404("No such post-cycle action") from unavailable
    except Refusal as refusal:
        if command.submitted:
            raise
        return _held_page(
            command, fighter, record.action, refusal.public_message, record=record
        )
    if record.state == ActionRecord.State.CANCELLED:
        command.notice("info", "This flow was cancelled.")
        return navigate(record_home(fighter, record, command.actor))
    if record.state == ActionRecord.State.UNDONE:
        command.notice("info", "This action was undone.")
        return navigate(record_home(fighter, record, command.actor))
    if record_only_receipt(record):
        if step == "undo":
            if not undoable_record_only_receipt(record):
                raise Http404("No undo for this action use")
            return _undo(command, fighter, record)
        if step != "done":
            return navigate(flow_url(fighter, record, "done"))
        return _page(
            command,
            fighter,
            record.action,
            record=record,
            stage="done",
            review_choice=_review_choice(record),
            receipt=receipt_lines(record),
            payment_tallies=_review_payments(record) if record.payment_id else (),
            post_cycle_warning=record.review.get("cycle_warning", ""),
            show_outcome=False,
            undo_href=flow_url(fighter, record, "undo")
            if undoable_record_only_receipt(record)
            else "",
            undo_label=f"Undo {record.review['action_name']}",
        )
    if step == "undo":
        return _undo(command, fighter, record)
    if (
        record.state == ActionRecord.State.STARTED
        and step != "cancel"
        and role_blocks_action(fighter, record.action)
    ):
        return _role_hold(command, fighter, record.action, record=record)
    if (
        record.state == ActionRecord.State.STARTED
        and record.allowance_id
        and step not in {"cancel", "reopen"}
    ):
        from n26.core.allowances import require_allowance_available

        try:
            require_allowance_available(record.allowance)
        except Refusal as refusal:
            return _held_page(
                command, fighter, record.action, str(refusal), record=record
            )
    if step == "by-hand" and record.state == ActionRecord.State.STARTED:
        form = EmptyActionForm(command.data or None)
        if command.submitted:
            try:
                with nullcontext(command.op) as op:
                    op.apply_action_by_hand(record)
                command.notice("success", f"{record.action} marked as applied by hand.")
                return navigate(record_home(fighter, record, command.actor))
            except Refusal as refusal:
                if command.submitted:
                    raise
                form.add_error(None, str(refusal))
        return _by_hand_page(command, fighter, record.action, form, record=record)
    if step == "reopen":
        if command.submitted:
            try:
                with nullcontext(command.op) as op:
                    op.reopen_action(record)
                command.notice("success", f"{record.action} is waiting again.")
            except Refusal:
                raise
        if command.submitted:
            return navigate(record_home(fighter, record, command.actor))
        return _page(
            command,
            fighter,
            record.action,
            record=record,
            stage="reopen",
            form=EmptyActionForm(),
            submit_label="Undo marking as applied",
            submit_variant="primary",
        )
    if record.state == ActionRecord.State.APPLIED_BY_HAND:
        command.notice("info", "This earned use was applied by hand.")
        return navigate(record_home(fighter, record, command.actor))
    if not record.outcome_id and step in {
        "resume",
        "choose",
        "correct",
        "skill",
        "roll",
        "outcome",
        "review",
    }:
        outcomes = eligible_outcomes(record.action, fighter)
        if not outcomes:
            return _refusal_page(
                command,
                fighter,
                record.action,
                Refusal("This model has no available outcomes for this action."),
                record=record,
            )
        if len(outcomes) == 1:
            (outcome,) = outcomes
            first_step = (
                "review"
                if isinstance(outcome.operation, _REVIEW_WITHOUT_SELECTION)
                else "choose"
            )
            if step != first_step:
                return navigate(flow_url(fighter, record, first_step))
            preview = copy(record)
            preview.outcome = outcome
            preview.terms = {"outcome": str(outcome.pk)}

            def select(_values, *, terms=None):
                return command.op.save_action_choices(
                    record, outcome=outcome, terms=terms or {}
                )

            try:
                return _single_outcome_step(command, fighter, preview, start=select)
            except Refusal as refusal:
                return _refusal_page(
                    command, fighter, record.action, refusal, record=record
                )
        if step == "outcome":
            return _choose_outcome(command, fighter, record, outcomes)
        return navigate(flow_url(fighter, record, "outcome"))
    if step == "resume":
        next_step = (
            "done"
            if record.state == ActionRecord.State.COMPLETED
            else draft_step(record)
        )
        return navigate(flow_url(fighter, record, next_step))
    if step == "cancel":
        if command.submitted:
            try:
                with nullcontext(command.op) as op:
                    op.cancel_action(record)
                command.notice("success", "Flow cancelled.")
            except Refusal:
                raise
            return navigate(record_home(fighter, record, command.actor))
        return _page(
            command,
            fighter,
            record.action,
            record=record,
            stage="cancel",
            form=EmptyActionForm(),
            submit_label="Cancel flow",
            submit_variant="danger",
        )
    if step == "done":
        if record.state != ActionRecord.State.COMPLETED:
            return navigate(flow_url(fighter, record, "resume"))
        can_correct = isinstance(
            record.outcome.operation, (AugmentCarriedItem, ResolveAdvancement)
        )
        counter = counter_award_receipt(record)
        credit_action = credit_only_receipt(record)
        visit = visit_only_receipt(record)
        visit_href, visit_note, can_undo_visit = _completed_visit(
            record, command.actor, visit
        )
        return _page(
            command,
            fighter,
            record.action,
            record=record,
            stage="done",
            **_applied_facts(record),
            **(
                weapon_profile_actions.bearer_link(record)
                if isinstance(
                    record.outcome.operation, (ModifyWeaponProfile, ImproveWeapon)
                )
                else {}
            ),
            tactics_href=reverse(
                "n26-gang-tactics",
                args=[record.gang_id],
                query={"card": earned["card"]},
            )
            if (earned := record.review.get("generated_tactic"))
            else "",
            visit_href=visit_href,
            visit_note=visit_note,
            correct_href=flow_url(fighter, record, "correct") if can_correct else "",
            undo_href=flow_url(fighter, record, "undo")
            if counter
            or credit_action
            or treatment_receipt(record)
            or weapon_profile_actions.receipt(record)
            or can_undo_visit
            or (
                record.allowance_id
                and isinstance(record.outcome.operation, ResolveAdvancement)
            )
            else "",
            undo_label=(
                f"Undo {record.recorded_name}"
                if counter
                or credit_action
                or treatment_receipt(record)
                or weapon_profile_actions.receipt(record)
                else "Undo contribution"
                if visit
                else "Undo advancement"
            ),
        )
    correction = record.state == ActionRecord.State.COMPLETED
    if step == "outcome" and not correction:
        outcomes = eligible_outcomes(record.action, fighter)
        if not _has_outcome_choice(outcomes, record):
            return navigate(flow_url(fighter, record, "resume"))
        return _choose_outcome(command, fighter, record, outcomes)
    if step == "review":
        return _review(command, fighter, record, correction=correction)
    if step not in {"choose", "correct", "skill", "roll"}:
        raise Http404("No such flow step")
    if correction and step not in {"correct", "skill"}:
        return navigate(flow_url(fighter, record, "done"))
    configured = record.outcome.operation if record.outcome_id else None
    if isinstance(configured, ChangeFittings):
        return _choose_fittings(command, fighter, record)
    if isinstance(configured, (ModifyWeaponProfile, ImproveWeapon)):
        return _choose_weapon(command, fighter, record)
    if isinstance(configured, (ModelCheck, TreatModel)):
        return _choose_model(command, fighter, record)
    if isinstance(configured, GenerateGangTactic):
        if correction:
            return navigate(flow_url(fighter, record, "done"))
        return _choose_tactic_table(command, fighter, record)
    if isinstance(configured, RemoveSelectedEffects):
        if correction:
            return navigate(flow_url(fighter, record, "done"))
        return _choose_effects(command, fighter, record, configured)
    if step == "roll" and not isinstance(configured, ResolveAdvancement):
        return navigate(flow_url(fighter, record, "choose"))
    if isinstance(configured, AugmentCarriedItem):
        try:
            return _choose_augmentation(
                command, fighter, record, configured, correction=correction
            )
        except Refusal as refusal:
            return _refusal_page(
                command,
                fighter,
                record.action,
                refusal,
                record=record,
                correction=correction,
            )
    if isinstance(configured, _REVIEW_WITHOUT_SELECTION):
        return navigate(flow_url(fighter, record, "review"))
    from n26.core.advancement_stages import advancement_step

    try:
        return advancement_step(
            command, fighter, record, step=step, correction=correction
        )
    except Refusal as refusal:
        if command.submitted:
            raise
        form = EmptyActionForm({})
        form.add_error(None, str(refusal))
        return _page(
            command,
            fighter,
            record.action,
            record=record,
            form=form,
            stage="advancement",
            correction=correction,
        )


def _choose_outcome(command, fighter, record, outcomes):
    form = ActionOutcomeForm(
        command.data or None,
        outcomes=outcomes,
        initial={"outcome": str(record.outcome_id)},
    )
    if command.submitted and form.is_valid():
        outcome = next(
            item for item in outcomes if str(item.pk) == form.cleaned_data["outcome"]
        )
        try:
            with nullcontext(command.op) as op:
                record = op.save_action_choices(record, outcome=outcome, terms={})
                if isinstance(outcome.operation, _REVIEW_WITHOUT_SELECTION):
                    record = op.review_action(
                        record, outcome=outcome, terms=record.terms
                    )
            return navigate(flow_url(fighter, record, "resume"))
        except Refusal as refusal:
            if command.submitted:
                raise
            form.add_error(None, str(refusal))
    try:
        quote = quote_for(fighter, record.action)
    except Refusal as refusal:
        return _refusal_page(command, fighter, record.action, refusal, record=record)
    from n26.core.trading import visit_choice_descriptions

    descriptions = (
        visit_choice_descriptions(record, outcomes, quote)
        if record.action.requires_ended_cycle
        else {}
    )
    return _page(
        command,
        fighter,
        record.action,
        record=record,
        form=form,
        prices=payment_figures(quote),
        available_outcomes=outcomes,
        outcomes=[
            {
                "key": str(item.pk),
                "name": str(item),
                "description": descriptions.get(item.pk, _description(item)),
                "checked": str(form["outcome"].value()) == str(item.pk),
            }
            for item in outcomes
        ],
        submit_label="Continue",
        submit_variant="primary",
    )


def _choose_fittings(command, fighter, record, *, start=None, start_form=None):
    rule = record.outcome.operation
    form = with_start_fields(
        fitting_actions.FittingForm(
            command.data or None,
            initial={"selection": json.dumps(record.terms.get("fittings", {}))},
        ),
        start_form,
    )
    if command.submitted and form.is_valid():
        terms = {"fittings": form.cleaned_data["selection"]}
        if start:
            record = start(form.cleaned_data, terms=terms)
        command.op.review_action(record, outcome=record.outcome, terms=terms)
        return navigate(flow_url(fighter, record, "review"))
    options = fitting_actions.choices(record, rule, actor=command.actor)
    return _page(
        command,
        fighter,
        record.action,
        record=None if start else record,
        preview=record if start else None,
        allowance=record.allowance,
        stage="choose",
        form=form,
        fittings=options,
        submit_label="Review" if options["hosts"] else "",
        submit_variant="primary",
    )


def _choose_weapon(command, fighter, record, *, start=None, start_form=None):
    rows = weapon_profile_actions.choices(record)
    choices = [(row["value"], row["profile"]) for row in rows if not row["reason"]]
    if start and (
        (not command.submitted and len(choices) == 1) or command.data.get("review")
    ):
        if not command.submitted:
            record.terms = {**record.terms, "profile": choices[0][0]}
        return _review(
            command,
            fighter,
            record,
            correction=False,
            start=start,
            start_form=start_form,
        )
    form = with_start_fields(
        ActionSelectionForm(
            command.data or None,
            choices=choices,
            initial={"selection": record.terms.get("profile", "")},
        ),
        start_form,
    )
    if command.submitted and form.is_valid():
        terms = {"profile": form.cleaned_data["selection"]}
        if start:
            record = start(form.cleaned_data, terms=terms)
        command.op.review_action(record, outcome=record.outcome, terms=terms)
        return navigate(flow_url(fighter, record, "review"))
    return _page(
        command,
        fighter,
        record.action,
        record=None if start else record,
        preview=record if start else None,
        allowance=record.allowance,
        stage="choose",
        form=form,
        weapon_profiles=rows,
        whole_weapons=isinstance(record.outcome.operation, ImproveWeapon),
        submit_label="Review" if choices else "",
        submit_variant="primary",
    )


def _choose_model(command, fighter, record, *, start=None, start_form=None):
    from n26.core import model_checks
    from n26.core.fighter_choices import fighter_choices

    config = record.outcome.operation

    patients, folds = model_checks.candidates(record, config)
    choices = [(str(patient.pk), patient.name) for patient in patients]
    care = getattr(config, "medical_care", None)
    deliberate = isinstance(config, ModelCheck) and config.require_target_selection
    if (
        start
        and not care
        and not deliberate
        and (
            (not command.submitted and len(choices) == 1) or command.data.get("review")
        )
    ):
        if not command.submitted:
            record.terms = {**record.terms, "subject": choices[0][0]}
        return _review(
            command,
            fighter,
            record,
            correction=False,
            start=start,
            start_form=start_form,
        )
    from n26.core.action_forms import MedicalSelectionForm
    from n26.core.medical_care import options

    form_class = MedicalSelectionForm if care else ActionSelectionForm
    initial = {
        "selection": record.terms.get(
            "subject", choices[0][0] if not deliberate and len(choices) == 1 else ""
        )
    }
    if care:
        initial.update(
            {
                "plan": record.terms.get("plan", "treat"),
                "units": str(record.terms.get("units", 0)),
                "kit": record.terms.get("kit", "keep"),
                "suppliers": ",".join(record.terms.get("suppliers", [])),
            }
        )
    form = with_start_fields(
        form_class(command.data or None, choices=choices, initial=initial), start_form
    )
    if command.submitted and form.is_valid():
        terms = {"subject": form.cleaned_data["selection"]}
        if care:
            terms.update(
                {
                    "plan": form.cleaned_data["plan"],
                    "units": form.cleaned_data["units"] or 0,
                    "kit": form.cleaned_data["kit"],
                    "suppliers": [
                        key for key in form.cleaned_data["suppliers"].split(",") if key
                    ],
                }
            )
        if start:
            record = start(form.cleaned_data, terms=terms)
        record = command.op.review_action(record, outcome=record.outcome, terms=terms)
        return navigate(flow_url(fighter, record, "review"))
    return _page(
        command,
        fighter,
        record.action,
        record=None if start else record,
        preview=record if start else None,
        allowance=record.allowance,
        stage="choose",
        form=form,
        medical_options=options(record, care) if care else None,
        model_choices=fighter_choices(record, patients, folds=folds),
        require_target_selection=deliberate,
        submit_label="Review" if choices else "",
        submit_variant="primary",
    )


def _choose_tactic_table(command, fighter, record, *, start_form=None, start=None):
    from n26.core.tactics import develop_tables, preview_develop

    tables = develop_tables(record)
    choices = [(row.value, row.label) for row in tables if not row.full]
    if not start and not command.submitted and len(choices) == 1:
        return navigate(flow_url(fighter, record, "review"))
    if start and (
        (not command.submitted and len(choices) == 1) or command.data.get("review")
    ):
        if not command.submitted:
            record.terms = {**record.terms, "table": choices[0][0]}
        return _review(
            command,
            fighter,
            record,
            correction=False,
            start_form=start_form,
            start=start,
        )
    selection = command.data.get("selection") if command.submitted else None
    if selection and not any(key == selection for key, _ in choices):
        preview_develop(record, {"table": selection})
    form = with_start_fields(
        ActionSelectionForm(
            command.data or None,
            choices=choices,
            initial={
                "selection": next((row.value for row in tables if row.checked), "")
            },
        ),
        start_form,
    )
    if command.submitted and form.is_valid():
        terms = {"table": form.cleaned_data["selection"]}
        if start:
            record = start(form.cleaned_data, terms=terms)
        record = command.op.review_action(record, outcome=record.outcome, terms=terms)
        return navigate(flow_url(fighter, record, "review"))
    return _page(
        command,
        fighter,
        record.action,
        record=None if start else record,
        preview=record if start else None,
        allowance=record.allowance,
        stage="choose",
        form=form,
        tactic_tables=tables,
        submit_label="Review" if choices else "",
        submit_variant="primary",
    )


def _choose_effects(
    command, fighter, record, configured, *, start_form=None, start=None
):
    from n26.core.effect_removal import assignments, discount, selection_choices
    from n26.core.fighter_choices import fighter_choices

    patients, choices = selection_choices(
        list(assignments(record, configured)), configured
    )
    reduction, source = discount(record, configured)
    previous = set(record.terms.get("effects", ()))
    selection = ",".join(row["key"] for row in choices if row["key"] in previous)
    form = with_start_fields(
        EffectSelectionForm(
            command.data or None,
            initial={"selection": selection},
        ),
        start_form,
    )
    if command.submitted and form.is_valid():
        terms = {"effects": form.cleaned_data["selection"].split(",")}
        if start:
            record = start(form.cleaned_data, terms=terms)
        record = command.op.review_action(record, outcome=record.outcome, terms=terms)
        return navigate(flow_url(fighter, record, "review"))
    return _page(
        command,
        fighter,
        record.action,
        record=None if record._state.adding else record,
        preview=record if record._state.adding else None,
        allowance=record.allowance,
        stage="choose",
        form=form,
        effect_selection={
            "patients": fighter_choices(record, patients),
            "choices": choices,
            "anotherModel": bool(configured.other_model_type_id),
            "discount": reduction,
            "discountSource": source,
            "guidance": configured.guidance,
            "unitPrice": configured.unit_price,
            "type": str(configured.slot_type),
        },
        submit_label="Review" if choices else "",
        submit_variant="primary",
    )


def _choose_augmentation(
    command, fighter, record, configured, *, correction, start_form=None, start=None
):
    from n26.core.augmentations import augmentation_options

    options = augmentation_options(record, configured)
    choices = [
        (
            f"{item.item_assignment_id}|{item.candidate_pick_id}",
            f"{item.item_name}: {item.candidate_tier}",
        )
        for item in options.candidates
    ]
    previous = record.terms
    initial = {
        "selection": f"{previous.get('item_assignment', '')}|{previous.get('intended_pick', '')}"
    }
    form = with_start_fields(
        ActionSelectionForm(command.data or None, choices=choices, initial=initial),
        start_form,
    )
    if command.submitted and form.is_valid():
        item, tier = form.cleaned_data["selection"].split("|")
        terms = {"item_assignment": item, "intended_pick": tier}
        try:
            with nullcontext(command.op) as op:
                if correction:
                    record = op.review_action_correction(record, terms=terms)
                else:
                    if start is not None:
                        record = start(form.cleaned_data, terms=terms)
                    else:
                        record = op.save_action_choices(
                            record, outcome=record.outcome, terms=terms
                        )
                    record = op.review_action(
                        record, outcome=record.outcome, terms=record.terms
                    )
            return navigate(flow_url(fighter, record, "review"))
        except Refusal as refusal:
            if command.submitted:
                raise
            form.add_error(None, str(refusal))
    return _page(
        command,
        fighter,
        record.action,
        record=None if record._state.adding else record,
        preview=record if record._state.adding else None,
        allowance=record.allowance,
        stage="correct" if correction else "choose",
        correction=correction,
        form=form,
        item_options=[
            {"item": item, "key": key, "checked": str(form["selection"].value()) == key}
            for item, (key, _) in zip(options.candidates, choices, strict=True)
        ],
        submit_label="Review" if choices else "",
        submit_variant="primary",
    )


def _dice_entry(dice, target, price, warning):
    from n26.core import medical_care

    submit = "Apply result"
    if len(price) == 1 and price[0]["resource"] == "credits":
        submit = f"Pay {price[0]['amount']}¢ and apply result"
    if warning:
        submit += " anyway"
    if target.get("roll_table"):
        plan = rolled_results.dice_prompts(target)
    elif "dice_prompts" in target:
        plan = target["dice_prompts"]
    elif target.get("care"):
        plan = medical_care.dice_prompts(target)
    else:
        treatment = target.get("treatment")
        threshold = target["threshold"]
        results = {}
        for n in range(1, 7) if treatment else range(2, 13):
            passed = n >= threshold if treatment else n <= threshold
            results[str(n)] = "Pass" if passed else "Fail"
        plan = {"results": results}
    return {"dice": dice, "submit": submit, **plan}


def _review(command, fighter, record, *, correction, start_form=None, start=None):
    from n26.core.post_cycle import PostCycleActionReview, action_review

    members = outcome_members(record.action)
    # Reuse the selected operation for the preview when it still belongs to
    # this action. Old drafts can refer to an outcome the author removed.
    selected = next((m for m in members if m.outcome_id == record.outcome_id), None)
    record = copy(record)
    if selected is not None:
        record.outcome = selected.outcome
    rolls_result = isinstance(record.outcome.operation, RollForResult)
    record_only = isinstance(record.outcome.operation, RecordAction)
    applies_changes = isinstance(record.outcome.operation, ApplyChanges)
    generates_tactic = isinstance(record.outcome.operation, GenerateGangTactic)
    other_tables = False
    changes_fittings = isinstance(record.outcome.operation, ChangeFittings)
    modifies_weapon = isinstance(
        record.outcome.operation, (ModifyWeaponProfile, ImproveWeapon)
    )
    checks_model = isinstance(record.outcome.operation, (ModelCheck, TreatModel))
    removes_effects = isinstance(record.outcome.operation, RemoveSelectedEffects)
    if (
        not command.submitted
        and not correction
        and (
            applies_changes
            or rolls_result
            or record_only
            or removes_effects
            or generates_tactic
            or checks_model
            or modifies_weapon
            or changes_fittings
        )
    ):
        try:
            target = None
            if generates_tactic:
                from n26.core.tactics import preview_develop

                target, other_tables = preview_develop(
                    record, record.terms, select_only=True
                )
                record.terms = {**record.terms, "table": target["table"]}
            record.review = preview_changes_review(
                record, target=target, actor=command.actor, members=members
            )
        except Refusal as refusal:
            if (
                removes_effects
                or checks_model
                or modifies_weapon
                or changes_fittings
                or (generates_tactic and isinstance(refusal, TacticTableUnavailable))
            ) and not record._state.adding:
                return navigate(flow_url(fighter, record, "choose"))
            return _refusal_page(
                command,
                fighter,
                record.action,
                refusal,
                record=None if record._state.adding else record,
            )
    if not command.submitted and not record.review:
        return navigate(
            flow_url(fighter, record, "correct" if correction else "outcome")
        )
    outcomes = eligible_outcomes(record.action, fighter, members=members)
    change_href = ""
    if applies_changes or record_only or rolls_result:
        if start is None and _has_outcome_choice(outcomes, record):
            change_href = flow_url(fighter, record, "outcome")
    elif (not generates_tactic or other_tables) and not (
        (removes_effects or checks_model or modifies_weapon) and start is not None
    ):
        change_href = flow_url(fighter, record, "correct" if correction else "choose")
    form = with_start_fields(ConfirmActionForm(command.data or None), start_form)
    reviewed = None
    review_record = record
    if command.submitted and form.is_valid():
        reviewed = _submitted_review(record, form.cleaned_data["review"])
        if rolls_result:
            reviewed["review"]["target"]["selected"] = {
                key: command.data.get("roll_" + key, "")
                for key in (
                    "modifiers",
                    "choice",
                    "participant",
                    "boon",
                    "override",
                    "status",
                )
            }
        review_record = copy(record)
        review_record.review = reviewed["review"]
    cycle_review = (
        action_review(
            review_record, additional_use=bool(selected and selected.additional_use)
        )
        if not correction and flags.post_cycle_enabled(command.actor)
        else PostCycleActionReview()
    )
    warning = cycle_review.warning
    if not command.submitted:
        form.initial["review"] = _review_token(record, warning=warning)
    if reviewed is not None:
        try:
            correction = reviewed["review"].get("correction") is True
            if (
                not correction
                and record.state == ActionRecord.State.STARTED
                and reviewed.get("post_cycle_warning", "") != warning
            ):
                raise ReviewChanged(
                    "The model’s post-cycle actions changed. Review this action again."
                )
            with nullcontext(command.op) as op:
                if correction:
                    op.correct_action(
                        record,
                        revision=reviewed["revision"],
                        review=reviewed["review"],
                        terms=reviewed["review"]["terms"],
                    )
                else:
                    revision = reviewed["revision"]
                    if start is not None:
                        if revision != record.revision:
                            raise Refusal(
                                "Review this action again before confirming it."
                            )
                        if generates_tactic:
                            record = start(
                                form.cleaned_data,
                                terms={"table": reviewed["review"]["terms"]["table"]},
                            )
                        elif modifies_weapon:
                            record = start(
                                form.cleaned_data,
                                terms={
                                    "profile": reviewed["review"]["terms"]["profile"]
                                },
                            )
                        elif checks_model:
                            record = start(
                                form.cleaned_data,
                                terms={
                                    "subject": reviewed["review"]["terms"]["subject"]
                                },
                            )
                        elif removes_effects:
                            record = start(
                                form.cleaned_data,
                                terms={
                                    "effects": reviewed["review"]["terms"]["effects"]
                                },
                            )
                        else:
                            record = start(form.cleaned_data)
                        revision = record.revision
                    elif (
                        generates_tactic and reviewed["review"]["terms"] != record.terms
                    ):
                        if revision != record.revision:
                            raise ReviewChanged("This action changed. Review it again.")
                        record = op.save_action_choices(
                            record,
                            outcome=record.outcome,
                            terms=reviewed["review"]["terms"],
                        )
                        revision = record.revision
                    op.complete_action(
                        record,
                        table_dice=command.data.get("table_dice", ""),
                        revision=revision,
                        review={**reviewed["review"], "cycle_warning": warning}
                        if warning
                        and (
                            removes_effects
                            or rolls_result
                            or record_only
                            or modifies_weapon
                            or changes_fittings
                            or checks_model
                            or generates_tactic
                            or (
                                applies_changes
                                and any(
                                    line["kind"] in {"credits", "trade_points"}
                                    for line in reviewed["review"]["target"]
                                )
                            )
                        )
                        else reviewed["review"],
                        outcome=record.outcome,
                    )
            return navigate(flow_url(fighter, record, "done"))
        except Refusal as refusal:
            if command.submitted:
                raise
            form.add_error(None, str(refusal))
    changes = record.review.get("target", []) if applies_changes else []
    credit_rewards = [change for change in changes if change["kind"] == "credits"]
    review_lines = [
        ReceiptLine(line["name"], f"{line['amount']:+}¢", "credits")
        for line in credit_rewards
    ]
    if changes_fittings:
        review_lines.extend(fitting_actions.receipt(record))
    if modifies_weapon:
        review_lines.extend(weapon_profile_actions.receipt_lines(record))
    review_lines.extend(_visit_receipt_lines(changes))
    if len(credit_rewards) > 1:
        total = sum(line["amount"] for line in credit_rewards)
        review_lines.append(
            ReceiptLine("Total to stash", f"{total:+}¢", "credit_total")
        )
    usage = (
        f"{cycle_review.count} of {cycle_review.limit} fighters have taken this action this cycle."
        if cycle_review.limit is not None
        else ""
    )
    if cycle_review.limit == 1:
        usage = f"Fighters this cycle: {cycle_review.count} of 1."
    target = review_record.review.get("target")
    dice = ""
    if rolls_result:
        dice = record.outcome.operation.dice.upper()
    elif generates_tactic and isinstance(target, dict):
        dice = target.get("dice_label", "")
    elif checks_model and isinstance(target, dict) and not target.get("automatic"):
        dice = "D6" if target.get("treatment") else "2D6"
    price = review_record.review.get("price", [])
    if correction:
        submit_label = "Save correction"
    elif record.terms.get("plan") == "decline":
        submit_label = "Confirm death anyway" if warning else "Confirm death"
    elif dice:
        submit_label = (
            f"Pay {price[0]['amount']}¢ and roll {dice}"
            if len(price) == 1 and price[0]["resource"] == "credits"
            else f"Roll {dice}"
        )
        if warning:
            submit_label += " anyway"
    elif warning:
        submit_label = "Record as an exception" if credit_rewards else "Continue anyway"
    elif record_only:
        submit_label = f"Record {record.action}"
    else:
        submit_label = "Collect boon" if rolls_result else "Confirm"
    return _page(
        command,
        fighter,
        record.action,
        record=None if record._state.adding else record,
        preview=record if record._state.adding else None,
        allowance=record.allowance,
        stage="review",
        correction=correction,
        available_outcomes=outcomes,
        form=form,
        prices=(),
        payment_tallies=() if correction else _review_payments(record),
        outcome_description=_description(record.outcome),
        dice_entry=_dice_entry(dice, target, price, warning)
        if dice
        and not correction
        and record.terms.get("plan") != "decline"
        and (rolls_result or checks_model or generates_tactic)
        else None,
        review_choice=_review_choice(record),
        show_outcome=not rolls_result
        and not record_only
        and not checks_model
        and not changes_fittings
        and not modifies_weapon
        and not generates_tactic
        and not record._state.adding
        and not isinstance(record.outcome.operation, ResolveAdvancement),
        post_cycle_warning=warning,
        post_cycle_usage=" ".join((usage, *cycle_review.limit_details)),
        receipt=review_lines,
        change_preview=[
            change for change in changes if change["kind"] != "trade_points"
        ],
        retained_payment=bool(record.payment_id),
        retained_roll=bool(
            getattr(
                getattr(record, "advancement_selection", None), "roll_event_id", None
            )
        ),
        change_href=change_href,
        submit_label=submit_label,
        submit_variant="danger" if record.terms.get("plan") == "decline" else "success",
    )


def _undo(command, fighter, record):
    from n26.core.advancements import advancement_undo_snapshot
    from n26.core.allowances import allowance_hold_reason

    record_only = undoable_record_only_receipt(record)
    counter = counter_award_receipt(record)
    credit_action = credit_only_receipt(record)
    visit = visit_only_receipt(record)
    weapon = weapon_profile_actions.receipt(record)
    treatment = treatment_receipt(record)
    subject = (
        record.recorded_name
        if record_only or counter or credit_action or treatment or weapon
        else "contribution"
        if visit
        else "advancement"
    )
    label = f"Undo {subject}"
    form = ConfirmActionForm(command.data if command.submitted else None)
    if command.submitted and form.is_valid():
        try:
            expected = signing.loads(form.cleaned_data["review"], salt=UNDO_SALT)
        except signing.BadSignature:
            raise Refusal(f"Review this {subject} again before undoing it.") from None
        if expected.get("record") != str(record.pk):
            raise Refusal(f"That confirmation belongs to another {subject}.")
        with nullcontext(command.op) as op:
            op.undo_action(record, expected=expected)
        command.notice(
            "success",
            f"{subject} undone. {expected['before'] - expected['after']} {expected['name']} removed."
            if counter
            else f"{subject} undone."
            if record_only or credit_action or visit or treatment or weapon
            else "Advancement undone. Its earned use is waiting again.",
        )
        home = record_home(fighter, record, command.actor)
        if (
            record_only or counter or credit_action or visit or treatment or weapon
        ) and home != reverse("n26-edit-fighter", args=[fighter.pk]):
            home += "?actions=recorded"
        return navigate(home)
    try:
        expected = (
            record_only_undo_snapshot(record)
            if record_only
            else counter_undo_snapshot(record)
            if counter
            else credit_undo_snapshot(record)
            if credit_action
            else visit_undo_snapshot(record)
            if visit
            else weapon_profile_actions.undo_snapshot(record)
            if weapon
            else treatment_undo_snapshot(record)
            if treatment
            else advancement_undo_snapshot(record)
        )
    except Refusal as refusal:
        return _refusal_page(command, fighter, record.action, refusal, record=record)
    form.initial["review"] = signing.dumps(expected, salt=UNDO_SALT, compress=True)
    if counter or record_only:
        facts = {
            "undo_label": label,
            "undo_detail": "History will show this action as undone.",
        }
        if counter:
            if expected["holds"]:
                facts["undo_detail"] = " ".join(expected["holds"])
            facts["change_preview"] = [
                {
                    "kind": "counter",
                    "name": expected["name"],
                    "before": expected["before"],
                    "after": expected["after"],
                }
            ]
    elif visit:
        facts = {
            "undo_label": label,
            "undo_detail": "This removes the model’s contribution from the open visit.",
            "receipt": [
                ReceiptLine(
                    "Trading Post visit", f"−{expected['amount']} TP", "trade_points"
                )
            ],
        }
    elif weapon:
        target = record.review["target"]
        facts = {
            "undo_label": label,
            "undo_detail": f"Remove this action’s changes from {target['weapon']} ({target['profile']}).",
        }
        if target.get("wholeWeapon"):
            paid = sum(line["amount"] for line in record.review.get("price", []))
            facts["receipt"] = [
                ReceiptLine("Weapon value", f"−{target['rating_gain']}¢", "credits"),
                ReceiptLine("Return to gang stash", f"{paid}¢", "credits"),
            ]
    elif treatment:
        target = record.review["target"]
        facts = {
            "undo_label": label,
            "undo_detail": f"Restore the selected injuries to {target['patient_name']} and refund {expected['amount']}¢ to the stash.",
            "receipt": [
                ReceiptLine("Restore injury", line["label"], "")
                for line in target["effects"]
            ],
        }
    elif credit_action:
        facts = {
            "undo_label": label,
            "undo_detail": "History will show this result as undone.",
            "receipt": [
                ReceiptLine("Credits from stash", f"−{expected['credits']}¢", "credits")
            ],
        }
    else:
        allowance = (
            ActionAllowance.objects.with_progression_value()
            .select_related("rank_table__counter")
            .get(pk=record.allowance_id)
        )
        facts = _applied_facts(record)
        facts["hold_reason"] = allowance_hold_reason(allowance)
        facts["keeps_stashed_weapons"] = record.ledger_events.filter(
            kind=LedgerEvent.Kind.MOVED, note="Promotion"
        ).exists()
    return _page(
        command,
        fighter,
        record.action,
        record=record,
        stage="undo",
        form=form,
        submit_label=label,
        submit_variant="danger",
        **facts,
    )


def _role_hold(command, fighter, action, *, record=None):
    if command.submitted:
        raise Refusal(POST_CYCLE_HOLD)
    return _held_page(command, fighter, action, POST_CYCLE_HOLD, record=record)


def _held_page(command, fighter, action, reason, *, record=None):
    return _page(
        command,
        fighter,
        action,
        record=record,
        stage="on-hold",
        form=EmptyActionForm(),
        hold_reason=reason,
        submit_label="",
    )

import json
from uuid import UUID

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ValidationError
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from n26 import flags
from n26.core import cycle_decisions, post_cycle
from n26.core.action_participants import participants
from n26.core.action_stages import draft_step, flow_url
from n26.core.card import build_gang_card, build_modifier_index, carriers
from n26.core.cycle_context import CycleContext
from n26.core.fields import to_ulid
from n26.core.models import ActionRecord, Campaign, Gang, Miniature
from n26.core.models.cycle import CycleIncomeReceipt
from n26.core.operations import Refusal, operation
from n26.library.models import Action


def _income_receipt(receipt):
    return {
        "collector": str(receipt.actor or ""),
        "income": {"amount": receipt.amount, "sources": receipt.sources},
    }


def _recorded_participation(record):
    people = participants(record)
    other = people.selected
    used = (
        other
        and other.usage == "restricted"
        and record.state == ActionRecord.State.COMPLETED
        and not record.allowance_id
        and record.action.timing == Action.Timing.POST_CYCLE
    )
    details = []
    if people.actor.usage == "additional":
        details.append("Additional action")
    elif people.actor.usage == "earned":
        details.append("Earned action")
    if other and other.name:
        if used:
            details.append(f"Uses {other.name}’s action")
        else:
            details.append(f"Selected {other.name}")
    if previous := people.previous:
        details.append(f"{previous.source}: {previous.name}")
    return {
        "fighterId": people.actor.fighter_id,
        "name": people.actor.name,
        "action": people.action_name,
        "selectedName": other.name if other else "",
        "usesActionOf": other.fighter_id if other and used else "",
        "participation": details,
    }


def _recorded_by(record, owner_id):
    event = record.completed_event or record.started_event
    if event and event.actor_id and event.actor_id != owner_id:
        return str(event.actor)
    return ""


def _recorded_outcome(record):
    if record.completed_event_id and (tactic := record.review.get("generated_tactic")):
        return f"Generated {tactic['name']}"
    if record.completed_event_id and (rolled := record.review.get("rolled_result")):
        return rolled["title"]
    target = record.review.get("target")
    if (
        record.completed_event_id
        and isinstance(target, dict)
        and target.get("record_only")
    ):
        return target["outcome_name"]
    result = record.review.get("model_result")
    if isinstance(target, dict) and target.get("care") and result:
        outcome = result["injury"] or (
            "Died" if result["status"] == "dead" else "In Recovery"
        )
        return outcome

    if (
        record.completed_event_id
        and isinstance(target, dict)
        and isinstance(result, dict)
    ):
        verdict = "Passed" if result.get("passed") else "Failed"
        if "delta" in result:
            amount = f"{result['delta']:+d} {target['counter']}"
            return f"{verdict} ({amount})" if "passed" in result else amount
        if "passed" in result:
            return f"{verdict} the {target['stat']} check"
    if (
        record.completed_event_id
        and isinstance(target, dict)
        and target.get("treatment")
        and result
    ):
        return "In Recovery" if result["success"] else "Treatment had no effect"
    if record.completed_event_id and isinstance(target, dict) and target.get("effects"):
        effects = ", ".join(row["label"] for row in target["effects"])
        price = sum(
            line["amount"]
            for line in record.review["price"]
            if line["resource"] == "credits"
        )
        removed = f"Removed {effects}"
        return f"{removed} ({price}¢ paid)" if price else removed
    if record.completed_event_id and isinstance(target, list):
        credits = sum(line["amount"] for line in target if line["kind"] == "credits")
        results = []
        if credits:
            results.append(f"{credits:+}¢ to stash")
        points = sum(
            line["amount"] for line in target if line["kind"] == "trade_points"
        )
        if points:
            results.append(f"+{points} TP to visit")
        if results:
            return ", ".join(results)
    return record.recorded_outcome


@never_cache
@require_http_methods(["GET", "POST"])
def sequence(request, pk, gang_pk, cycle_pk):
    actor = request.user
    if not actor.is_authenticated:
        if request.method == "POST":
            return JsonResponse(
                {"error": "Sign in again to save this change."}, status=401
            )
        return redirect_to_login(request.get_full_path())
    if not flags.post_cycle_enabled(actor):
        raise Http404
    try:
        pk, gang_pk, cycle_pk = map(to_ulid, (pk, gang_pk, cycle_pk))
    except ValueError:
        raise Http404 from None
    campaign = get_object_or_404(Campaign, pk=pk, archived=False)
    gang = get_object_or_404(Gang, pk=gang_pk, archived=False)
    entry = post_cycle.ending_for(campaign, cycle_pk)
    if not entry:
        raise Http404
    cycle = post_cycle.ended_cycle(entry)

    def check_access():
        if not post_cycle.can_open(actor, campaign, gang, entry):
            raise Http404

    check_access()
    if request.method == "POST":
        try:
            with operation(
                gang, actor=actor, cycle_context=CycleContext.from_cycle(cycle)
            ) as op:
                gang.refresh_from_db()
                campaign.refresh_from_db()
                check_access()
                if request.POST.get("command") == "decide":
                    key = UUID(request.POST["key"])
                    decision = cycle_decisions.submit(
                        op,
                        cycle,
                        key=key,
                        recover=request.GET.get("recover") == "1",
                        mode=request.POST["mode"],
                        revision=request.POST["revision"],
                        faces=json.loads(request.POST.get("faces", "[]")),
                        target=request.POST.get("target", ""),
                    )
                    if isinstance(decision, cycle_decisions.RejectedDecision):
                        return JsonResponse(
                            {
                                "terminal": True,
                                "key": str(key),
                                "error": decision.message,
                            },
                            status=422,
                        )
                    return JsonResponse(
                        {
                            "resolved": True,
                            "key": str(decision.request_key),
                            "message": f"{decision.definition['name']} resolved.",
                        }
                    )
                if request.POST.get("command") == "income":
                    receipt = post_cycle.collect(op, cycle, request.POST.get("quote"))
                    return JsonResponse(
                        {
                            "href": request.path,
                            "receipt": _income_receipt(receipt),
                            "message": f"Collected {receipt.amount}¢ in cycle income.",
                        }
                    )
                if request.POST.get("command") != "start":
                    raise Http404
                fighter = get_object_or_404(
                    Miniature,
                    pk=request.POST.get("fighter"),
                    membership__gang=gang,
                    membership__archived=False,
                )
                action = get_object_or_404(
                    Action,
                    pk=request.POST.get("action"),
                    timing=Action.Timing.POST_CYCLE,
                )
                key = UUID(request.POST["key"])
                record = op.start_action(fighter, action, key, select_single=True)
                # Replayed requests for closed actions still need the historical route.
                step = (
                    draft_step(record)
                    if record.state == ActionRecord.State.STARTED
                    else "resume"
                )
                return JsonResponse({"href": flow_url(fighter, record, step)})
        except Refusal as exc:
            return JsonResponse({"error": exc.public_message}, status=422)
        except ValueError, KeyError, ValidationError:
            return JsonResponse(
                {"error": "Reload the sequence and try again."}, status=400
            )
    receipt = (
        CycleIncomeReceipt.objects.filter(cycle=cycle, gang=gang)
        .select_related("actor")
        .first()
    )
    card = build_gang_card(gang)
    index = build_modifier_index(carriers(card, *card.members.values()))
    collected = _income_receipt(receipt) if receipt else None
    quote = (
        collected["income"]
        if collected
        else post_cycle.income(gang, card=card, index=index)
    )
    records = list(
        ActionRecord.objects.filter(gang=gang, cycle=cycle)
        .exclude(state=ActionRecord.State.CANCELLED)
        .select_related(
            "action",
            "fighter__membership__profile",
            "outcome",
            "completed_event__actor",
            "started_event__actor",
        )
        .order_by("-modified", "-pk")
    )
    drafts = list(
        post_cycle.drafts_for(gang).select_related(
            "cycle", "fighter__membership__profile", "action"
        )
    )
    checks = cycle_decisions.sequence(gang, cycle, actor, card)
    fighters = (
        []
        if checks["pending"]
        else post_cycle.fighter_rows(gang, card, index, cycle, drafts)
    )
    joined = campaign.memberships.get(gang=gang, left__isnull=True).created
    history = []
    for past in post_cycle.endings(campaign).filter(occurred_at__gte=joined):
        saved = post_cycle.ended_cycle(past)
        if not saved.archived:
            history.append(
                {
                    "name": post_cycle.ended_name(past),
                    "href": reverse("n26-post-cycle", args=[pk, gang_pk, saved.pk]),
                }
            )
    props = {
        "history": history,
        "phase": entry.receipt.get(
            "previous_phase" if entry.kind == "advanced" else "current_phase", {}
        ).get("name", ""),
        "gang": gang.name,
        "gangHref": reverse("n26-gang", args=[gang.pk]),
        "campaign": campaign.name,
        "campaignHref": reverse("n26-campaign", args=[campaign.pk]),
        "cycle": entry.receipt.get(
            "previous_cycle" if entry.kind == "advanced" else "current_cycle"
        )
        or cycle.name,
        "arbitrator": actor.pk == campaign.owner_id,
        "fighters": fighters,
        "checks": checks,
        "decisionRecoveryKey": f"post-cycle:{actor.pk}:{gang.pk}:{cycle.pk}",
        "otherDrafts": [
            {
                "id": str(draft.pk),
                "fighterId": str(draft.fighter_id),
                **post_cycle.fighter_label(draft.fighter),
                "action": str(draft.action),
                "href": flow_url(draft.fighter, draft, "resume"),
                "state": "Started outside this cycle",
            }
            for draft in drafts
            if draft.cycle_id != cycle.pk
            and (
                actor.pk == gang.owner_id
                or (draft.cycle_id and draft.cycle.campaign_id == campaign.pk)
            )
        ],
        "records": [
            {
                "id": str(r.pk),
                **post_cycle.fighter_label(r.fighter),
                **_recorded_participation(r),
                "state": r.get_state_display(),
                "outcome": _recorded_outcome(r),
                "actor": _recorded_by(r, gang.owner_id),
                "href": flow_url(
                    r.fighter,
                    r,
                    "resume" if r.state == ActionRecord.State.STARTED else "done",
                )
                if not r.fighter.membership.archived
                and r.state
                in (ActionRecord.State.STARTED, ActionRecord.State.COMPLETED)
                else "",
                "status": r.state,
            }
            for r in records
        ],
        "paid": bool(receipt),
        "collector": collected["collector"] if collected else "",
        "unlimited": gang.credits_unlimited,
        "quote": post_cycle.quote_token(cycle, gang, quote),
        "income": quote,
        "csrf": get_token(request),
    }
    if (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    ):
        return JsonResponse({"props": props})
    return render(request, "n26/post_cycle.html", {"gang": gang, "props": props})

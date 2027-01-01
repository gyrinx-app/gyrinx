"""Keep report reminders until the player resolves them in the ended cycle."""

import json
from uuid import uuid4

from django.core.signing import Signer

from n26 import flags
from n26.core import secondment
from n26.core.models import CampaignMembership, LedgerEvent
from n26.core.models.cycle import CampaignCycle, CampaignSchedule
from n26.core.models.post_battle import DeferredGangAction as Obligation
from n26.core.operations import Refusal
from n26.core.status import Status


def _cycle(report, receipt, original):
    if report.battle_id and report.battle.cycle_id:
        return str(report.battle.cycle_id)
    if original:
        return str(original.cycle_id or "")
    day = report.battle.date if report.battle_id else report.date
    campaign = (
        report.battle.campaign_id
        if report.battle_id
        else receipt["agreement"].get("campaign")
    )
    if not campaign:
        campaign = (
            CampaignMembership.objects.filter(gang=report.gang, left=None)
            .values_list("campaign_id", flat=True)
            .first()
        )
    if not campaign:
        return ""
    cycle = (
        CampaignCycle.objects.filter(
            campaign_id=campaign, archived=False, starts_on__lte=day, ends_on__gte=day
        )
        .values_list("pk", flat=True)
        .first()
    )
    if not cycle:
        cycle = (
            CampaignSchedule.objects.filter(campaign_id=campaign)
            .values_list("current_cycle_id", flat=True)
            .first()
        )
    return str(cycle or "")


def preview(report, plan, previous):
    entries = plan.action_receipt["results"]
    relevant = [
        entry
        for entry in entries
        if entry.get("reminder") or previous.get(entry["id"], {}).get("reminder")
    ]
    if not relevant:
        return
    existing = {
        str(row.occurrence): row for row in Obligation.objects.filter(report=report)
    }
    for entry in relevant:
        original = existing.get(entry["id"])
        cycle = _cycle(report, plan.action_receipt, original)
        if original and original.state == Obligation.State.RESOLVED:
            if not entry.get("reminder") or cycle != str(original.cycle_id):
                plan.errors.append(
                    f"{entry['name']} has already been resolved. Keep the original battle result and cycle."
                )
            entry["deferred"] = {"state": "resolved", "cycle": cycle}
            entry["summary"] = "Already resolved in the post-cycle sequence."
        else:
            state = "pending" if entry.get("reminder") else "cancelled"
            entry["deferred"] = {"state": state, "cycle": cycle}
            if state != "pending" or cycle:
                continue
            entry["summary"] = (
                "No campaign cycle. Resolve this manually before post-cycle actions."
            )
        for item in plan.gang_actions["items"]:
            if item["id"] == entry["id"]:
                item["summary"] = entry["summary"]


def sync(op, plan):
    """Run under the same gang lock as report application or correction."""
    for entry in plan.action_receipt.get("results", ()):
        due = entry.get("deferred")
        if not due or due["state"] == "resolved":
            continue
        revision = op.post_battle_revision
        Obligation.objects.update_or_create(
            report=revision.report,
            occurrence=entry["id"],
            defaults={
                "origin": revision,
                "cycle_id": due["cycle"] or None,
                "source_id": entry["source_id"],
                "action_id": entry["action_id"],
                "definition": entry["definition"],
                "state": due["state"],
            },
        )


def _rows(gang, cycle):
    return Obligation.objects.filter(report__gang=gang, cycle=cycle).exclude(
        state=Obligation.State.CANCELLED
    )


def pending(gang, cycle):
    return _rows(gang, cycle).filter(state=Obligation.State.PENDING).exists()


def restricted_fighters(gang, cycle):
    """A resolved injury can bar the affected fighter for the ended cycle."""
    return set(
        _rows(gang, cycle)
        .filter(
            state=Obligation.State.RESOLVED,
            result__status__in=[Status.RECOVERY, Status.DEAD],
        )
        .values_list("result__target", flat=True)
    )


def _revision(row, pool, context):
    payload = [row.pk, row.cycle_id, row.origin_id, row.definition, pool, context]
    return "report-" + Signer(salt="n26.report-obligation").signature(
        json.dumps(payload, sort_keys=True, default=str)
    )


def _battle(row):
    report = row.report
    if report.battle_id:
        return f"{report.battle.scenario} · {report.battle.date}"
    return " · ".join(filter(None, [report.reference, str(report.date)]))


def sequence(gang, cycle, card, *, enabled, actor):
    waiting, done = [], []
    pool = None
    rows = _rows(gang, cycle).select_related("report__battle").order_by("created", "pk")
    for row in rows:
        name = row.definition["name"]
        battle = _battle(row)
        if row.state == Obligation.State.RESOLVED:
            done.append(
                {
                    "name": name,
                    "fighter": row.result["fighter"] or battle,
                    "faces": [],
                    "result": row.result["summary"],
                    "credits": row.result["credits"],
                }
            )
            continue
        if not enabled:
            continue
        service = secondment.applies(row.definition)
        if service and pool is None:
            pool = secondment.candidates(gang, card)
        targets = pool if service else None
        context = (
            secondment.ruling(row, rows, arbitrator=actor.pk == cycle.campaign.owner_id)
            if service
            else {}
        )
        waiting.append(
            {
                "key": str(uuid4()),
                "name": name,
                "fighter": battle,
                "revision": _revision(row, targets, context),
                "dice": "",
                "optional": False,
                "deferred": {**secondment.display(targets), **context}
                if service
                else {"kind": "reminder"},
            }
        )
    return waiting, done


def decide(op, cycle, *, key, revision, mode, faces, target):
    submitted = dict(revision=revision, mode=mode, faces=faces, target=target)
    previous = Obligation.objects.filter(request_key=key).first()
    if previous:
        if (
            previous.actor_id != op.actor.pk
            or previous.cycle_id != cycle.pk
            or previous.report.gang_id != op.gang.pk
            or previous.result["submitted"] != submitted
        ):
            raise Refusal("That request was already used for a different decision.")
        return previous
    if not flags.enabled(flags.GANG_ACTIONS, op.gang.owner):
        raise Refusal("Gang actions are unavailable.")
    pool = None
    rows = _rows(op.gang, cycle).order_by("created", "pk")
    for row in rows:
        if row.state != Obligation.State.PENDING:
            continue
        service = secondment.applies(row.definition)
        if service and pool is None:
            pool = secondment.candidates(op.gang)
        context = (
            secondment.ruling(
                row, rows, arbitrator=op.actor.pk == cycle.campaign.owner_id
            )
            if service
            else {}
        )
        if _revision(row, pool if service else None, context) == revision:
            break
    else:
        raise Refusal(
            "This check has changed or was already resolved. Reload the sequence."
        )
    name = row.definition["name"]
    if service:
        fighter, result = secondment.resolve(
            op, pool, mode, faces, target, name, context
        )
    else:
        if mode != "done" or faces != [] or target:
            raise Refusal("Confirm the action after resolving it on the tabletop.")
        fighter = None
        result = {"summary": "Resolved on the tabletop", "credits": 0, "fighter": ""}
    op.event(
        fighter,
        LedgerEvent.Kind.CYCLE_CHECK,
        note=f"{name} · {result['summary']}"[:255],
    )
    row.result = {**result, "submitted": submitted}
    row.state = Obligation.State.RESOLVED
    row.actor = op.actor
    row.request_key = key
    row.batch = op.batch
    row.save(
        update_fields=["state", "result", "actor", "request_key", "batch", "modified"]
    )
    return row

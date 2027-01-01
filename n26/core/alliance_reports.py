"""Resolve dated Alliance grants separately from the generic report evaluator.

The agreement freezes the Actions accepted at formation. A report pins each
possible source, its members and the time bounds, including archived sources.
A date alone cannot order a battle and a change of alliance on the same day.
"""

from collections import defaultdict
from dataclasses import asdict
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from n26.core import gang_actions
from n26.core.models import AllianceAgreement, AllianceInjury, Miniature
from n26.core.models.crew import CrewMember
from n26.core.operations import Refusal
from n26.core.status import Status
from n26.library.gang_action_content import definition, with_definitions
from n26.library.models import Action, AllianceRule


def action_terms(pick):
    """Include proposed Action versions in the player's signed quote."""
    keys = pick.modifiers.filter(
        archived=False,
        staged=False,
        targets_gang__isnull=False,
        adds_assignable__action__subject=Action.Subject.GANG,
    ).values("adds_assignable__action_id")
    actions = Action.objects.filter(pk__in=keys, archived=False, staged=False).order_by(
        "pk"
    )
    try:
        return [definition(action) for action in with_definitions(actions)]
    except ValidationError as exc:
        raise Refusal(exc.messages[0]) from exc


def accepted(gang, source, snapshot):
    """A linked rule cannot confer authority. Keep actual grants only."""
    if not snapshot["actions"]:
        return []
    grants = {
        grant.action_id: grant.definition
        for grant in gang_actions.grants(gang)
        if grant.source_id == str(source.pk)
    }
    return [terms for terms in snapshot["actions"] if grants.get(terms["id"]) == terms]


def _moment(instant):
    return timezone.localtime(instant).isoformat() if instant else ""


def _departure_history(agreement_ids):
    # Reports record only losses here. Direct commands record every D6 result.
    # Carry the date across a changed election, but start a new departure
    # when a correction replaces a non-departing injury.
    corrections = {}
    departed = {}
    undone = set()
    corrected = set()
    rows = (
        AllianceInjury.objects.filter(agreement_id__in=agreement_ids)
        .filter(Q(occurrence__isnull=False) | Q(command__payload__face=6))
        .order_by("created", "pk")
        .values_list(
            "fighter_id",
            "successor_id",
            "created",
            "batch",
            "reversed_by",
            "fighter__status",
        )
    )
    for fighter, successor, created, batch, reversal, status in rows:
        key = str(fighter)
        when = corrections.pop((key, batch), _moment(created))
        if reversal:
            corrections[key, reversal] = when
            corrected.add((key, _moment(created)))
            if successor:
                undone.add(str(successor))
        elif status == Status.LEFT:
            departed[key] = when
    return departed, undone, corrected


def bind(gang, terms, *, battle):
    """Swap current agreement grants for dated copies, even on late reports."""
    if terms is None:
        return
    agreements = AllianceAgreement.objects.filter(source__gang=gang)
    agreements = list(
        agreements.select_related("source", "membership").order_by("created", "pk")
    )
    if not agreements:
        return
    by_source = {str(agreement.source_id): agreement for agreement in agreements}
    live = defaultdict(list)
    other: list[dict] = []
    for row in terms["items"]:
        if row["source_id"] in by_source:
            live[row["source_id"]].append(row)
        else:
            other.append(row)
    starting = set()
    if battle:
        starting = set(
            CrewMember.objects.filter(
                crew__battle=battle,
                crew__gang=gang,
                role=CrewMember.Role.STARTING,
            ).values_list("miniature_id", flat=True)
        )
    delegates = defaultdict(list)
    departed, undone, _ = _departure_history([agreement.pk for agreement in agreements])
    members = (
        Miniature.objects.filter(
            membership__caused_by_id__in=list(by_source),
            membership__gang=gang,
        )
        .select_related("membership")
        .order_by("created", "pk")
    )
    for member in members:
        if not member.membership:
            continue
        source_id = str(member.membership.caused_by_id)
        # A shared recruitment role alone cannot identify which agreement
        # supplied a participant after a second formation.
        key = str(member.pk)
        terms["roles"].pop(key, None)
        if key in undone:
            continue
        delegates[source_id].append(
            {
                "id": key,
                "name": member.name,
                "joined": _moment(member.created),
                # Closing the agreement can archive an already departed member.
                "left": departed.get(key) or _moment(member.membership.archived_at),
                "starting": member.pk in starting,
            }
        )
    history = []
    for source_id, agreement in by_source.items():
        if battle and agreement.membership.campaign_id != battle.campaign_id:
            continue
        snapshot = agreement.snapshot
        rows = (
            live[source_id]
            if "actions" not in snapshot
            else [
                {
                    "id": str(uuid4()),
                    **asdict(
                        gang_actions.Grant(source_id, definition["id"], definition)
                    ),
                }
                for definition in snapshot["actions"]
                if definition["timing"]
                in (Action.Timing.WRAP_UP, Action.Timing.REWARDS)
            ]
        )
        if not terms.get("attendanceOnly"):
            other.extend(rows)
        history.append(
            {
                "id": str(agreement.pk),
                "source": source_id,
                "campaign": str(agreement.membership.campaign_id),
                "name": snapshot["ally"]["name"],
                "wrap_up": [
                    {"title": rule["title"], "summary": rule["summary"]}
                    for side in ("benefits", "drawbacks")
                    for rule in snapshot["ally"].get(side, [])
                    if rule.get("manualTiming") == AllianceRule.Timing.WRAP_UP
                ],
                "role": snapshot["role"],
                "from": _moment(agreement.created),
                "until": _moment(agreement.source.archived_at),
                "members": delegates[source_id],
            }
        )
    terms["history"] = history
    terms["items"] = sorted(
        other,
        key=lambda row: (
            row["definition"]["timing"] == Action.Timing.WRAP_UP,
            row["source_id"],
            row["action_id"],
        ),
    )


def _candidate(start, end, day, instant):
    if start[:10] > day or (end and end[:10] < day):
        return False
    if instant and (start > instant or (end and end <= instant)):
        return False
    return True


def _battle_day_and_recorded_cutoff(report):
    day = str(report.battle.date if report.battle_id else report.date)
    recorded = _moment(report.battle.created if report.battle_id else None)
    return day, recorded if recorded[:10] == day else ""


def validate_results(report, plan, miniatures, facts):
    """Check new delegate writes even when attendance or gang Actions are off."""
    changed = {
        model.id
        for model in plan.models
        if model.is_delegate
        and (
            model.id in plan._status_writes
            or any(effect.id not in plan._retained for effect in model.effects)
            or model.xp_change
            or model.equipment_changed
            or model.note_appends
            or any(change.delta for change in model.counters)
        )
    }
    if not changed:
        return
    day, instant = _battle_day_and_recorded_cutoff(report)
    members = {
        str(key): fighter for key, fighter in miniatures.items() if str(key) in changed
    }
    sources = AllianceAgreement.objects.filter(
        source__gang=report.gang,
        source_id__in={fighter.membership.caused_by_id for fighter in members.values()},
    )
    if report.battle_id:
        sources = sources.filter(membership__campaign_id=report.battle.campaign_id)
    eligible = {
        source_id
        for source_id, start, end in sources.values_list(
            "source_id", "created", "source__archived_at"
        )
        if _candidate(_moment(start), _moment(end), day, instant)
    }
    selected = plan.action_receipt.get("agreement", {})
    confirmed = {row["id"] for row in selected.get("members", [])}
    facts.append(["delegate-results", day, instant, sorted(changed)])
    for key, fighter in members.items():
        if (
            fighter.membership.caused_by_id not in eligible
            or fighter.created > report.created
            or not _candidate(
                _moment(fighter.created),
                _moment(fighter.membership.archived_at),
                day,
                instant,
            )
            or (report.gang_action_terms is not None and key not in confirmed)
        ):
            plan.errors.append(
                f"{fighter.name} was not in the delegation for this battle. Check the date and the fighter’s results."
            )


def former_members(report, current_ids, payload, submitted, previous, errors):
    """Carry attendance across retirement without writing to an archived card."""
    historical = {
        member["id"]
        for agreement in (report.gang_action_terms or {}).get("history", [])
        for member in agreement["members"]
    } - current_ids
    if not historical:
        return set()
    posted = payload.get("gang_actions")
    if not isinstance(posted, dict):
        posted = payload["gang_actions"] = {}
    for key in historical:
        before = previous.get(key, {})
        model = submitted.get(key, before)
        if any(
            model.get(field) and model.get(field) != before.get(field)
            for field in ("status", "effects", "xp", "counters", "note")
        ):
            errors.append(
                "A delegate has left since this draft. Check their recorded results before continuing."
            )
        if "participated" in model:
            posted.setdefault(f"member-{key}", "yes" if model["participated"] else "")
    return historical


def _archived_at_dissolution(left, end):
    return bool(end) and left >= end


def _battle_members(source, current, day, instant):
    # Open drafts retain the battle-day roster. Recheck a departure when a
    # fighter has left since the draft or a recorded loss may have been undone.
    departed, undone, corrected = {}, set(), set()
    if any(m["left"] or m["id"] not in current for m in source["members"]):
        departed, undone, corrected = _departure_history([source["id"]])
    for member in source["members"]:
        key = member["id"]
        if key in undone:
            continue
        recorded = member["left"]
        left = departed.get(key, "" if (key, recorded) in corrected else recorded)
        if _archived_at_dissolution(left, source["until"]):
            left = ""
        if _candidate(member["joined"], left, day, instant):
            yield member


def select(report, plan, fields, payload):
    """Return the eligible roles and sources, preserving historical attendance."""
    terms = report.gang_action_terms
    history = terms.get("history")
    if not history:
        return {}, {}, terms["roles"], set(), set()
    day, recorded = _battle_day_and_recorded_cutoff(report)

    # A linked battle can move beyond the day the draft captured an open
    # agreement. Keep its frozen terms but respect a subsequent dissolution.
    if day > _moment(report.created)[:10]:
        open_ids = [row["id"] for row in history if not row["until"]]
        ended = {
            str(key): _moment(end)
            for key, end in AllianceAgreement.objects.filter(
                pk__in=open_ids,
                source__gang=report.gang,
                source__archived_at__isnull=False,
            ).values_list("pk", "source__archived_at")
        }
        history = [
            {**row, "until": ended[row["id"]]} if row["id"] in ended else row
            for row in history
        ]

    def in_battle_window(when):
        return when[:10] == day and (not recorded or when <= recorded)

    candidates = [
        row
        for row in history
        if _candidate(row["from"], row["until"], day, recorded)
        or in_battle_window(row["until"])
    ]
    blocked = {row["source"] for row in history}
    roles = dict(terms["roles"])

    def check_participation(members):
        eligible = {member["id"] for member in members}
        for model in plan.models:
            if model.is_delegate and model.participated and model.id not in eligible:
                plan.errors.append(
                    f"The Alliance or delegation has changed. Check {model.name}’s participation in this battle."
                )

    if not candidates:
        check_participation([])
        return {}, {}, roles, blocked, set()
    ambiguous = len(candidates) > 1 or any(
        in_battle_window(row["from"]) or in_battle_window(row["until"])
        for row in candidates
    )
    posted = payload.get("gang_actions")
    if not isinstance(posted, dict):
        posted = {}
    selected = posted.get("agreement", "") if ambiguous else candidates[0]["id"]
    source = next((row for row in candidates if row["id"] == selected), None)
    if not source and selected != "none":
        selected = ""
        plan.errors.append("Choose the Alliance that was active at the battle.")
    fields["agreement"] = selected
    options = []
    if ambiguous:
        for row in candidates:
            label = f"{row['name']} · formed {row['from'][:16].replace('T', ' ')}"
            if row["until"]:
                label += f" · ended {row['until'][:16].replace('T', ' ')}"
            options.append({"value": row["id"], "label": label})
        options.append({"value": "none", "label": "No Alliance"})
    display = {
        "options": options,
        "name": source["name"] if source else "",
        "wrapUp": source.get("wrap_up", []) if source else [],
        "members": [],
    }
    receipt = {"id": selected, "name": display["name"], "day": day, "members": []}
    participants = set()
    if source:
        blocked.remove(source["source"])
        receipt["source"] = source["source"]
        receipt["campaign"] = source.get("campaign")
        current = {model.id: model for model in plan.models}
        for member in _battle_members(source, current, day, recorded):
            key = member["id"]
            roles[key] = [source["role"]]
            if key not in current:
                field = f"member-{key}"
                attended = (
                    posted.get(field, "yes" if member["starting"] else "") == "yes"
                )
                fields[field] = "yes" if attended else ""
                display["members"].append({"value": key, "label": member["name"]})
                if attended:
                    participants.add(key)
            else:
                attended = current[key].participated
            receipt["members"].append(
                {"id": key, "name": member["name"], "participated": attended}
            )
    if selected:
        check_participation(receipt["members"])
    return display, receipt, roles, blocked, participants

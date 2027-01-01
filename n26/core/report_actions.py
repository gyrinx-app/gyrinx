"""Gang Actions and tabletop rolls in a post-battle report.

Only opening a report reads grants. A draft stores editable answers, never the
amount due, trigger, source or eligible targets. The report operation rechecks
the proposal and records only differences from the last revision.
"""

import json
import secrets
from collections import defaultdict
from dataclasses import asdict, replace
from uuid import UUID, uuid4

from django.core import signing

from n26 import flags
from n26.core import deferred_actions, gang_actions
from n26.core.hire_policy import recruitment_roles
from n26.core.models import Battle, Miniature
from n26.core.operations import Refusal
from n26.core.status import Status
from n26.library.models import Action, GangActionOptions


def capture(gang, *, actor, battle, date):
    # The first editor may be the arbitrator. Rollout follows the gang.
    enabled = flags.enabled(flags.GANG_ACTIONS, gang.owner)
    if not enabled and not flags.enabled(flags.ALLIANCES, gang.owner):
        return None
    grants = gang_actions.grants(gang) if enabled else ()
    items = [
        {"id": str(uuid4()), **asdict(grant)}
        for timing in (Action.Timing.REWARDS, Action.Timing.WRAP_UP)
        for grant in grants
        if grant.definition["timing"] == timing
    ]
    roles = defaultdict(list)
    if items:
        for pk, role in recruitment_roles(gang).values_list(
            "miniature_id", "pickable_id"
        ):
            roles[str(pk)].append(str(role))
    from n26.core import alliance_reports

    terms = {"items": items, "roles": dict(roles)}
    if not enabled:
        terms["attendanceOnly"] = True
    alliance_reports.bind(gang, terms, battle=battle)
    if not enabled and not terms.get("history"):
        return None
    return terms


def _battle_result(report):
    if report.battle_id:
        battle = report.battle
        if battle.result == Battle.Result.DRAW:
            return "draw"
        if battle.result == Battle.Result.WINNERS:
            return (
                "won" if battle.winners.filter(pk=report.gang_id).exists() else "lost"
            )
    return ""


def _fields(terms, payload):
    fields = {
        "result": "unknown",
        "enemy": "",
        "other-rule": "",
        "other-note": "",
        "other-count": "1",
        "other-sides": "6",
        "other-mode": "",
        "other-proof": "",
        **{f"other-{i}": "" for i in range(1, 7)},
    }
    for item in terms["items"]:
        for suffix in ("mode", "proof", "1", "2", "target", "draw"):
            fields[f"{item['id']}-{suffix}"] = ""
    posted = payload.get("gang_actions")
    if isinstance(posted, dict):
        for key in fields:
            if isinstance(posted.get(key), str):
                fields[key] = posted[key]
    return fields


def _proof(report, key, *values):
    return signing.Signer(salt="n26.report-roll").signature(
        json.dumps([str(report.pk), key, *values])
    )


def _number(raw, low, high):
    if raw.isascii() and raw.isdecimal() and len(raw) <= 3 and low <= int(raw) <= high:
        return int(raw)
    raise Refusal(f"Enter a whole number from {low} to {high}.")


def _dice(fields):
    return _number(fields["other-count"], 1, 6), _number(fields["other-sides"], 2, 100)


def generate(report, plan, intent):
    """Generate under the same keyed command and lock as other draft changes."""
    command, _, key = intent.partition(":")
    fields = plan.gang_actions.get("fields", {}).copy()
    if not fields or plan.gang_actions.get("attendanceOnly"):
        raise Refusal("This report does not support rolls.")
    if key == "other" and command == "report-roll":
        count, sides = _dice(fields)
        faces = [secrets.randbelow(sides) + 1 for _ in range(count)]
    else:
        item = next(
            (row for row in plan.gang_actions["items"] if row["id"] == key), None
        )
        if not item or not item["active"]:
            raise Refusal("Check which actions apply to this battle.")
        if command == "report-draw" and item["targets"]:
            pool = [option["value"] for option in item["targets"]]
            target = secrets.choice(pool)
            fields[f"{key}-target"] = target
            fields[f"{key}-draw"] = _proof(report, key, pool, target)
            return fields
        if command != "report-roll" or not item["count"]:
            raise Refusal("This action does not use those dice.")
        terms = next(
            entry for entry in report.gang_action_terms["items"] if entry["id"] == key
        )
        sides = item["sides"]
        faces = list(gang_actions.roll_faces(terms["definition"]))
    fields[f"{key}-mode"] = "roll"
    fields[f"{key}-proof"] = _proof(report, key, sides, faces)
    for i, face in enumerate(faces, start=1):
        fields[f"{key}-{i}"] = str(face)
    return fields


def _faces(report, fields, key, count, sides):
    mode = fields[f"{key}-mode"]
    if mode not in ("roll", "record"):
        raise Refusal("Roll in Gyrinx or record your roll.")
    faces = [_number(fields[f"{key}-{i}"], 1, sides) for i in range(1, count + 1)]
    if mode == "roll" and not secrets.compare_digest(
        fields[f"{key}-proof"].encode(), _proof(report, key, sides, faces).encode()
    ):
        raise Refusal("The dice changed. Roll again or record your roll.")
    return faces


def _roll_text(method, faces):
    label = "Gyrinx" if method == "roll" else "Recorded"
    return f"{label} · " + " + ".join(str(face) for face in faces)


def _other(report, fields):
    name = fields["other-rule"].strip()
    note = fields["other-note"].strip()
    mode = fields["other-mode"]
    if not (name or mode or note):
        return None
    if len(name) > 120:
        raise Refusal("Keep the rule name to 120 characters or fewer.")
    if len(note) > 1000:
        raise Refusal("Keep the note to 1,000 characters or fewer.")
    parts = []
    faces = []
    sides = 0
    if mode:
        count, sides = _dice(fields)
        faces = _faces(report, fields, "other", count, sides)
        parts.append(f"{count}D{sides} · {_roll_text(mode, faces)}")
    if note:
        parts.append(note)
    if not parts:
        raise Refusal("Record a roll or add a note.")
    return {
        "id": "other",
        "name": name or "Other roll or result",
        "summary": " · ".join(parts),
        "method": mode,
        "faces": faces,
        "sides": sides,
        "note": note,
    }


def _resolve(report, fields, item, definition, gross):
    key = item["id"]
    mode = fields[f"{key}-mode"]
    if mode == "skip":
        return gang_actions.resolve(definition, skip=True), "", ""
    target = ""
    drawn = ""
    if item["targets"]:
        pool = [option["value"] for option in item["targets"]]
        target = fields[f"{key}-target"]
        if target not in pool:
            raise Refusal("Draw a fighter or record the fighter you drew.")
        proof = fields[f"{key}-draw"]
        drawn = "record"
        if proof:
            if not secrets.compare_digest(
                proof.encode(), _proof(report, key, pool, target).encode()
            ):
                raise Refusal(
                    "The eligible fighters changed. Draw again or record your draw."
                )
            drawn = "draw"
    faces = []
    if item["count"]:
        faces = _faces(report, fields, key, item["count"], item["sides"])
    elif definition["optional"] and mode != "apply":
        raise Refusal("Choose whether to apply this action.")
    return gang_actions.resolve(definition, gross=gross, faces=faces), target, drawn


def _summary(result, method, target, drawn):
    parts = []
    if result.faces:
        parts.append(_roll_text(method, result.faces))
    if target:
        parts.append(
            ("Gyrinx drew " if drawn == "draw" else "Recorded draw · ") + target.name
        )
    if result.due:
        parts.append(f"−{-result.credits}¢ paid of {result.due}¢ due")
    elif result.credits:
        parts.append(f"+{result.credits}¢")
    elif result.status:
        parts.append(str(Status(result.status).label))
    elif result.reminder:
        parts.append("Reminder before post-cycle actions")
    else:
        parts.append(result.name)
    return " · ".join(parts)


def _targets(definition, models, roles):
    if definition["target"] != GangActionOptions.Target.PARTICIPANT:
        return []
    return [
        {"label": fighter.name, "value": key}
        for key, fighter in sorted(models.items())
        if not fighter.is_vehicle
        and not fighter.owned_by_id
        and gang_actions.eligible(
            definition,
            replace(fighter, status=fighter.final_status),
            participated=fighter.participated,
            roles=roles.get(key, ()),
        )
    ]


def _plan_grant(report, fields, row, active, targets, models, remaining):
    definition = row["definition"]
    key = row["id"]
    dice = definition["dice"]
    item = {
        "id": key,
        "name": definition["name"],
        "active": active,
        "optional": definition["optional"],
        "targets": targets,
        "count": 2 if dice.startswith("2") else int(bool(dice)),
        "sides": int(dice[-1]) if dice else 0,
        "summary": "Does not apply to this battle.",
        "error": "",
    }
    entry = {
        **row,
        "name": item["name"],
        "applies": active,
        "pool": [option["value"] for option in targets],
        "remaining": remaining,
        "credits": 0,
    }
    if active and definition["target"] == "participant" and not targets:
        item.update(active=False, summary="No eligible participants.")
    if item["active"]:
        item["summary"] = ""
        try:
            result, target, drawn = _resolve(
                report, fields, item, definition, remaining
            )
        except Refusal as error:
            item["error"] = error.public_message
        else:
            method = fields[f"{key}-mode"] if result.faces else ""
            entry.update(asdict(result))
            entry.update(
                name=item["name"],
                band=result.name,
                faces=list(result.faces),
                target=target,
                drawn=drawn,
                method=method,
            )
            item["summary"] = _summary(result, method, models.get(target), drawn)
    entry["summary"] = item["summary"]
    return item, entry


def _plan_status_changes(plan, models, old, prior_models, miniatures):
    """Only the net status changes are written, even when two draws swap fighters."""
    entries = plan.action_receipt["results"]
    targets = {entry["target"] for entry in entries if entry.get("status")}
    revisions = {str(pk): model.status_revision for pk, model in miniatures.items()}
    for entry in entries:
        prior = old.get(entry["id"], {})
        previous_target = prior.get("target") if prior.get("status") else None
        target = entry.get("target") if entry.get("status") else None
        if previous_target and previous_target != target:
            if previous_target not in models or (
                revisions[previous_target]
                != prior_models[previous_target]["status_revision_after"]
                or models[previous_target].status != prior["status"]
            ):
                plan.errors.append(
                    f"{entry['name']}: This fighter’s status has changed since the report."
                )
            elif (
                previous_target not in plan._status_writes
                and previous_target not in targets
            ):
                entry["restore"] = {
                    "id": previous_target,
                    "status": prior["status_before"],
                }
        if target:
            model = models[target]
            if (
                previous_target != target
                and target in prior_models
                and (
                    revisions[target]
                    != prior_models[target].get("status_revision_after")
                    or model.status != prior_models[target]["status_after"]
                )
            ):
                plan.errors.append(
                    f"{entry['name']}: This fighter’s status has changed since the report."
                )
            elif previous_target == target and target not in plan._status_writes:
                # A later battle may have changed the same fighter's status.
                model.final_status = model.status
            elif target in plan._status_writes or model.status != entry["status"]:
                entry["set_status"] = True


def plan_actions(report, payload, plan, previous, facts, miniatures):
    terms = report.gang_action_terms
    if terms is None:
        return
    fields = _fields(terms, payload)
    plan.inputs["gang_actions"] = fields
    models = {model.id: model for model in plan.models}
    from n26.core import alliance_reports

    historical, agreement, roles, blocked, extra = alliance_reports.select(
        report, plan, fields, payload
    )
    participants = sorted(
        extra | {key for key, model in models.items() if model.participated}
    )
    participating_roles = {role for key in participants for role in roles.get(key, ())}
    conditions = {
        row["definition"]["condition"]
        for row in terms["items"]
        if row["source_id"] not in blocked
    }
    linked = _battle_result(report)
    if linked:
        fields["result"] = linked
    if fields["result"] not in {"won", "lost", "draw", "unknown"}:
        plan.errors.append("Choose a battle result.")
    ask_enemy = "enemy_leader_out" in conditions
    if ask_enemy and fields["enemy"] not in {"yes", "no", "unknown"}:
        plan.errors.append("Record whether an enemy leader went Out of Action.")
    display: dict = {
        "fields": fields,
        "history": historical or None,
        "askResult": bool(conditions & {"won", "lost"}),
        "resultLocked": bool(linked),
        "askEnemy": ask_enemy,
        "items": [],
        "otherError": "",
        "otherSummary": "",
    }
    plan.gang_actions = display
    remaining = plan.credits_total
    receipt: dict = {
        "agreement": agreement,
        "result": fields["result"],
        "enemy": fields["enemy"] if ask_enemy else "",
        "participants": participants,
        "roles": roles,
        "gross": remaining,
        "results": [],
    }
    plan.action_receipt = receipt
    if terms.get("attendanceOnly"):
        display["attendanceOnly"] = True
        facts.append(["alliance-attendance", fields, receipt])
        return
    recorded = previous.receipt if previous else {}
    old = {
        row["id"]: row for row in recorded.get("gang_actions", {}).get("results", [])
    }
    prior_models = {model["id"]: model for model in recorded.get("models", [])}
    original_participants = recorded.get("gang_actions", {}).get("participants")
    # Every draw starts before any later action in this report took effect.
    # Explicit model changes are already projected ahead of the first draw.
    for prior in reversed(old.values()):
        target = prior.get("target")
        if (
            prior.get("status")
            and target in models
            and target not in plan._status_writes
        ):
            models[target].final_status = prior["status_before"]
    reuse_pool = participants == original_participants and not plan._status_writes
    for row in terms["items"]:
        prior = old.get(row["id"], {})
        hidden = row["source_id"] in blocked
        if hidden and not prior:
            continue
        previous_target = prior.get("target") if prior.get("status") else None
        definition = row["definition"]
        active = not hidden and gang_actions.applies(
            definition,
            result=fields["result"],
            participant_roles=participating_roles,
            enemy_leader_out=fields["enemy"] == "yes",
        )
        if (
            active
            and prior.get("target")
            and fields[f"{row['id']}-target"] == prior["target"]
            and reuse_pool
            and all(key in models for key in prior["pool"])
        ):
            # A credits correction does not redraw a fighter because a
            # different participant entered Recovery in a later battle.
            targets = [
                {"label": prior_models[key]["name"], "value": key}
                for key in prior["pool"]
            ]
        else:
            targets = _targets(definition, models, roles) if active else []
        item, entry = _plan_grant(
            report, fields, row, active, targets, models, remaining
        )
        if item["error"]:
            plan.errors.append(f"{item['name']}: {item['error']}")
        if hidden:
            entry.update(summary="", hidden=True)
        else:
            display["items"].append(item)
        target = entry.get("target") if entry.get("status") else None
        if previous_target != target:
            reuse_pool = False
        if target:
            model = models[target]
            entry["status_before"] = model.final_status
            model.final_status = entry["status"]
        entry["delta"] = entry["credits"] - prior.get("credits", 0)
        remaining -= max(0, -entry["credits"])
        plan.credits_total += entry["credits"]
        plan.credits_change += entry["delta"]
        if plan.credits_after is not None:
            plan.credits_after += entry["delta"]
        receipt["results"].append(entry)
    deferred_actions.preview(report, plan, old)
    try:
        other = _other(report, fields)
    except Refusal as error:
        display["otherError"] = error.public_message
        plan.errors.append(f"Other roll or result: {error.public_message}")
    else:
        if other:
            receipt["other"] = other
            display["otherSummary"] = other["summary"]
    _plan_status_changes(plan, models, old, prior_models, miniatures)
    facts.append(
        ["gang-actions", fields, receipt, plan.credit_lines, plan.credits_before]
    )


def apply_actions(op, plan):
    for entry in plan.action_receipt.get("results", []):
        op.post_battle_occurrence = UUID(entry["id"])
        if entry["delta"]:
            op.receive_credits(entry["delta"], entry["name"])
        if restore := entry.get("restore"):
            op.set_status(
                Miniature.objects.get(pk=restore["id"]),
                restore["status"],
                note=entry["name"],
            )
        if entry.get("set_status"):
            op.set_status(
                Miniature.objects.get(pk=entry["target"]),
                entry["status"],
                note=entry["name"],
            )
    op.post_battle_occurrence = None
    deferred_actions.sync(op, plan)


def receipt(actions, events):
    if not actions:
        return {}
    for entry in actions["results"]:
        entry["event_ids"] = [
            str(event.pk)
            for event in events
            if str(event.post_battle_occurrence) == entry["id"]
        ]
    return {"gang_actions": actions}


def summary(actions):
    if not actions:
        return []
    rows = []
    if agreement := actions.get("agreement"):
        name = agreement["name"] or (
            "No Alliance" if agreement["id"] == "none" else "Not confirmed"
        )
        rows.append(
            {
                "id": "agreement",
                "label": "Alliance at battle",
                "value": name,
            }
        )
        for member in agreement["members"]:
            if member["participated"]:
                rows.append(
                    {
                        "id": f"delegate-{member['id']}",
                        "label": "Delegate took part",
                        "value": member["name"],
                    }
                )
    if any(not row.get("hidden") for row in actions["results"]):
        rows.append(
            {
                "id": "result",
                "label": "Battle result",
                "value": actions["result"].capitalize(),
            }
        )
        if actions["enemy"]:
            rows.append(
                {
                    "id": "leader",
                    "label": "Enemy leader Out of Action",
                    "value": actions["enemy"].capitalize(),
                }
            )
        rows.append(
            {
                "id": "gross",
                "label": "Battle earnings",
                "value": f"+{actions['gross']}¢",
            }
        )
    results = list(actions["results"])
    if actions.get("other"):
        results.append(actions["other"])
    for entry in results:
        if entry["summary"]:
            rows.append(
                {"id": entry["id"], "label": entry["name"], "value": entry["summary"]}
            )
    return rows

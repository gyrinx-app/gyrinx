"""Apply each before-action grant once, in the ended cycle's operation."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from uuid import uuid4

from django.core import signing

from n26 import flags
from n26.core import deferred_actions, gang_actions
from n26.core.hire_policy import recruitment_roles
from n26.core.models import Assignment, LedgerEvent, Miniature
from n26.core.models.cycle import CycleDecision
from n26.core.operations import Refusal
from n26.core.status import Status
from n26.library.models import Action


@dataclass(frozen=True)
class Opportunity:
    grant: gang_actions.Grant
    fighter: Miniature
    revision: str

    def props(self):
        definition = self.grant.definition
        return {
            "name": definition["name"],
            "fighter": self.fighter.name,
            "key": str(uuid4()),
            "revision": self.revision,
            "dice": definition["dice"],
            "optional": definition["optional"],
        }


def opportunities(gang, cycle, *, card=None):
    from n26.core.alliance_cycle import accepted_grants
    from n26.core.post_cycle import ending_for

    grants = gang_actions.grants(
        gang, Action.Timing.BEFORE_POST_CYCLE_ACTIONS, card=card
    )
    grants = accepted_grants(gang, cycle, grants)
    if not grants:
        return
    end = ending_for(cycle.campaign, cycle.pk)
    if not end:
        return
    # Opening a previous sequence must not unlock a newly acquired benefit.
    current = {
        str(key)
        for key in Assignment.objects.filter(
            gang_root=gang,
            pk__in=[g.source_id for g in grants],
            archived=False,
            created__lte=end.occurred_at,
        ).values_list("pk", flat=True)
    }
    used = {
        tuple(map(str, row))
        for row in CycleDecision.objects.filter(gang=gang, cycle=cycle).values_list(
            "source_id", "action_id", "fighter_id"
        )
    }
    roles = defaultdict(list)
    for pk, role in recruitment_roles(gang).values_list("miniature_id", "pickable_id"):
        roles[pk].append(str(role))
    # A current Recovery must be uninterrupted since the cycle ended. A
    # fresh injury, even after a successful recovery, belongs to a later cycle.
    later_status_changes = LedgerEvent.objects.filter(
        gang=gang,
        kind=LedgerEvent.Kind.STATUS_SET,
        created__gt=end.occurred_at,
        miniature__isnull=False,
    ).values("miniature_id")
    fighters = (
        Miniature.objects.filter(
            membership__gang=gang,
            membership__archived=False,
            membership__created__lte=end.occurred_at,
            status=Status.RECOVERY,
        )
        .exclude(pk__in=later_status_changes)
        .order_by("name", "pk")
    )
    for grant in grants:
        if grant.source_id not in current:
            continue
        for fighter in fighters:
            key = (grant.source_id, grant.action_id, str(fighter.pk))
            if key in used or not gang_actions.eligible(
                grant.definition, fighter, roles=roles[fighter.pk]
            ):
                continue
            revision = signing.Signer(salt="n26.cycle-decision").sign_object(
                [
                    str(gang.pk),
                    str(cycle.pk),
                    key,
                    fighter.status_revision,
                    grant.definition,
                ],
                compress=True,
            )
            yield Opportunity(grant, fighter, revision)


def sequence(gang, cycle, actor, card):
    rows = list(
        CycleDecision.objects.filter(gang=gang, cycle=cycle).order_by("created", "pk")
    )
    enabled = flags.enabled(flags.GANG_ACTIONS, gang.owner)
    pending, done = deferred_actions.sequence(
        gang, cycle, card, enabled=enabled, actor=actor
    )
    if enabled:
        pending.extend(row.props() for row in opportunities(gang, cycle, card=card))
    return {
        "pending": pending,
        "resolved": done
        + [
            {
                "name": row.definition["name"],
                "fighter": row.result["fighter"],
                "result": row.result["name"],
                "faces": row.result["faces"],
                "credits": row.result["credits"],
            }
            for row in rows
        ],
    }


def require_complete(gang, cycle, actor, *, fighter):
    if (
        cycle
        and flags.enabled(flags.GANG_ACTIONS, gang.owner)
        and (
            deferred_actions.pending(gang, cycle)
            or next(opportunities(gang, cycle), None)
        )
    ):
        raise Refusal("Finish the gang’s checks before taking post-cycle actions.")
    if (
        cycle
        and fighter.status in {Status.RECOVERY, Status.DEAD}
        and (str(fighter.pk) in deferred_actions.restricted_fighters(gang, cycle))
    ):
        raise Refusal("This fighter’s injury prevents post-cycle actions this cycle.")


def decide(op, cycle, *, key, revision, mode, faces, target=""):
    from n26.core.post_cycle import can_use_ended_cycle

    if (
        not op.cycle_context
        or str(cycle.pk) != op.cycle_context.cycle_id
        or not can_use_ended_cycle(op.actor, op.gang, cycle)
    ):
        raise Refusal("Open this decision from the ended cycle.")
    if revision.startswith("report-"):
        return deferred_actions.decide(
            op, cycle, key=key, revision=revision, mode=mode, faces=faces, target=target
        )
    if target:
        raise Refusal("The target is already fixed for this decision.")
    previous = CycleDecision.objects.filter(gang=op.gang, request_key=key).first()
    if previous:
        if (
            previous.actor_id != op.actor.pk
            or previous.cycle_id != cycle.pk
            or previous.revision != revision
            or previous.result["mode"] != mode
            or previous.result["submitted"] != faces
        ):
            raise Refusal("That request was already used for a different decision.")
        return previous
    if not flags.enabled(flags.GANG_ACTIONS, op.gang.owner):
        raise Refusal("Gang actions are unavailable.")
    item = next(
        (row for row in opportunities(op.gang, cycle) if row.revision == revision), None
    )
    if not item:
        raise Refusal(
            "This check has changed or was already resolved. Reload the sequence."
        )
    definition = item.grant.definition
    if (
        mode not in {"roll", "record", "skip"}
        or not isinstance(faces, list)
        or (mode != "record" and faces)
    ):
        raise Refusal("Choose how to resolve this check.")
    result = gang_actions.resolve(
        definition,
        faces=gang_actions.roll_faces(definition) if mode == "roll" else faces,
        skip=mode == "skip",
    )
    if result.status:
        op.set_status(item.fighter, result.status, note=definition["name"])
    if result.credits:
        op.receive_credits(result.credits, definition["name"])
    rolled = " + ".join(map(str, result.faces))
    note = " · ".join(filter(None, (definition["name"], rolled, result.name)))
    op.event(item.fighter, LedgerEvent.Kind.CYCLE_CHECK, note=note)
    return CycleDecision.objects.create(
        gang=op.gang,
        cycle=cycle,
        actor=op.actor,
        source_id=item.grant.source_id,
        action_id=item.grant.action_id,
        fighter=item.fighter,
        request_key=key,
        revision=revision,
        definition=definition,
        batch=op.batch,
        result={
            **asdict(result),
            "mode": mode,
            "submitted": faces,
            "fighter": item.fighter.name,
        },
    )

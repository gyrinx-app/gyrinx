"""Campaign agreement commands. The paid slot pick is the live source."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from json import dumps

from django.core.exceptions import ValidationError
from django.core.signing import Signer
from django.db.models import Q
from django.urls import reverse

from n26 import flags
from n26.core import alliance_reports
from n26.core.card import build_gang_card, build_modifier_index, carriers
from n26.core.command_refusals import CommandRefusalKey
from n26.core.effects import compute_gang
from n26.core.formation_inputs import apply_formation, review_formation
from n26.core.group_hire import (
    GroupOffer,
    MemberChoice,
    exclusive_options,
    group_option_prefetch,
    hire_group,
    review_group,
)
from n26.core.group_hire import members as profiles_for
from n26.core.hire import build_hire_entry, preview_model_card
from n26.core.hire_display import entry_data
from n26.core.hire_workflow import UnavailableHire, resolve_sets
from n26.core.model_preview import model_preview_props
from n26.core.models import (
    Assignment,
    Campaign,
    CampaignMembership,
    GroupIntake,
    LedgerEvent,
    Miniature,
)
from n26.core.models.alliance import (
    AllianceAgreement,
    AllianceCommand,
    AlliancePermission,
)
from n26.core.models.ledger import Reason
from n26.core.operations import HireRole, Refusal, operation
from n26.core.status import Status
from n26.library.models import AllianceOffer, AllianceTerms, FighterGroupLine


class StaleAlliance(Refusal):
    """The agreement or its terms changed since review."""


class RejectedAlliance(StaleAlliance):
    def __init__(self, key, message):
        self.request_key = key
        super().__init__(message)


def _signature(*values):
    return Signer(salt="n26.agreement").signature(
        dumps(values, default=str, sort_keys=True)
    )


def _membership(gang):
    return (
        CampaignMembership.objects.filter(
            gang=gang, left=None, campaign__archived=False
        )
        .select_related("campaign")
        .first()
    )


def _active(gang):
    return (
        AllianceAgreement.objects.filter(source__gang=gang, source__archived=False)
        .select_related(
            "source__ledger_entry",
            "terms__pick",
            "terms__group",
            "membership__campaign",
            "offer__delegate_role",
            "offer__role_slot",
        )
        .first()
    )


def _barrier(membership):
    return (
        AllianceAgreement.objects.filter(
            membership__gang_id=membership.gang_id,
            membership__campaign_id=membership.campaign_id,
            ended__in=[
                AllianceAgreement.End.VOLUNTARY,
                AllianceAgreement.End.LOSS,
                AllianceAgreement.End.ASSET,
                AllianceAgreement.End.LEFT,
            ],
        )
        .exclude(permission__used_by__isnull=False)
        .order_by("-created", "-pk")
        .first()
    )


@dataclass(frozen=True)
class Option:
    anchor: Assignment
    offer: AllianceOffer
    terms: AllianceTerms
    strong: bool

    @property
    def key(self):
        return f"{self.offer.pk}-{self.terms.pk}"


def _options(gang, membership, *, settlement):
    """An offer must be on this gang's card through this campaign."""
    from n26.core.alliance_display import campaign_anchors, offered_allies

    if not membership or membership.campaign.status == Campaign.Status.POST_CAMPAIGN:
        return []
    if settlement:
        return []
    barrier = _barrier(membership)
    if (
        barrier
        and not AlliancePermission.objects.filter(
            previous=barrier, used_by=None
        ).exists()
    ):
        return []
    card = build_gang_card(gang, with_statlines=False)
    computed = compute_gang(card, build_modifier_index(carriers(card)))
    anchors = campaign_anchors(computed, membership)
    offers, members = offered_allies(gang, membership, anchors)
    if not offers:
        return []
    held = set(
        Assignment.objects.filter(
            gang=gang, archived=False, pickable__isnull=False
        ).values_list("pickable_id", flat=True)
    )
    candidates = members.select_related(
        "pickable__alliance_terms__group"
    ).prefetch_related(
        "pickable__alliance_terms__strong_with",
        "pickable__alliance_terms__strong_markers",
        "pickable__alliance_terms__rules",
    )
    by_list = {}
    for member in candidates:
        key = (
            member.picklist_id,
            member.pickable.slot_type_id,
            member.pickable.pack_id,
        )
        by_list.setdefault(key, []).append(member.pickable.alliance_terms)
    options = []
    for offer in offers:
        key = (offer.slot.picklist_id, offer.slot.slot_type_id, offer.pack_id)
        for terms in by_list.get(key, ()):
            strong = any(
                h.pk == gang.gang_type_id for h in terms.strong_with.all()
            ) or any(p.pk in held for p in terms.strong_markers.all())
            options.append(Option(anchors[offer.slot_id], offer, terms, strong))
    return options


def _rules(terms, side):
    return [
        {
            "title": rule.name,
            "summary": rule.summary,
            "timing": rule.get_timing_display() if rule.timing else "",
            "manualTiming": rule.timing if not rule.action_id else "",
        }
        for rule in terms.rules.all()
        if not rule.archived and not rule.staged and rule.side == side
    ]


def _details(option):
    return {
        "key": option.key,
        "name": option.terms.pick.name,
        "strong": option.strong,
        "tithe": option.terms.tithe,
        "benefits": _rules(option.terms, "benefit"),
        "drawbacks": _rules(option.terms, "drawback"),
    }


def _display_revision(gang, ally):
    # Questions and fighter previews refresh separately from the terms and
    # before/after totals already on screen. They must describe the same offer.
    return _signature(
        ally, None if gang.credits_unlimited else gang.credits, gang.rating
    )


def _display(gang, ally):
    return ally | {"displayRevision": _display_revision(gang, ally)}


def _delegations(gang, group_ids):
    groups = {key: [] for key in group_ids}
    lines = (
        FighterGroupLine.objects.filter(
            group_id__in=groups, archived=False, staged=False
        )
        .select_related("profile__profile_type", "profile__built_ins")
        .prefetch_related(group_option_prefetch(shown=False))
    )
    exclusive = exclusive_options(lines)
    for line in lines:
        entry = build_hire_entry(line.profile, with_cards=False, free=True)
        choices = entry_data(gang, entry, "gang", "")["groups"]
        for group in choices:
            for option in group["options"]:
                if keys := exclusive.get(option["key"]):
                    option["exclusivePickKeys"] = keys
        groups[line.group_id].extend(
            {
                "line": str(line.pk),
                "ordinal": n,
                "name": line.profile.name,
                "groups": choices,
            }
            for n in range(1, line.quantity + 1)
        )
    return groups


def _fighters(gang, terms):
    return (
        _delegations(gang, [terms.group_id])[terms.group_id] if terms.group_id else []
    )


def delegates(agreement):
    return (
        Miniature.objects.filter(
            membership__caused_by=agreement.source,
            membership__archived=False,
        )
        .exclude(status=Status.LEFT)
        .order_by("created", "pk")
    )


def _active_revision(agreement):
    return _signature(
        agreement.pk,
        agreement.modified,
        agreement.source_id,
        agreement.source.ledger_entry.list_price,
        list(delegates(agreement).values_list("pk", "status_revision")),
    )


def _agreement_revision(gang, agreement, *, consequences=()):
    return _signature(
        _active_revision(agreement),
        _display_revision(gang, agreement.snapshot["ally"]),
        consequences,
    )


def _can_recruit(agreement):
    return bool(
        agreement.snapshot["group"]
        and not GroupIntake.objects.filter(source=agreement.source).exists()
    )


def _retiring_assignments(agreement):
    """Follow the same parent and cause links as removal, including archived intermediates."""
    links = Assignment.objects.filter(gang_root_id=agreement.source.gang_root_id)
    dependants = defaultdict(set)
    for key, parent, cause in links.values_list("pk", "parent_id", "caused_by_id"):
        for anchor in (parent, cause):
            if anchor is not None:
                dependants[anchor].add(key)
    pending = list(dependants[agreement.source_id])
    retiring = set()
    while pending:
        key = pending.pop()
        if key not in retiring:
            retiring.add(key)
            pending.extend(dependants[key])
    return retiring


def _exit_consequences(agreement):
    from n26.core.status import INACTIVE

    # The hidden recruitment role goes with the delegates listed separately.
    selections = (
        Assignment.with_assignables(
            Assignment.objects.filter(
                Q(chosen_for__isnull=False) | Q(chosen_for_offer__isnull=False),
                pk__in=_retiring_assignments(agreement),
                archived=False,
            ).exclude(chosen_for_slot_id=agreement.offer.role_slot_id)
        )
        .select_related("miniature_root")
        .order_by("created", "pk")
    )
    consequences = [
        f"{row.miniature_root.name if row.miniature_root else 'Your gang'} loses {row.assignable}."
        for row in selections
    ]
    if agreement.appointment_id:
        consequences.append(
            f"Your gang keeps {agreement.appointment}. Its appointment ends."
        )
    if (awakening := agreement.snapshot.get("awakening")) and (
        Miniature.objects.filter(
            pk=awakening["fighter"],
            membership__gang_id=agreement.source.gang_root_id,
            membership__archived=False,
        )
        .exclude(status__in=INACTIVE)
        .exists()
    ):
        consequences.append(
            f"After breaking the alliance, pay {awakening['name']}’s current value or release them from the gang."
        )
    return consequences


def page(gang, actor):
    from n26.core.alliance_display import injury_links
    from n26.core.alliance_permission import may_grant
    from n26.core.alliance_settlement import pending

    if not actor.is_authenticated or actor.pk != gang.owner_id or gang.archived:
        raise Refusal("Only the gang owner can manage alliances.")
    available = flags.enabled(flags.ALLIANCES, actor)
    if current := _active(gang):
        ally = current.snapshot["ally"]
        people = list(delegates(current))
        injuries, history = injury_links(gang, current, people)
        recruit = available and _can_recruit(current)
        consequences = _exit_consequences(current)
        active = {
            "id": str(current.pk),
            "ally": ally["key"],
            "revision": _agreement_revision(gang, current, consequences=consequences),
            "canRecruit": recruit,
            "canBreak": True,
            "choices": current.snapshot["labels"],
            "members": [row["name"] for row in injuries],
            "injuries": injuries if available else [],
            "consequences": consequences,
        }
        if awakening := current.snapshot.get("awakening"):
            name = awakening["name"]
            active["choices"] = [
                *(label for label in current.snapshot["labels"] if label != name),
                f"{name} · Psychic Awakening · {awakening['power']}",
            ]
        return {
            "mode": "active",
            "canEdit": True,
            "notice": "",
            "allies": [_display(gang, ally)],
            "active": active,
            "history": history,
        }
    membership = _membership(gang)
    debt = pending(gang)
    options = _options(gang, membership, settlement=debt) if available else []
    delegations = _delegations(gang, [o.terms.group_id for o in options])
    allies = [
        _display(gang, _details(o) | {"fighters": delegations[o.terms.group_id]})
        for o in options
    ]
    notice = "There are no alliances available to this gang."
    history = []
    permission = ""
    if available and membership and (previous := _barrier(membership)):
        if (
            previous.ended == AllianceAgreement.End.LOSS
            and previous.membership_id == membership.pk
        ):
            _, history = injury_links(gang, previous)
        if not hasattr(previous, "permission"):
            notice = "Ask the arbitrator for permission to form another alliance."
            if may_grant(membership, actor):
                notice = "As arbitrator, you can allow one new alliance for this gang."
                permission = reverse("n26-alliance-permission", args=[gang.pk])
    if debt:
        return {
            "mode": "closed",
            "notice": f"Decide whether to keep {debt.snapshot['awakening']['name']} before forming another alliance.",
            "canEdit": False,
            "allies": [],
            "active": None,
            "history": history,
            "settlementHref": reverse("n26-alliance-settle", args=[gang.pk]),
        }
    return {
        "mode": "offer" if allies else "closed",
        "notice": "" if allies else notice,
        "canEdit": bool(allies),
        "allies": allies,
        "active": None,
        "history": history,
        "permissionHref": permission,
    }


def sheet(gang, actor, *, offer_slots=None):
    from n26.core.alliance_display import offered_allies
    from n26.core.alliance_permission import may_grant
    from n26.core.alliance_settlement import pending

    if not actor.is_authenticated or not flags.enabled(flags.ALLIANCES, actor):
        return None
    owner = actor.pk == gang.owner_id
    active = _active(gang)
    if active:
        ally = active.snapshot["ally"]
        return {
            "title": ally["name"],
            "description": f"Alliance · {ally['tithe']}¢",
            "href": reverse("n26-alliances", args=[gang.pk]) if owner else "",
            "action": "Manage alliance" if owner else "",
            "benefits": ally["benefits"],
            "drawbacks": ally["drawbacks"],
        }
    if owner and (debt := pending(gang)):
        return {
            "title": debt.snapshot["ally"]["name"],
            "description": f"Decide whether to keep {debt.snapshot['awakening']['name']}.",
            "href": reverse("n26-alliance-settle", args=[gang.pk]),
            "action": "Settle awakening",
            "historyHref": reverse("n26-alliances", args=[gang.pk])
            if debt.ended == AllianceAgreement.End.LOSS
            else "",
            "benefits": [],
            "drawbacks": [],
        }
    membership = _membership(gang)
    if not membership or membership.campaign.status == Campaign.Status.POST_CAMPAIGN:
        return None
    arbitrator = may_grant(membership, actor)
    if not owner and not arbitrator:
        return None
    if not owner and pending(gang):
        return None
    previous = _barrier(membership)
    history = bool(
        owner
        and previous
        and previous.ended == AllianceAgreement.End.LOSS
        and previous.membership_id == membership.pk
        and previous.injuries.filter(reversed_by=None, command__isnull=False).exists()
    )
    if previous and not hasattr(previous, "permission"):
        return {
            "title": previous.snapshot["ally"]["name"],
            "description": previous.get_ended_display(),
            "href": reverse(
                "n26-alliance-permission" if arbitrator else "n26-alliances",
                args=[gang.pk],
            ),
            "action": "Allow a new alliance" if arbitrator else "View alliance",
            "historyHref": reverse("n26-alliances", args=[gang.pk])
            if history and arbitrator
            else "",
            "benefits": [],
            "drawbacks": [],
        }
    if not owner:
        return None
    if offer_slots is None:
        available = bool(_options(gang, membership, settlement=None))
    else:
        _, candidates = offered_allies(gang, membership, offer_slots)
        available = candidates.exists()
    if available:
        return {
            "title": "Alliance",
            "description": "Choose an ally and review its terms.",
            "href": reverse("n26-alliances", args=[gang.pk]),
            "action": "Form an alliance",
            "benefits": [],
            "drawbacks": [],
            "historyHref": reverse("n26-alliances", args=[gang.pk]) if history else "",
        }
    return None


def _members(rows):
    if not isinstance(rows, list):
        raise Refusal("Review the delegation again.")
    result = []
    for row in rows:
        if (
            not isinstance(row, dict)
            or row.keys() != {"line", "ordinal", "options"}
            or not isinstance(row["line"], str)
            or type(row["ordinal"]) is not int
            or not isinstance(row["options"], list)
            or not all(isinstance(v, str) for v in row["options"])
        ):
            raise Refusal("Check each fighter’s equipment.")
        result.append(MemberChoice(row["line"], row["ordinal"], tuple(row["options"])))
    return tuple(result)


def _group(gang, actor, option, choices, *, lock=False):
    if not option.terms.group_id:
        if choices:
            raise Refusal("This alliance has no delegation.")
        return None
    offer = GroupOffer(
        option.terms.group,
        HireRole(option.offer.role_slot, option.offer.delegate_role),
        free=True,
        temporary=True,
        allow_staged=False,
    )
    try:
        return review_group(gang, actor, option.anchor, offer, choices, lock=lock)
    except UnavailableHire:
        raise Refusal(
            "This delegation has changed. Check each fighter’s equipment."
        ) from None


def _profiles(group, choices):
    if not group:
        return []
    result = []
    cached = {}
    profiles = profiles_for(group.lines)
    for member in choices:
        profile = profiles[member.line, member.ordinal]
        key = (profile.pk, member.options)
        if key not in cached:
            card = preview_model_card(
                profile, option=resolve_sets(profile, member.options), base=0
            )
            data = model_preview_props(card)
            data["rating"] = 0
            cached[key] = data
        result.append(cached[key])
    return result


@dataclass
class Quote:
    option: Option
    inputs: tuple
    formation: object
    revision: str
    combined: str
    group: object
    members: tuple
    snapshot: dict


def require_original_role(offer, snapshot):
    if (
        str(offer.delegate_role_id) != snapshot["role"]
        or str(offer.role_slot_id) != snapshot["slot"]
    ):
        raise Refusal(
            "The delegation’s role has changed. Ask the arbitrator to review it."
        )


def _quote(gang, actor, membership, active, ally, choices, rows, *, lock=False):
    if (
        not flags.enabled(flags.ALLIANCES, actor)
        or not actor.is_authenticated
        or actor.pk != gang.owner_id
        or gang.archived
    ):
        raise Refusal("This gang cannot form an alliance.")
    if not membership or membership.campaign.status == Campaign.Status.POST_CAMPAIGN:
        raise Refusal("Choose an alliance during a campaign.")
    members = _members(rows)
    if active:
        if (
            active.snapshot["ally"]["key"] != ally
            or not _can_recruit(active)
            or choices
        ):
            raise Refusal("This delegation is no longer available.")
        option = Option(
            active.source, active.offer, active.terms, active.snapshot["ally"]["strong"]
        )
        try:
            option.offer.check_role()
        except ValidationError:
            raise Refusal(
                "The delegation’s role has changed. Ask the arbitrator to review it."
            ) from None
        inputs = ()
        snapshot = active.snapshot
        formation = None
        revision = _agreement_revision(gang, active)
        if (
            str(option.terms.group_id) != snapshot["group"]
            or _fighters(gang, option.terms) != snapshot["ally"]["fighters"]
        ):
            raise Refusal(
                "The delegation has changed since the alliance was formed. Ask the arbitrator to review it."
            )
    else:
        from n26.core.alliance_settlement import pending

        available = _options(gang, membership, settlement=pending(gang))
        selected = next((row for row in available if row.key == ally), None)
        if selected is None:
            raise Refusal("This alliance is no longer available.")
        option = selected
        if lock:
            AllianceTerms.objects.select_for_update().get(pk=option.terms.pk)
            AllianceOffer.objects.select_for_update().get(pk=option.offer.pk)
            option.terms.refresh_from_db()
            option.offer.refresh_from_db()
        try:
            option.offer.check_role()
            option.terms.check_complete()
        except ValidationError:
            raise Refusal(
                "These terms are incomplete. Ask the campaign arbitrator to review them."
            ) from None
        inputs = option.terms.formation_inputs()
        formation = review_formation(
            gang, actor, option.terms.pick, inputs, choices, require_complete=lock
        )
        snapshot = {
            "actions": alliance_reports.action_terms(option.terms.pick),
            "version": 1,
            "ally": _details(option) | {"fighters": _fighters(gang, option.terms)},
            "group": str(option.terms.group_id or ""),
            "role": str(option.offer.delegate_role_id),
            "slot": str(option.offer.role_slot_id),
            "labels": [
                f"{copies} × {opt.label}" if copies > 1 else opt.label
                for q in formation.questions
                for opt in q.options
                if (copies := choices.get(q.key, []).count(opt.key))
            ],
        }
        for entry in option.terms.active_inputs():
            if entry.purpose == "awakening" and choices.get(str(entry.pk)):
                from n26.core.alliance_settlement import power_revision

                snapshot["powers"] = power_revision(entry)
        revision = _signature(
            membership.pk,
            _display_revision(gang, snapshot["ally"]),
            option.anchor.pk,
            option.offer.modified,
            option.terms.modified,
            formation.revision,
            snapshot,
            choices,
        )
    group = _group(gang, actor, option, members, lock=lock) if members else None
    if group:
        require_original_role(option.offer, snapshot)
    combined = _signature(revision, group.revision, rows) if group else ""
    return Quote(
        option, inputs, formation, revision, combined, group, members, snapshot
    )


def review(gang, actor, ally, choices, members):
    quote = _quote(
        gang, actor, _membership(gang), _active(gang), ally, choices, members
    )
    formation = quote.formation
    return {
        "questions": [asdict(q) for q in formation.questions] if formation else [],
        "displayRevision": _display_revision(gang, quote.snapshot["ally"]),
        "complete": not formation or formation.complete,
        "revision": quote.combined or quote.revision,
        "formationRevision": quote.revision,
        "profiles": _profiles(quote.group, quote.members),
    }


def _form(op, membership, quote, choices):
    option = quote.option
    pick = option.terms.pick
    op.forming_alliance = pick.pk
    source = op.assign(
        pick,
        gang=op.gang,
        caused_by=option.anchor,
        chosen_for=option.anchor,
        chosen_for_slot=option.offer.slot,
        paid=option.terms.tithe,
        reason=Reason.BOUGHT,
        kind=LedgerEvent.Kind.PURCHASED,
        note=f"Alliance with {pick}",
    )
    op.forming_alliance = None
    results = apply_formation(
        op, source, quote.inputs, choices, quote.formation.revision
    )
    appointment = None
    for entry in option.terms.active_inputs():
        selected = results.get(str(entry.pk))
        if entry.purpose == "appointment" and selected:
            appointment = selected[0]
        if entry.purpose == "awakening" and selected:
            from n26.core.alliance_settlement import awaken

            quote.snapshot["awakening"] = awaken(
                op, entry, selected[0], quote.snapshot["powers"]
            )
    previous = _barrier(membership)
    agreement = AllianceAgreement.objects.create(
        membership=membership,
        source=source,
        offer=option.offer,
        terms=option.terms,
        snapshot=quote.snapshot
        | {
            "actions": alliance_reports.accepted(op.gang, source, quote.snapshot),
            "selections": {k: [str(item.pk) for item in v] for k, v in results.items()},
        },
        appointment=appointment,
        ownership_revision=appointment.ownership_revision if appointment else None,
    )
    if previous:
        permission = AlliancePermission.objects.select_for_update().get(
            previous=previous, used_by=None
        )
        permission.used_by = agreement
        permission.save(update_fields=["used_by", "modified"])
    return agreement


def _intake(op, agreement, quote, key, payload):
    group = quote.group
    if not group:
        raise Refusal("Choose the delegation’s fighters first.")
    try:
        hires = hire_group(
            op,
            group.lines,
            quote.members,
            source=agreement.source,
            role=group.offer.role,
            free=True,
            temporary=True,
            review=group,
        )
    except UnavailableHire:
        raise Refusal("Check the delegation’s equipment before adding it.") from None
    return op.record_group_intake(agreement.source, group.offer, key, payload, hires)


def end(op, agreement, reason):
    if (
        agreement.ended
        or agreement.source.archived
        or agreement.source.gang_id != op.gang.pk
    ):
        raise Refusal("This alliance has already ended.")
    if reason == AllianceAgreement.End.VOLUNTARY:
        cost = agreement.source.ledger_entry.list_price
        if cost:
            op.transfer(
                None,
                cost,
                note=f"Break alliance with {agreement.snapshot['ally']['name']}",
            )
    agreement.ended = reason
    agreement.end_batch = op.batch
    agreement.save(update_fields=["ended", "end_batch", "modified"])
    op.retire_agreement(agreement)


def expire(campaign, actor, *, final_cycle_id=None):
    from n26.core import final_tithe
    from n26.core.models.alliance import AllianceFinalCycle

    for agreement in (
        AllianceAgreement.objects.filter(membership__campaign=campaign, ended="")
        .select_related("source__gang")
        .order_by("source__gang_id")
    ):
        with operation(agreement.source.gang, actor=actor) as op:
            if final_cycle_id:
                AllianceFinalCycle.objects.create(
                    agreement=agreement,
                    cycle_id=final_cycle_id,
                    tithe_fighters=final_tithe.capture(agreement),
                )
            end(op, agreement, AllianceAgreement.End.EXPIRED)


def _canonical_payload(payload):
    return dumps(payload, sort_keys=True)


def replay_or_execute_once(
    gang, actor, key, payload, write, *, recover, permission=False
):
    from n26.core.alliance_permission import may_grant

    with operation(None, actor=actor):
        membership = _membership(gang)
        if membership:
            Campaign.objects.select_for_update(no_key=True).get(
                pk=membership.campaign_id
            )
        gang.refresh_from_db(from_queryset=type(gang).objects.select_for_update())
        current = _membership(gang)
        if not flags.enabled(flags.ALLIANCES, actor):
            raise Refusal("Alliances are not available.")
        if permission:
            if gang.archived or current != membership or not may_grant(current, actor):
                raise Refusal(
                    "Only the current campaign arbitrator can allow a new alliance."
                )
            payload["campaign"] = str(current.campaign_id)
        elif gang.archived or not actor.is_authenticated or gang.owner_id != actor.pk:
            raise Refusal("Only the owner can manage this alliance.")

        canonical = _canonical_payload(payload)
        receipt = AllianceCommand.objects.filter(gang=gang, request_key=key).first()
        if receipt:
            if (
                receipt.actor_id != actor.pk
                or _canonical_payload(receipt.payload) != canonical
            ):
                raise Refusal("This request was already used for a different decision.")
            return receipt
        refusal = CommandRefusalKey(gang, actor, key, "alliance", canonical)
        message = refusal.previous_message()
        if message is not None:
            raise RejectedAlliance(key, message)
        if current != membership:
            raise StaleAlliance("This gang’s campaign has changed.")
        try:
            with operation(gang, actor=actor) as op:
                return write(op, current)
        except Refusal as exc:
            if not recover:
                raise
            message = exc.public_message
            refusal.retain(message)
    raise RejectedAlliance(key, message)


def submit(
    gang, actor, *, request_key, intent, ally, choices, members, revision, recover=False
):
    payload = {
        "intent": intent,
        "ally": ally,
        "choices": choices,
        "members": members,
        "revision": revision,
    }

    def write(op, current):
        if current is None:
            raise Refusal("This gang’s campaign has changed.")
        active = _active(gang)
        if intent == "break":
            if (
                not active
                or active.snapshot["ally"]["key"] != ally
                or revision
                != _agreement_revision(
                    gang, active, consequences=_exit_consequences(active)
                )
                or choices
                or members
            ):
                raise StaleAlliance("Review the current agreement before breaking it.")
            end(op, active, AllianceAgreement.End.VOLUNTARY)
            agreement = active
        else:
            if intent not in {"form", "form_and_hire", "hire"} or (
                intent == "hire"
            ) != bool(active):
                raise StaleAlliance("Check the gang’s current alliance first.")
            if intent == "form" and members:
                raise Refusal("Choose whether to recruit the delegation now.")
            quote = _quote(
                gang, actor, current, active, ally, choices, members, lock=True
            )
            expected = quote.revision if intent == "form" else quote.combined
            if not expected or expected != revision:
                raise StaleAlliance(
                    "The gang or the terms have changed. Review the alliance again."
                )
            agreement = active or _form(op, current, quote, choices)
            if intent != "form":
                _intake(op, agreement, quote, request_key, payload)
        return AllianceCommand.objects.create(
            gang=gang,
            actor=actor,
            agreement=agreement,
            request_key=request_key,
            payload=payload,
            batch=op.batch,
        )

    return replay_or_execute_once(
        gang, actor, request_key, payload, write, recover=recover
    )


def release_appointment(op, holding):
    for agreement in AllianceAgreement.objects.filter(
        appointment=holding,
        ownership_revision=holding.ownership_revision,
        membership_id=holding.holder_id,
        source__gang=op.gang,
        ended="",
    ).select_related("source"):
        end(op, agreement, AllianceAgreement.End.ASSET)


def require_ordinary_injury(fighter):
    if (
        fighter.membership_id
        and AllianceAgreement.objects.filter(
            source_id=fighter.membership.caused_by_id, ended=""
        ).exists()
    ):
        raise Refusal(
            "Record this fighter’s injury from the alliance or the battle report."
        )


def require_unmanaged_choice(anchor, slot, chosen=None):
    """The free choice route cannot create a paid pick or edit a binding."""
    from n26.core.alliance_display import managed_terms
    from n26.library.alliance_slot import lock_alliance_pick

    if chosen:
        lock_alliance_pick(chosen)

    if (
        (
            chosen
            and managed_terms(slot.picklist_id if slot else None)
            .filter(pick=chosen)
            .exists()
        )
        or (
            slot
            and AllianceOffer.objects.filter(
                slot=slot, staged=False, archived=False
            ).exists()
        )
        or (
            slot
            and isinstance(anchor, Assignment)
            and anchor.pickable_id
            and AllianceAgreement.objects.filter(
                source=anchor, ended="", terms__inputs__slot=slot
            ).exists()
        )
    ):
        raise Refusal("Manage this choice from the gang’s alliance.")


def protect_choices(gang, removed):
    if (
        removed
        and Assignment.objects.filter(gang_root=gang, pk__in=removed)
        .filter(Q(agreement__ended="") | Q(chosen_for__agreement__ended=""))
        .exists()
    ):
        raise Refusal("Manage this choice from the gang’s alliance.")

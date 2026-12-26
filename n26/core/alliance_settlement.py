"""Psychic Awakening belongs to the recipient until the owner settles the debt."""

import secrets

from django.db import transaction

from n26.core import alliances
from n26.core.models import Campaign, Miniature
from n26.core.models.alliance import AllianceAgreement, AllianceCommand
from n26.core.models.ledger import Reason
from n26.core.operations import Refusal, operation
from n26.core.status import INACTIVE, Status


def _powers(entry):
    return {str(power.pk): power for power in entry.awakening_powers()}


def power_revision(entry):
    return [(key, power.modified.isoformat()) for key, power in _powers(entry).items()]


def awaken(op, entry, fighter, expected):
    powers = _powers(entry)
    if [(key, power.modified.isoformat()) for key, power in powers.items()] != expected:
        raise alliances.StaleAlliance(
            "The available powers have changed. Review the alliance again."
        )
    # A paid awakening survives dissolution. The permanent membership owns
    # the grants, and the agreement records exactly which ones it provided.
    pool = list(powers)
    chosen = secrets.choice(pool)
    power = powers[chosen]
    role = op.assign(
        entry.subtype,
        miniature=fighter,
        caused_by=fighter.membership,
        paid=0,
        rating=0,
        reason=Reason.GRANTED,
        note="Psychic Awakening",
    )
    gift = op.assign(
        power,
        miniature=fighter,
        caused_by=role,
        paid=0,
        rating=0,
        reason=Reason.GRANTED,
        note=f"Psychic Awakening · drew {power}",
    )
    return {
        "name": fighter.name,
        "fighter": str(fighter.pk),
        "power": str(power),
        "draw": chosen,
        "face": pool.index(chosen) + 1,
        "pool": pool,
        "grants": [str(role.pk), str(gift.pk)],
    }


def _fighter(agreement):
    return (
        Miniature.objects.filter(
            pk=agreement.snapshot["awakening"]["fighter"],
            membership__gang_id=agreement.membership.gang_id,
            membership__archived=False,
        )
        .exclude(status__in=INACTIVE)
        .first()
    )


def pending(gang):
    for agreement in (
        AllianceAgreement.objects.filter(
            membership__gang=gang,
            snapshot__awakening__isnull=False,
            ended__in=[
                AllianceAgreement.End.VOLUNTARY,
                AllianceAgreement.End.LOSS,
                AllianceAgreement.End.ASSET,
                AllianceAgreement.End.LEFT,
            ],
        )
        .exclude(alliancecommand__payload__intent="settlement")
        .select_related("membership")
    ):
        if _fighter(agreement):
            return agreement
    return None


def confirms_release(op, fighter):
    """The owner’s settlement authorises only its recipient in this batch."""
    return AllianceCommand.objects.filter(
        gang=op.gang,
        actor=op.actor,
        batch=op.batch,
        payload__intent="settlement",
        payload__decision="release",
        agreement__snapshot__awakening__fighter=str(fighter.pk),
    ).exists()


def unpaid_grants(agreements):
    """A clone never inherits the original gang's obligation to pay."""
    grants = {
        agreement.pk: gift["grants"]
        for agreement in agreements
        if (gift := agreement.snapshot.get("awakening"))
    }
    if not grants:
        return set()
    paid = set(
        AllianceCommand.objects.filter(
            agreement_id__in=grants,
            payload__intent="settlement",
            payload__decision="pay",
        ).values_list("agreement_id", flat=True)
    )
    return {
        key
        for agreement, keys in grants.items()
        if agreement not in paid
        for key in keys
    }


def _review(gang, actor):
    if not actor.is_authenticated or actor.pk != gang.owner_id or gang.archived:
        raise Refusal("Only the gang owner can settle this alliance.")
    agreement = pending(gang)
    if not agreement:
        raise Refusal("There is no outstanding payment for this gang.")
    recipient = _fighter(agreement)
    value = recipient.rating
    credits = None if gang.credits_unlimited else gang.credits
    return (
        {
            "ally": agreement.snapshot["ally"]["name"],
            "name": recipient.name,
            "power": agreement.snapshot["awakening"]["power"],
            "value": value,
            "credits": credits,
            "canPay": credits is None or credits >= value,
            "revision": alliances._signature(
                agreement.pk,
                agreement.end_batch,
                recipient.pk,
                recipient.name,
                recipient.status_revision,
                value,
                credits,
            ),
        },
        agreement,
        recipient,
    )


def preview(gang, actor):
    return _review(gang, actor)[0]


@transaction.atomic
def settle(gang, actor, *, request_key, revision, decision):
    if decision not in ("pay", "release"):
        raise Refusal("Choose whether to pay or give up the fighter.")
    payload = {"intent": "settlement", "decision": decision, "revision": revision}
    membership = alliances._membership(gang)
    if membership:
        Campaign.objects.select_for_update(no_key=True).get(pk=membership.campaign_id)
    with operation(gang, actor=actor) as op:
        gang.refresh_from_db()
        if not actor.is_authenticated or actor.pk != gang.owner_id or gang.archived:
            raise Refusal("Only the gang owner can settle this alliance.")
        if existing := alliances._replay(gang, actor, request_key, payload):
            return existing
        facts, agreement, recipient = _review(gang, actor)
        if revision != facts["revision"] or alliances._membership(gang) != membership:
            raise alliances.StaleAlliance(
                "Review the fighter’s current value before deciding."
            )
        receipt = AllianceCommand.objects.create(
            agreement=agreement,
            gang=gang,
            actor=actor,
            request_key=request_key,
            batch=op.batch,
            payload=payload,
            result=facts,
        )
        if decision == "release":
            op.set_status(
                recipient, Status.LEFT, note="Released after Psychic Awakening"
            )
        elif facts["value"]:
            op.transfer(
                None, facts["value"], about=recipient, note="Keep the awakened fighter"
            )
        return receipt

"""Psychic Awakening belongs to the recipient until the owner settles the debt."""

import secrets

from n26.core import alliances
from n26.core.models import Miniature
from n26.core.models.alliance import AllianceAgreement, AllianceCommand
from n26.core.models.ledger import Reason
from n26.core.operations import Refusal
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


def _outstanding(gang):
    agreements = list(
        AllianceAgreement.objects.filter(
            membership__gang=gang,
            snapshot__awakening__isnull=False,
        )
        .exclude(ended="")
        .exclude(alliancecommand__payload__intent="settlement")
        .order_by("created", "pk")
    )
    recipients = {
        str(fighter.pk): fighter
        for fighter in Miniature.objects.filter(
            pk__in=[row.snapshot["awakening"]["fighter"] for row in agreements],
            membership__gang=gang,
            membership__archived=False,
        ).exclude(status__in=INACTIVE)
    }
    for row in agreements:
        if fighter := recipients.get(row.snapshot["awakening"]["fighter"]):
            return row, fighter
    return None, None


def pending(gang):
    return _outstanding(gang)[0]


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
    agreement, recipient = _outstanding(gang)
    if not agreement or not recipient:
        raise Refusal("There is no outstanding payment for this gang.")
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
    facts, agreement, _ = _review(gang, actor)
    return {**facts, "agreementId": str(agreement.pk)}


def recovery(gang, actor, request_key):
    receipt = AllianceCommand.objects.filter(
        gang=gang,
        gang__owner=actor,
        gang__archived=False,
        actor=actor,
        request_key=request_key,
        payload__intent="settlement",
    ).first()
    if receipt:
        return {
            **receipt.result,
            "agreementId": str(receipt.agreement_id),
            "recoveryOnly": True,
        }
    return None


def settle(gang, actor, *, request_key, revision, decision, recover=False):
    if decision not in ("pay", "release"):
        raise Refusal("Choose whether to pay or give up the fighter.")
    payload = {"intent": "settlement", "decision": decision, "revision": revision}

    def write(op, _membership):
        facts, agreement, recipient = _review(gang, actor)
        if revision != facts["revision"]:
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

    return alliances.replay_or_execute_once(
        gang, actor, request_key, payload, write, recover=recover
    )

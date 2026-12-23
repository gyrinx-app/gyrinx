"""Founding and cloning share a retry boundary because a new gang has no row to lock."""

import json
from dataclasses import dataclass, field
from hashlib import sha256

from django.db import transaction

from n26.core.models import CreationReceipt, Gang, Miniature
from n26.core.operations import FieldRefusal, Refusal, operation
from n26.creation_counts import record_fighter, record_founding


@dataclass
class Created:
    gang: Gang
    miniature: Miniature | None = None
    written: list[str] = field(default_factory=list)


class DifferentSubmission(Exception):
    """The submitted key already belongs to other inputs."""


class PreviousResultGone(Exception):
    """The creation committed but its result is no longer available to this player."""


def submit(*, actor, key, task, form, create):
    """Commit the command and its outcome together, including a refused attempt.

    The unique insert waits for a competing attempt to commit or roll back.
    Check the receipt before validating mutable choices, since the gang type,
    roster and available credits can all have changed after the first save.
    """
    # Bind the receipt to the actor and exact inputs without retaining typed
    # names, invalid values or a relationship that could block old deletes.
    posted = {name: form.data.getlist(name) for name in (*form.fields, "request_key")}
    fingerprint = sha256(
        json.dumps([actor.pk, task, posted], sort_keys=True).encode()
    ).hexdigest()
    with operation(None, actor=actor):
        receipt, first = CreationReceipt.objects.get_or_create(
            request_key=key,
            defaults={"fingerprint": fingerprint},
        )
        if not first:
            if receipt.fingerprint != fingerprint:
                raise DifferentSubmission
            if receipt.errors:
                return receipt, None, False
            gang = Gang.objects.filter(
                pk=receipt.gang_key, owner=actor, archived=False
            ).first()
            if gang is None:
                raise PreviousResultGone
            model = None
            if receipt.miniature_key:
                model = Miniature.objects.filter(
                    pk=receipt.miniature_key,
                    membership__gang=gang,
                    membership__archived=False,
                ).first()
                if model is None:
                    raise PreviousResultGone
            return receipt, Created(gang, model, receipt.written), False

        created = None
        if form.is_valid():
            try:
                # A refusal must also roll back a gang inserted before its
                # founding operation, while leaving the refusal itself intact.
                with transaction.atomic():
                    created = create()
            except FieldRefusal as refusal:
                form.add_error(refusal.field, refusal.public_message)
            except Refusal as refusal:
                form.add_error(None, refusal.public_message)
        if created is None:
            receipt.errors = dict(form.errors)
        else:
            receipt.gang_key = str(created.gang.pk)
            if created.miniature:
                receipt.miniature_key = str(created.miniature.pk)
            receipt.written = created.written
        receipt.save()
        return receipt, created, first


def found_gang(actor, form):
    """Only a blank amount takes the currently offered type's founding budget."""
    values = form.cleaned_data
    gang_type = (
        form.fields["gang_type"]
        .queryset.select_for_update(of=("self",))
        .filter(pk=values["gang_type"].pk)
        .first()
    )
    if gang_type is None:
        raise FieldRefusal(
            "gang_type", "That gang type is no longer available. Choose another."
        )
    budget = values["starting_credits"]
    if budget is None:
        budget = gang_type.starting_credits
    gang = Gang.objects.create(
        name=values["name"],
        gang_type=gang_type,
        owner=actor,
        starting_credits=budget,
        credits=budget or 0,
        colour=values["colour"],
    )
    with operation(gang, actor=actor) as op:
        op.found(gang_type)
        record_founding(actor, gang)
    return Created(gang, written=sorted(op.written))


def model_quote(source):
    """Read the same graph, prices and companion count that the operation checks."""
    from n26.core.cloning import HoldingDependentClone, plan_miniature_clone

    if source.membership.caused_by_id is not None:
        return None
    try:
        return plan_miniature_clone(source).quote()
    except HoldingDependentClone:
        return None


def copy_model(actor, source, name, reviewed):
    """Check ownership again after taking the same lock as the charge."""
    gang = source.membership.gang
    with operation(gang, actor=actor) as op:
        gang.refresh_from_db(fields=["owner", "archived"])
        if gang.owner_id != actor.pk or gang.archived:
            raise Refusal("You can no longer clone models in this gang.")
        clone = op.clone_miniature(source, name=name, reviewed=reviewed or {})
        record_fighter(actor, clone, source.membership.profile)
    return Created(gang, clone)

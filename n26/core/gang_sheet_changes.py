"""Review the current roster and campaign budget before changing either one."""

import json
from contextlib import nullcontext
from dataclasses import dataclass
from uuid import UUID, uuid5

from django.core.signing import Signer
from django.http import Http404

from n26.core import operations
from n26.core.models import CampaignMembership, LedgerEvent, Miniature
from n26.core.operations import Refusal
from n26.core.status import Status


class SheetChanged(Refusal):
    """The decision shown on the gang sheet needs another review."""


class Replayed(Exception):
    """Exit without settling the operation or changing any totals."""


@dataclass(frozen=True)
class Review:
    key: UUID
    revision: str

    @classmethod
    def submitted(cls, data):
        try:
            key = UUID(data.get("request_key", ""))
        except ValueError:
            raise Refusal("Reload the gang before saving.") from None
        revision = data.get("revision", "")
        if not revision or len(revision) > 128:
            raise Refusal("Review the gang before saving.")
        return cls(key, revision)

    def batch(self, action):
        return uuid5(self.key, f"{action}:{self.revision}")

    def recall(self, gang, actor, action, kind):
        # The first resulting event identifies the whole operation, even
        # when Clean House returned several models in one batch.
        event = LedgerEvent.objects.filter(gang=gang, request_key=self.key).first()
        if event is None:
            return
        if (
            event.actor_id != actor.pk
            or event.kind != kind
            or event.batch != self.batch(action)
        ):
            raise Refusal("This request has already been used for a different change.")
        raise Replayed


@dataclass(frozen=True)
class Saved:
    message: str
    replay: bool = False
    cleared: int | None = None


def review_signature(gang, action, *values):
    return Signer(salt="n26.gang-sheet").signature(
        json.dumps([gang.pk, gang.owner_id, action, *values], default=str)
    )


def recovery_review(gang):
    members = list(
        Miniature.objects.filter(
            membership__gang=gang,
            membership__archived=False,
            status=Status.RECOVERY,
        )
        .order_by("name", "pk")
        .values_list("pk", "name", "status_revision")
    )
    return {
        "names": [name for _, name, _ in members],
        "revision": review_signature(gang, "clean-house", members),
    }


def locked_owner(gang, actor):
    from n26.core.views.permissions import may_mark_status

    gang.refresh_from_db()
    if gang.archived or not may_mark_status(gang, actor):
        raise Http404


def clean_house(gang, actor, review):
    action = "clean-house"
    try:
        with operations.operation(
            gang, actor=actor, batch=review.batch(action) if review else None
        ) as op:
            locked_owner(gang, actor)
            if review:
                review.recall(gang, actor, action, LedgerEvent.Kind.STATUS_SET)
                current = recovery_review(gang)
                if not current["names"] or current["revision"] != review.revision:
                    raise SheetChanged(
                        "The models in Recovery have changed. Review the roster before clearing Recovery."
                    )
            cleared = op.clean_house(request_key=review.key if review else None)
    except Replayed:
        return Saved("You already cleared Recovery for that group.", replay=True)
    if not cleared:
        return Saved("No models were In Recovery.", cleared=0)
    return Saved(
        f"{len(cleared)} models are back from Recovery."
        if len(cleared) > 1
        else f"{cleared[0].name} is back from Recovery.",
        cleared=len(cleared),
    )


def active_campaign_membership(gang):
    return (
        CampaignMembership.objects.filter(
            gang=gang, left__isnull=True, campaign__archived=False
        )
        .select_related("campaign")
        .first()
    )


def budget_signature(gang, membership):
    return [str(membership.pk), membership.campaign.budget, gang.starting_credits]


def budget_revision(gang, signature):
    return review_signature(
        gang, "campaign-budget", signature, gang.rating, gang.stash_rating
    )


def use_campaign_budget(gang, actor, review):
    from n26.core.campaigns import campaign_operation

    membership = active_campaign_membership(gang)
    action = "campaign-budget"
    # A replay can arrive after this gang has left its campaign. Only a
    # current membership can authorise a new write, under both locks.
    campaign_lock = (
        campaign_operation(membership.campaign, actor=actor)
        if membership
        else nullcontext()
    )
    try:
        with (
            campaign_lock,
            operations.operation(
                gang, actor=actor, batch=review.batch(action) if review else None
            ) as op,
        ):
            locked_owner(gang, actor)
            if review:
                review.recall(gang, actor, action, LedgerEvent.Kind.BUDGET_SET)
            current = active_campaign_membership(gang)
            if (
                membership is None
                or current is None
                or current.pk != membership.pk
                or current.campaign.budget is None
            ):
                if review:
                    raise SheetChanged(
                        "The campaign or its budget has changed. Review the gang again."
                    )
                raise Http404("No campaign budget")
            if review and (
                not gang.credits_unlimited
                or budget_revision(gang, budget_signature(gang, current))
                != review.revision
            ):
                raise SheetChanged(
                    "The campaign budget or the gang’s value has changed. Review the figures again."
                )
            if not gang.credits_unlimited:
                raise Replayed
            op.set_budget(
                current.campaign.budget, request_key=review.key if review else None
            )
    except Replayed:
        return Saved("The budget was already set.", replay=True)
    return Saved(f"Credits budget set to {gang.starting_credits}¢.")

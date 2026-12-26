"""Keep the cycle benefits accepted when the gang paid for its Alliance."""

from django.db.models import Q

from n26.core.gang_actions import Grant
from n26.core.models import AllianceAgreement
from n26.library.models import Action


def accepted_grants(gang, cycle, live):
    """Replace only agreement grants, including Actions since edited or removed."""
    agreements = AllianceAgreement.objects.filter(
        Q(ended="", source__archived=False)
        | Q(ended=AllianceAgreement.End.EXPIRED, final_cycle__cycle=cycle),
        source__gang=gang,
        membership__campaign=cycle.campaign,
        membership__left=None,
    ).values_list("source_id", "snapshot")
    accepted = {
        str(source): snapshot["actions"]
        for source, snapshot in agreements
        if "actions" in snapshot
    }
    if not accepted:
        return live
    grants = [grant for grant in live if grant.source_id not in accepted]
    for source, actions in accepted.items():
        grants.extend(
            Grant(source, action["id"], action)
            for action in actions
            if action["timing"] == Action.Timing.BEFORE_POST_CYCLE_ACTIONS
        )
    return grants


def available_sources(cycle):
    """Only Finish can keep an archived source available to an ended cycle."""
    return Q(archived=False) | Q(
        agreement__ended=AllianceAgreement.End.EXPIRED,
        agreement__final_cycle__cycle=cycle,
        agreement__membership__left=None,
    )

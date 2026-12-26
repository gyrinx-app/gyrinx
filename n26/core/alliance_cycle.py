"""Keep the cycle benefits accepted when the gang paid for its Alliance."""

from n26.core.gang_actions import Grant
from n26.core.models import AllianceAgreement
from n26.library.models import Action


def accepted_grants(gang, cycle, live):
    """Replace only agreement grants, including Actions since edited or removed."""
    agreements = AllianceAgreement.objects.filter(
        source__gang=gang,
        source__archived=False,
        membership__campaign=cycle.campaign,
        ended="",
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

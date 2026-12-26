def may_record_gang(
    *, gang, actor, campaign=None, active_gang_ids=None, include_archived=False
):
    if (
        not actor
        or not actor.is_authenticated
        or (gang.archived and not include_archived)
    ):
        return False
    if campaign is not None and campaign.archived and not include_archived:
        return False
    if gang.owner_id == actor.pk:
        return True
    if campaign is None or campaign.owner_id != actor.pk:
        return False
    if active_gang_ids is not None:
        return gang.pk in active_gang_ids
    return gang.campaign_memberships.filter(
        campaign=campaign, left__isnull=True
    ).exists()

def may_record_campaign(campaign, user):
    from n26.core.models import CampaignParticipant

    if user is None or not user.is_authenticated or campaign.archived:
        return False
    return (
        campaign.owner_id == user.pk
        or campaign.participants.filter(
            user=user, state=CampaignParticipant.State.ACCEPTED
        ).exists()
    )


def recording_campaigns(user):
    from django.db.models import Q

    from n26.core.models import Campaign, CampaignParticipant

    if user is None or not user.is_authenticated:
        return Campaign.objects.none()
    return (
        Campaign.objects.filter(archived=False)
        .filter(
            Q(owner=user)
            | Q(
                participants__user=user,
                participants__state=CampaignParticipant.State.ACCEPTED,
            )
        )
        .distinct()
        .order_by("name")
    )


def may_record_outcome(battle, user):
    from n26.core.models import Battle

    if battle.archived or battle.result != Battle.Result.NOT_RECORDED:
        return False
    if not may_record_campaign(battle.campaign, user):
        return False
    return (
        battle.campaign.owner_id == user.pk or battle.gangs.filter(owner=user).exists()
    )


def may_change_battle_scenario(battle, user, today=None):
    from django.utils import timezone

    from n26.core.models import Battle

    if battle.archived or not may_record_campaign(battle.campaign, user):
        return False
    if battle.campaign.owner_id == user.pk:
        return True
    if battle.result != Battle.Result.NOT_RECORDED:
        return False
    if battle.date < (today or timezone.localdate()):
        return False
    return battle.gangs.filter(owner=user).exists()


def scenario_battles(user, campaigns, today=None):
    from django.db.models import Q
    from django.utils import timezone

    from n26.core.models import Battle

    return (
        Battle.objects.filter(archived=False, campaign__in=campaigns)
        .filter(
            Q(campaign__owner=user)
            | Q(
                gangs__owner=user,
                date__gte=today or timezone.localdate(),
                result=Battle.Result.NOT_RECORDED,
            )
        )
        .distinct()
    )

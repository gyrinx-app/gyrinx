"""Read N26 evidence for the platform's private annual record."""

from datetime import date

from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from gyrinx.wrapped import WEAPONS, Chapter, Hire, Year
from n26.core.models import (
    ActionRecord,
    Activity,
    Assignment,
    Battle,
    Campaign,
    CampaignMembership,
    CampaignRoll,
    Gang,
    LedgerEvent,
    Miniature,
    Reason,
)
from n26.core.status import Status


def observations(user, today):
    year = today.year
    result = Year("N26")
    gangs = Gang.objects.filter(owner=user, archived=False)
    _roll(result, user, year)
    if not gangs.exists():
        return result
    events = LedgerEvent.objects.filter(gang__in=gangs)
    # Only the standalone clone marker identifies a copied gang. Later
    # purchases and completed actions on a copy still belong to the player.
    copies = events.filter(
        kind=LedgerEvent.Kind.CLONED, assignment=None, miniature=None
    ).values("gang_id")
    result.rosters = list(
        gangs.filter(created__year=year)
        .exclude(pk__in=copies)
        .order_by("created", "pk")
        .values_list("created", "name", "gang_type__name")
    )
    fighters = Miniature.objects.filter(
        membership__gang__in=gangs,
        membership__archived=False,
        membership__profile__profile_type__name="Fighter",
    )
    result.hires = [
        Hire(*row)
        for row in fighters.filter(
            created__year=year, membership__cloned_acquired_at=None
        )
        .order_by("created", "pk")
        .values_list(
            "created", "membership__profile_id", "membership__profile__name", "name"
        )
    ]
    _battles(result, user, gangs, today)
    _equipment(result, gangs, fighters, year)
    _fighters(result, events, fighters, year)
    return result


def _battles(result, user, gangs, today):
    campaigns = Campaign.objects.involving(user).filter(archived=False)
    result.campaigns = (
        CampaignMembership.objects.filter(
            gang__in=gangs, campaign__in=campaigns, created__year=today.year
        )
        .values("campaign_id")
        .distinct()
        .count()
    )
    battles = (
        Battle.objects.filter(
            campaign__in=campaigns,
            archived=False,
            date__range=(date(today.year, 1, 1), today),
            gangs__in=gangs,
            result__in=[Battle.Result.WINNERS, Battle.Result.DRAW],
        )
        .order_by("date", "pk")
        .distinct()
        .prefetch_related("gangs", "winners")
    )
    cycles = set()
    for battle in battles:
        result.battles += 1
        if battle.cycle_id:
            cycles.add(battle.cycle_id)
        pair = list(battle.gangs.all())
        if len(pair) != 2 or any(g.archived for g in pair):
            continue
        us, them = sorted(pair, key=lambda g: g.owner_id != user.pk)
        if them.owner_id == user.pk:
            continue
        winners = list(battle.winners.all())
        if battle.result == Battle.Result.DRAW:
            outcome = "draw"
        elif len(winners) == 1 and winners[0] in pair:
            outcome = "win" if winners[0] == us else "loss"
        else:
            continue
        key = (us.pk, them.pk, us.name, them.name)
        result.meetings.setdefault(key, []).append((battle.date, outcome))
    result.cycles = len(cycles)


def _roll(result, user, year):
    campaigns = Campaign.objects.involving(user).filter(archived=False)
    roll = (
        CampaignRoll.objects.filter(
            actor=user,
            campaign__in=campaigns,
            created__year=year,
            source=CampaignRoll.Source.GENERATED,
        )
        .filter(Q(dice="d66", count=1, rolled=66) | Q(dice="d6", rolled=6 * F("count")))
        .order_by("-count", "-rolled", "created", "pk")
        .first()
    )
    if roll:
        dice = (str(roll.count) if roll.count > 1 else "") + roll.dice.upper()
        result.stories.append(
            Chapter(
                "roll",
                "Against the odds",
                f"{roll.rolled} on {dice}",
                f"Your unmodified roll on {timezone.localdate(roll.created):%d %b}.",
                {"dice": dice, "roll": roll.rolled},
                edition="N26",
            )
        )


def _equipment(result, gangs, fighters, year):
    gear = Assignment.objects.filter(
        gang_root__in=gangs,
        archived=False,
        created__year=year,
        cloned_acquired_at=None,
        caused_by=None,
        removes=False,
        ledger_entry__reason__in=[Reason.BOUGHT, Reason.FREE],
    )
    weapons = (
        gear.filter(weapon__isnull=False, miniature_root__in=fighters)
        .values("weapon__name")
        .annotate(total=Count("miniature_root_id", distinct=True))
        .order_by("weapon__name")
    )
    for row in weapons:
        name = row["weapon__name"]
        result.weapons[WEAPONS.get(name.casefold(), name)] += row["total"]
    largest = (
        gear.filter(
            Q(weapon__isnull=False) | Q(wargear__isnull=False), ledger_entry__paid__gt=0
        )
        .order_by("-ledger_entry__paid", "pk")
        .values_list(
            "weapon__name", "wargear__name", "ledger_entry__paid", "gang_root__name"
        )
        .first()
    )
    if largest:
        weapon, kit, cost, gang = largest
        item = weapon or kit
        result.stories.append(
            Chapter(
                "purchase",
                "The armoury",
                item,
                f"{gang} paid {cost} credits. Your most expensive weapon or piece of wargear still on the books.",
                {"item": item, "credits": cost},
                reputation="The outfitter",
                record_note=f"{cost} credits",
                edition="N26",
            )
        )
    visits = Activity.objects.filter(
        gang__in=gangs,
        kind=Activity.Kind.TRADING_POST_VISIT,
        closed__created__year=year,
    )
    count = visits.count()
    if count:
        paid = (
            gear.filter(ledger_entry__activity__in=visits).aggregate(
                total=Sum("ledger_entry__paid")
            )["total"]
            or 0
        )
        result.stories.append(
            Chapter(
                "post",
                "Trading Post",
                f"{count} visit" + ("s" if count != 1 else ""),
                f"Your gangs spent {paid} credits on items they still hold from those visits.",
                {"visits": count},
                record_note=f"{paid} credits",
                edition="N26",
            )
        )


def _fighters(result, events, fighters, year):
    advances = ActionRecord.objects.filter(
        fighter__in=fighters,
        gang=F("fighter__membership__gang"),
        state=ActionRecord.State.COMPLETED,
        completed_event__created__year=year,
        advancement_selection__isnull=False,
    )
    leader = (
        advances.values("fighter_id", "fighter__name", "gang__name")
        .annotate(total=Count("pk"))
        .order_by("-total", "fighter_id")
        .first()
    )
    if leader:
        name = leader["fighter__name"] or "Unknown fighter"
        count = leader["total"]
        gang = leader["gang__name"]
        result.stories.append(
            Chapter(
                "fighter",
                "Most improved",
                name,
                f"{count} completed advancement"
                + ("s" if count != 1 else "")
                + f" with {gang}.",
                {"fighter": name, "gang": gang, "advancements": count},
                reputation="The mentor",
                edition="N26",
                variant="progress",
                record_note=f"{count} advancement" + ("s" if count != 1 else ""),
            )
        )
    injuries = Assignment.objects.filter(
        miniature_root__in=fighters.exclude(status=Status.DEAD),
        pickable__slot_type__is_lasting_effect=True,
        pickable__record_only=False,
        cloned_acquired_at=None,
        created__year=year,
        archived=False,
        removes=False,
    )
    survivor = (
        injuries.values("miniature_root_id", "miniature_root__name", "gang_root__name")
        .annotate(total=Count("pk"))
        .filter(total__gte=2)
        .order_by("-total", "miniature_root_id")
        .first()
    )
    if survivor:
        name = survivor["miniature_root__name"] or "Unknown fighter"
        gang = survivor["gang_root__name"]
        count = survivor["total"]
        result.stories.append(
            Chapter(
                "veteran",
                "Built different",
                name,
                f"{count} lasting injuries from this year still on the books of {gang}.",
                {"fighter": name, "gang": gang, "injuries": count},
                record_note=f"{count} lasting injuries",
                edition="N26",
            )
        )
    # Status history stores "before → after: reason". A later correction
    # supersedes the earlier transition, even across a year boundary.
    deaths = (
        events.filter(
            kind=LedgerEvent.Kind.STATUS_SET,
            miniature__in=fighters.filter(status=Status.DEAD),
        )
        .order_by("miniature_id", "-created", "-pk")
        .distinct("miniature_id")
    )
    for when, note, name in deaths.values_list("created", "note", "miniature__name"):
        if (
            timezone.localdate(when).year == year
            and note.partition(":")[0].partition(" → ")[2].strip() == Status.DEAD
        ):
            result.fallen.append(name or "Unknown fighter")

"""Personal N23 stories from retained records for one calendar year."""

from dataclasses import replace
from datetime import date

from django.db.models import Count, Exists, Min, OuterRef, Prefetch, Sum
from django.utils import timezone
from simple_history.utils import get_history_model_for_model

from gyrinx.wrapped import WEAPONS, Chapter, Hire, Year
from n23.content.models import ContentHouse, ContentStat, ContentWeaponProfile
from n23.core.models import (
    Battle,
    List,
    ListFighter,
    ListFighterAdvancement,
    ListFighterEquipmentAssignment,
    ListFighterInjury,
)
from n23.models import FighterCategoryChoices


def _battles(gangs, owner_id, today, result):
    # Only an explicit result establishes that the game was played. A
    # multiplayer participant could be an ally, even if they lost.
    battles = (
        Battle.objects.filter(
            participants__in=gangs,
            archived=False,
            campaign__archived=False,
            date__range=(date(today.year, 1, 1), today),
            result__in=(Battle.RESULT_WINNERS, Battle.RESULT_DRAW),
        )
        .distinct()
        .prefetch_related(
            Prefetch(
                "participants",
                queryset=List.objects.only("owner_id", "public", "name", "archived"),
            ),
            Prefetch("winners", queryset=List.objects.only("id")),
        )
        .order_by("date", "id")
    )
    result.battles = len(battles)
    for battle in battles:
        pair = list(battle.participants.all())
        if len(pair) != 2 or any(g.archived for g in pair):
            continue
        us, them = sorted(pair, key=lambda g: g.owner_id != owner_id)
        if them.owner_id == owner_id or not them.public:
            continue
        winners = list(battle.winners.all())
        if battle.result == Battle.RESULT_DRAW:
            outcome = "draw"
        elif len(winners) == 1 and winners[0] in pair:
            outcome = "win" if winners[0] == us else "loss"
        else:
            continue
        key = (us.pk, them.pk, us.name, them.name)
        result.meetings.setdefault(key, []).append((battle.date, outcome))


HOUSE_BOOKS = {
    "Escher (HoB)": "Escher",
    "Goliath (HoC)": "Goliath",
    "Orlock (HoI)": "Orlock",
    "Delaque (HoS)": "Delaque",
    "Cawdor (HoF)": "Cawdor",
    "Van Saar (HoA)": "Van Saar",
}


def observations(user, today):
    year = today.year
    gangs = List.objects.filter(owner=user, archived=False)
    fighters = ListFighter.objects.filter(
        list__in=gangs, archived=False, content_fighter__is_stash=False
    )
    fighters = fighters.exclude(
        content_fighter__category=FighterCategoryChoices.VEHICLE
    )
    result = Year("N23")
    drafts = gangs.filter(original_list=None, campaign=None)
    # The default House manager excludes custom packs, even ones using the
    # exact name of an official House book.
    rosters = (
        drafts.filter(created__year=year)
        .annotate(
            official=Exists(
                ContentHouse.objects.filter(pk=OuterRef("content_house_id"))
            )
        )
        .order_by("created", "id")
        .values_list("created", "name", "content_house__name", "official")
    )
    result.rosters = [
        (day, name, HOUSE_BOOKS.get(house, house) if official else house)
        for day, name, house, official in rosters
    ]
    result.hires = [
        Hire(*row)
        for row in fighters.filter(list__in=drafts, created__year=year)
        .order_by("created", "pk")
        .values_list("created", "content_fighter_id", "content_fighter__type", "name")
    ]
    result.campaigns = (
        gangs.filter(
            campaign__isnull=False, campaign__archived=False, created__year=year
        )
        .values("campaign_id")
        .distinct()
        .count()
    )
    _battles(gangs, user.pk, today, result)
    for name, total in _signature(fighters, year):
        result.weapons[WEAPONS.get(name.casefold(), name)] += total
    result.stories = [
        replace(story, edition="N23")
        for story in (*_advancements(fighters, year), *_injuries(fighters, year))
    ]
    result.fallen = _fallen(fighters, year)
    return result


def _signature(fighters, year):
    # Count separate fighters, not profiles, duplicate pistols or campaign copies.
    return (
        ListFighterEquipmentAssignment.objects.filter(
            list_fighter__in=fighters.filter(
                list__campaign=None, list__original_list=None
            ),
            archived=False,
            created__year=year,
            linked_equipment_parent=None,
            content_equipment_id__in=ContentWeaponProfile.objects.all_content().values(
                "equipment_id"
            ),
        )
        .values("content_equipment__name")
        .annotate(total=Count("list_fighter", distinct=True))
        .order_by("content_equipment__name")
        .values_list("content_equipment__name", "total")
    )


def _advancements(fighters, year):
    advances = ListFighterAdvancement.objects.filter(
        fighter__in=fighters, archived=False, created__year=year
    )
    leader = (
        advances.values("fighter_id", "fighter__name", "fighter__list__name")
        .annotate(total=Count("id"), xp=Sum("xp_cost"))
        .order_by("-total", "-xp", "fighter_id")
        .first()
    )
    if leader:
        recent = list(
            advances.filter(fighter_id=leader["fighter_id"])
            .select_related("skill", "promotion_path", "promotion_target")
            .order_by("-created", "-id")[:3]
        )
        stats = {}
        if any(a.stat_increased for a in recent):
            stats = dict(ContentStat.objects.values_list("field_name", "full_name"))

        def label(a):
            if a.advancement_type == a.ADVANCEMENT_STAT:
                return stats.get(a.stat_increased) or a.get_advancement_type_display()
            if a.advancement_type == a.ADVANCEMENT_PROMOTION:
                return a.promotion_display
            if a.skill:
                return a.skill.name
            return a.description or f"{a.xp_cost} XP spent"

        noun = "advancement" if leader["total"] == 1 else "advancements"
        yield Chapter(
            "fighter",
            "Most improved",
            leader["fighter__name"] or "Unknown fighter",
            f"{leader['total']} {noun} for {leader['xp']} XP with {leader['fighter__list__name']}. Nobody on your rosters had more advancements this year.",
            {
                "fighter": leader["fighter__name"] or "Unknown fighter",
                "gang": leader["fighter__list__name"],
                "advancements": leader["total"],
                "xp": leader["xp"],
            },
            tuple(
                (timezone.localdate(a.created).strftime("%d %b"), label(a))
                for a in reversed(recent)
            ),
            "The mentor",
            record_note=f"{leader['total']} {noun} · {leader['xp']} XP",
        )


def _injuries(fighters, year):
    injuries = ListFighterInjury.objects.filter(
        fighter__in=fighters.exclude(injury_state=ListFighter.DEAD),
        archived=False,
        date_received__year=year,
    )
    veteran = (
        injuries.values("fighter_id", "fighter__name", "fighter__list__name")
        .annotate(total=Count("id"))
        .filter(total__gte=2)
        .order_by("-total", "fighter_id")
        .first()
    )
    if veteran:
        yield Chapter(
            "veteran",
            "Built different",
            veteran["fighter__name"] or "Unknown fighter",
            f"{veteran['total']} lasting injuries recorded this year. Still alive on the books of {veteran['fighter__list__name']}.",
            {
                "fighter": veteran["fighter__name"] or "Unknown fighter",
                "gang": veteran["fighter__list__name"],
                "injuries": veteran["total"],
            },
            tuple(
                (timezone.localdate(day).strftime("%d %b"), injury)
                for day, injury in injuries.filter(fighter_id=veteran["fighter_id"])
                .order_by("date_received", "id")
                .values_list("date_received", "injury__name")[:3]
            ),
            record_note=f"{veteran['total']} lasting injuries",
        )


def _fallen(fighters, year):
    # Changes after death also create history rows. Use the first dead
    # snapshot, including earlier years, so later edits never count as deaths.
    deaths = (
        get_history_model_for_model(ListFighter)
        .objects.filter(
            id__in=fighters.filter(injury_state=ListFighter.DEAD),
            injury_state=ListFighter.DEAD,
        )
        .values("id")
        .annotate(fallen=Min("history_date"))
        .filter(fallen__year=year)
        .order_by("fallen", "id")
    )
    deaths = list(deaths)
    names = dict(
        fighters.filter(id__in=[row["id"] for row in deaths]).values_list("id", "name")
    )
    return [
        names[row["id"]] or "Unknown fighter" for row in deaths if row["id"] in names
    ]

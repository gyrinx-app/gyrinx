"""Personal N23 stories from retained records for one calendar year."""

from collections import Counter
from dataclasses import dataclass
from datetime import date

from django.db.models import Count, Min, Prefetch, Sum
from django.utils import timezone
from simple_history.utils import get_history_model_for_model

from n23.content.models import ContentStat, ContentWeaponProfile
from n23.core.models import (
    Battle,
    List,
    ListFighter,
    ListFighterAdvancement,
    ListFighterEquipmentAssignment,
    ListFighterInjury,
)
from n23.models import FighterCategoryChoices


@dataclass(frozen=True)
class Chapter:
    art: str
    title: str
    headline: str
    detail: str
    fields: dict[str, str | int]
    entries: tuple[tuple[str, str], ...] = ()
    reputation: str = ""
    comeback: bool = False


def _rival(gangs, owner_id, today):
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
    records = {}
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
        records.setdefault((us, them), []).append((battle.date, outcome))
    if not records:
        return None
    (us, them), games = max(records.items(), key=lambda item: len(item[1]))
    outcomes = [result for _, result in games]
    if len(outcomes) < 2:
        return None
    score = Counter(outcomes)
    comeback = (
        outcomes[-1] == "win"
        and "loss" in outcomes[:-1]
        and games[-1][0] > games[-2][0]
    )
    return Chapter(
        "feud",
        "Mortal enemy",
        them.name,
        f"{us.name} faced them in {len(outcomes)} recorded head-to-head battles. Your record was {score['win']} won, {score['loss']} lost and {score['draw']} drawn.",
        {
            "gang": us.name,
            "rival": them.name,
            "wins": score["win"],
            "losses": score["loss"],
        },
        tuple((day.strftime("%d %b"), result.title()) for day, result in games[-3:]),
        "The regular",
        comeback=comeback,
    )


def chapters_for(user, today):
    year = today.year
    gangs = List.objects.filter(owner=user, archived=False)
    fighters = ListFighter.objects.filter(
        list__in=gangs, archived=False, content_fighter__is_stash=False
    )
    fighters = fighters.exclude(
        content_fighter__category=FighterCategoryChoices.VEHICLE
    )
    yield from _muster(gangs, year)
    yield from _signature(fighters, year)
    yield from _advancements(fighters, year)
    rival = _rival(gangs, user.pk, today)
    if rival:
        yield rival
    yield from _injuries(fighters, year)
    yield from _fallen(fighters, year)


def _muster(gangs, year):
    drafts = gangs.filter(
        original_list=None, campaign=None, created__year=year
    ).order_by("created", "id")
    lists = list(drafts.values_list("created", "name", "content_house__name"))
    houses = Counter(house for _, _, house in lists)
    if houses:
        first = lists[0][1]
        house, total = houses.most_common(1)[0]
        count = houses.total()
        detail = f"Your first new list of {year} belonged to {house}."
        if count > 1:
            detail = f"Your first of {count} lists this year. {house} featured in {total} of them."
        reputation = "The recruiter"
        if len(houses) >= 3:
            reputation = "The free agent"
        elif count >= 3 and total == count:
            reputation = "The loyalist"
        yield Chapter(
            "scribe",
            "The muster",
            first,
            detail,
            {"list": first, "house": house, "lists": count},
            tuple(
                (timezone.localdate(day).strftime("%d %b"), name)
                for day, name, _ in lists[:3]
            ),
            reputation,
        )


def _signature(fighters, year):
    # Count separate fighters, not profiles, duplicate pistols or campaign copies.
    weapon = (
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
        .values("content_equipment_id", "content_equipment__name")
        .annotate(total=Count("list_fighter", distinct=True))
        .order_by("-total", "content_equipment_id")
        .first()
    )
    if weapon and weapon["total"] >= 2:
        yield Chapter(
            "armoury",
            "Signature weapon",
            weapon["content_equipment__name"],
            f"You gave this weapon to {weapon['total']} different fighters on your lists this year.",
            {"weapon": weapon["content_equipment__name"], "fighters": weapon["total"]},
            reputation="The collector",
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
    if names:
        roll = " · ".join(
            names[row["id"]] or "Unknown fighter"
            for row in deaths
            if row["id"] in names
        )
        yield Chapter(
            "memorial",
            "In memoriam",
            "The fallen",
            roll,
            {"fallen": len(names)},
        )

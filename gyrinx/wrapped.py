"""Edition-neutral observations and story selection for one player's year."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from django.utils import timezone


@dataclass(frozen=True)
class Chapter:
    art: str
    title: str
    headline: str
    detail: str
    fields: dict[str, str | int]
    entries: tuple[tuple[str, str], ...] = ()
    reputation: str = ""
    edition: str = ""
    variant: str = ""


# Only compare explicitly recognised names. A custom gang type or piece of kit
# with a similar spelling is not evidence of a change in allegiance.
HOUSES = {
    name.casefold(): name
    for name in ("Escher", "Goliath", "Orlock", "Delaque", "Cawdor", "Van Saar")
}
WEAPONS = {
    name.casefold(): name
    for name in (
        "Autogun",
        "Autopistol",
        "Boltgun",
        "Bolt pistol",
        "Combat shotgun",
        "Flamer",
        "Grenade launcher",
        "Heavy bolter",
        "Lasgun",
        "Laspistol",
        "Meltagun",
        "Plasma gun",
        "Plasma pistol",
        "Shotgun",
        "Stub gun",
    )
}


def house_name(value):
    name = value.removeprefix("House ").removesuffix(" (GotU)")
    return HOUSES.get(name.casefold(), value)


def favourite(counts):
    top = counts.most_common(2)
    if not top or len(top) > 1 and top[0][1] == top[1][1]:
        return ""
    return top[0][0]


@dataclass
class Year:
    edition: str
    rosters: list[tuple[datetime, str, str]] = field(default_factory=list)
    weapons: Counter[str] = field(default_factory=Counter)
    recruits: int = 0
    battles: int = 0
    campaigns: int = 0
    cycles: int = 0
    fallen: list[str] = field(default_factory=list)
    stories: list[Chapter] = field(default_factory=list)
    # Keep the two gangs' identities separate even when names recur.
    meetings: dict = field(default_factory=dict)

    @property
    def active(self):
        return bool(
            self.rosters
            or self.weapons
            or self.recruits
            or self.battles
            or self.campaigns
            or self.fallen
            or self.stories
        )

    @property
    def houses(self):
        return Counter(house_name(h) for _, _, h in self.rosters)

    def summary(self):
        return {
            "edition": self.edition,
            "first": self.rosters[0][1] if self.rosters else "",
            "house": favourite(self.houses),
            "weapon": favourite(self.weapons),
            "gangs": len(self.rosters),
            "battles": self.battles,
        }


def rivalry(years):
    pair = max(
        (
            (games, y.edition, ours, theirs)
            for y in years
            for (_, _, ours, theirs), games in y.meetings.items()
        ),
        key=lambda item: len(item[0]),
        default=None,
    )
    if not pair or len(pair[0]) < 2:
        return None
    games, edition, ours, theirs = pair
    outcomes = [outcome for _, outcome in games]
    score = Counter(outcomes)
    comeback = (
        outcomes[-1] == "win"
        and "loss" in outcomes[:-1]
        and games[-1][0] > games[-2][0]
    )
    return Chapter(
        "feud",
        "Mortal enemy",
        theirs,
        f"{ours} faced them in {len(games)} recorded head-to-head battles. Your record was {score['win']} won, {score['loss']} lost and {score['draw']} drawn.",
        {"gang": ours, "rival": theirs, "wins": score["win"], "losses": score["loss"]},
        tuple((day.strftime("%d %b"), outcome.title()) for day, outcome in games[-3:]),
        "The regular",
        edition,
        "comeback" if comeback else "feud",
    )


def transition(old, new):
    before, after = old.summary(), new.summary()
    a, b = before["house"], after["house"]
    variant, fields, title = "bridge", {}, "Two sets of records"
    if a in HOUSES.values() and b in HOUSES.values():
        if a == b:
            variant, fields, title = "loyal", {"house": a}, "The loyalist"
        else:
            variant, fields, title = "change", {"before": a, "after": b}, "The defector"
    elif before["weapon"] == after["weapon"] and before["weapon"] in WEAPONS.values():
        variant, fields, title = "habit", {"weapon": before["weapon"]}, "Old habits"
    detail = "Your first gangs and favourite choices in each edition."
    if before["weapon"] == after["weapon"] and before["weapon"] in WEAPONS.values():
        detail = f"Same signature weapon in both editions. The {before['weapon']}."
    return Chapter(
        "bridge",
        "Changing of the guard",
        title,
        detail,
        fields,
        reputation=title if variant != "bridge" else "",
        variant=variant,
    )


def chapters(years):
    rosters = sorted(
        (day, y.edition, name) for y in years for day, name, _ in y.rosters
    )
    houses = Counter()
    weapons = Counter()
    for y in years:
        for house, count in y.houses.items():
            houses[
                house
                if house in HOUSES.values() or len(years) == 1
                else f"{house} · {y.edition}"
            ] += count
        for name, count in y.weapons.items():
            key = WEAPONS.get(
                name.casefold(), name if len(years) == 1 else f"{name} · {y.edition}"
            )
            weapons[key] += count
    house = favourite(houses)
    if rosters:
        _, edition, first = rosters[0]
        yield Chapter(
            "scribe",
            "The muster",
            first,
            "Your first gang record of the year.",
            {"list": first, "house": house or "—", "lists": len(rosters)},
            tuple(
                (timezone.localdate(day).strftime("%d %b"), f"{name} · {ed}")
                for day, ed, name in rosters[:3]
            ),
            "The recruiter",
            edition,
        )
    if house and houses[house] >= 2:
        yield Chapter(
            "house",
            "Your allegiance",
            house,
            f"You chose them for {houses[house]} of your {len(rosters)} gang records.",
            {"house": house},
            reputation="The loyalist",
        )
    weapon = favourite(weapons)
    if weapon and weapons[weapon] >= 2:
        yield Chapter(
            "armoury",
            "Signature weapon",
            weapon,
            f"You armed {weapons[weapon]} different fighters with this weapon.",
            {"weapon": weapon, "fighters": weapons[weapon]},
            reputation="The collector",
        )
    if len(years) == 2:
        yield transition(*years)
    for y in years:
        yield from y.stories
    if rival := rivalry(years):
        yield rival
    battles = sum(y.battles for y in years)
    if battles >= 2 and any(y.edition == "N26" and y.battles for y in years):
        yield Chapter(
            "campaign",
            "The long campaign",
            f"{battles} battles",
            "Battles with a recorded result.",
            {"battles": battles},
            tuple(
                (
                    y.edition,
                    f"{y.battles} battle"
                    + ("s" if y.battles != 1 else "")
                    + (
                        f" · {y.cycles} cycle" + ("s" if y.cycles != 1 else "")
                        if y.cycles
                        else ""
                    ),
                )
                for y in years
                if y.battles
            ),
        )
    fallen = [
        f"{name} ({y.edition})" if len(years) > 1 else name
        for y in years
        for name in y.fallen
    ]
    if fallen:
        yield Chapter(
            "memorial",
            "In memoriam",
            "The fallen",
            " · ".join(fallen),
            {"fallen": len(fallen)},
        )

"""Edition-neutral observations and story selection for one player's year."""

from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime
from uuid import UUID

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
    record_note: str = ""

    @property
    def anchor(self):
        return f"{self.edition.lower()}-{self.art}" if self.edition else self.art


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


def joint_weapons(counts):
    peak = max(counts.values(), default=0)
    if peak < 2:
        return []
    return sorted((name for name, n in counts.items() if n == peak), key=str.casefold)


def joint_label(names):
    if len(names) == 2:
        return " and ".join(names)
    return f"{len(names)} joint favourites" if names else ""


@dataclass(frozen=True)
class Hire:
    created: datetime
    profile_id: UUID | str
    profile: str
    name: str


@dataclass
class Year:
    edition: str
    rosters: list[tuple[datetime, str, str]] = field(default_factory=list)
    weapons: Counter[str] = field(default_factory=Counter)
    hires: list[Hire] = field(default_factory=list)
    battles: int = 0
    campaigns: int = 0
    cycles: int = 0
    fallen: list[str] = field(default_factory=list)
    stories: list[Chapter] = field(default_factory=list)
    # Keep the two gangs' identities separate even when names recur.
    meetings: dict = field(default_factory=dict)

    @property
    def recruits(self):
        return len(self.hires)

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
            "weapon": favourite(self.weapons)
            or joint_label(joint_weapons(self.weapons)),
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
        f"{ours} faced {theirs} in {len(games)} recorded head-to-head battles. Your record was {score['win']} won, {score['loss']} lost and {score['draw']} drawn.",
        {"gang": ours, "rival": theirs, "wins": score["win"], "losses": score["loss"]},
        tuple((day.strftime("%d %b"), outcome.title()) for day, outcome in games[-3:]),
        "The regular",
        edition,
        "comeback" if comeback else "feud",
        record_note=f"{len(games)} battles",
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
    detail = "Your records span both N23 and N26."
    if variant == "loyal":
        rosters = sorted(old.rosters + new.rosters)
        if all(house_name(h) == a for _, _, h in rosters):
            detail = f"From {rosters[0][1]} to {rosters[-1][1]}, every gang you founded flew {a} colours."
        else:
            detail = f"{a} was your first choice in both editions, with {old.houses[a]} gangs in N23 and {new.houses[a]} in N26."
    elif variant == "change":
        detail = f"Your favourite House changed from {a} in N23 to {b} in N26."
    if before["weapon"] == after["weapon"] and before["weapon"] in WEAPONS.values():
        detail += f" Your signature weapon stayed the same too. The {before['weapon']}."
    return Chapter(
        "bridge",
        "Changing of the guard",
        title,
        detail,
        fields,
        reputation=title if variant != "bridge" else "",
        variant=variant,
        record_note=f"{a} → {b}"
        if variant == "change"
        else a
        if variant == "loyal"
        else "",
    )


def crew_chapter(years):
    hires = sorted(
        ((y.edition, hire) for y in years for hire in y.hires),
        key=lambda row: row[1].created,
    )
    if len(hires) < 2:
        return None

    # Profile IDs are local to the edition. Two profiles with the same label
    # can have very different rules, even within one pack.
    profiles = Counter((ed, h.profile_id) for ed, h in hires)
    days = Counter(timezone.localdate(h.created) for _, h in hires)
    busiest, peak = days.most_common(1)[0]
    busiest_note = (
        f" You signed {peak} fighters on {busiest:%d %B} alone." if peak >= 3 else ""
    )
    leader = favourite(profiles)
    if leader:
        matched = [h for ed, h in hires if (ed, h.profile_id) == leader]
        label = matched[0].profile
        count = len(matched)
        return Chapter(
            "crew",
            "New blood",
            label,
            f"You signed {count} fighters with this profile in {leader[0]}, more than any other profile across your gangs.{busiest_note}",
            {"count": count, "profile": label},
            tuple(
                (timezone.localdate(h.created).strftime("%d %b"), h.name or label)
                for h in matched[:3]
            ),
            reputation="The specialist",
            variant="specialist",
            record_note=f"{count} recruits",
        )
    if len(profiles) >= 3:
        labels = {(ed, h.profile_id): h.profile for ed, h in hires}
        return Chapter(
            "crew",
            "New blood",
            f"{len(profiles)} profiles",
            f"You recruited {len(hires)} fighters across {len(profiles)} different fighter profiles this year.{busiest_note}",
            {"profiles": len(profiles), "count": len(hires)},
            tuple(
                (f"×{count}", f"{labels[key]} · {key[0]}")
                for key, count in profiles.most_common(3)
            ),
            reputation="The talent scout",
            variant="variety",
            record_note=f"{len(hires)} recruits",
        )
    if peak >= 3:
        day = busiest.strftime("%d %B")
        return Chapter(
            "crew",
            "New blood",
            day,
            f"You signed {peak} fighters in a single day. That was your busiest day for recruiting this year.",
            {"count": peak, "day": day},
            tuple(
                (d.strftime("%d %b"), f"{n} recruits" if n != 1 else "1 recruit")
                for d, n in days.most_common(3)
            ),
            reputation="The recruiter",
            variant="surge",
            record_note=f"{peak} recruits",
        )
    return None


def closing_award(stories):
    """Select a title by evidence, independently of the reading order."""
    by_art = {c.art: c for c in stories}
    bridge = by_art.get("bridge")
    if bridge and bridge.reputation:
        return bridge
    for art, title in (
        ("roll", "The high roller"),
        ("feud", "The regular"),
        ("veteran", "The survivor"),
        ("fighter", "The mentor"),
        ("campaign", "The campaigner"),
        ("post", "The trader"),
    ):
        if story := by_art.get(art):
            return replace(
                story,
                reputation=title,
                detail=f"{story.headline} · {story.detail}"
                if art != "feud"
                else story.detail,
            )

    weapon = by_art.get("armoury")
    purchase = by_art.get("purchase")
    if weapon and purchase:
        return replace(
            weapon,
            reputation="The quartermaster",
            detail=f"{weapon.detail} Your biggest purchase in N26 was {purchase.headline} for {purchase.fields['credits']} credits.",
        )
    for art in ("house", "crew", "armoury", "purchase", "scribe"):
        if story := by_art.get(art):
            if story.variant == "specialist":
                return replace(story, detail=f"{story.headline} · {story.detail}")
            return story
    return None


def chapters(years):
    rosters = sorted(
        (day, y.edition, name, house_name(h))
        for y in years
        for day, name, h in y.rosters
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
        founded, edition, first, first_house = rosters[0]
        yield Chapter(
            "scribe",
            "The muster",
            first,
            f"On {timezone.localdate(founded):%d %B}, you founded {first} with {first_house}."
            + (
                f" That was the first of {len(rosters)} gangs this year."
                if len(rosters) > 1
                else ""
            ),
            {"list": first, "house": first_house, "lists": len(rosters)},
            tuple(
                (timezone.localdate(day).strftime("%d %b"), f"{name} · {ed}")
                for day, ed, name, _ in rosters[1:4]
            ),
            "The founder",
            edition,
            record_note=timezone.localdate(founded).strftime("%d %b"),
        )
    if crew := crew_chapter(years):
        yield crew
    if house and houses[house] >= 2:
        yield Chapter(
            "house",
            "Your allegiance",
            house,
            f"You chose {house} for {houses[house]} of your {len(rosters)} new gangs.",
            {"house": house},
            reputation="The loyalist",
            record_note=f"{houses[house]} of {len(rosters)} gangs",
        )
    weapon = favourite(weapons)
    if weapon and weapons[weapon] >= 2:
        yield Chapter(
            "armoury",
            "Signature weapon",
            weapon,
            f"You armed {weapons[weapon]} different fighters with the {weapon}.",
            {"weapon": weapon, "fighters": weapons[weapon]},
            reputation="The collector",
            record_note=f"{weapons[weapon]} fighters",
        )
    elif not weapon and (tied := joint_weapons(weapons)):
        peak = weapons[tied[0]]
        names = joint_label(tied)
        yield Chapter(
            "armoury",
            "Signature weapons",
            names,
            f"{names} tied for first place. You gave each weapon to {peak} different fighters.",
            {"weapons": names, "fighters": peak},
            tuple((f"×{peak}", name) for name in tied) if len(tied) > 2 else (),
            reputation="The armourer",
            variant="tied",
            record_note=f"{peak} fighters each",
        )
    if len(years) == 2:
        yield transition(*years)
    for y in years:
        yield from y.stories
    if rival := rivalry(years):
        yield rival
    battles = sum(y.battles for y in years)
    if battles >= 2:
        yield Chapter(
            "campaign",
            "The long campaign",
            f"{battles} battles",
            "Every battle here ended in a win, a loss or a draw.",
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
            variant="campaign"
            if any(y.edition == "N26" and y.battles for y in years)
            else "classic_campaign",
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

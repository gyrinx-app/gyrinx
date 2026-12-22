"""Use shared Wrapped types, sample fields and presentation for the staff gallery.

Build fictional year files without player records or editorial overrides.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime

from django.http import Http404
from django.urls import reverse

from gyrinx.site.wrapped_messages import SAMPLES
from gyrinx.site.wrapped_reader import artwork, reader_props
from gyrinx.wrapped import Chapter, Hire, Year, chapters, closing_award


def _day(month):
    return datetime(2026, month, 12, 12, tzinfo=UTC)


def _crew(profiles):
    return [
        Hire(_day(4), profile, profile, name)
        for profile, name in zip(
            profiles, ("Mercy", "Flint", "Ash", "Nine"), strict=True
        )
    ]


def _samples():
    first = (_day(1), "The Sump Saints", "Escher")
    second = (_day(8), "Night Shift", "Orlock")
    gun = Counter({"Plasma gun": 4})
    tied = Counter({"Lasgun": 3, "Autogun": 3})
    recruits = _crew(["Little Sister"] * 4)
    variety = _crew(["Road Sergeant", "Gunner", "Wrecker", "Arms Master"])
    rival = (1, 2, "The Sump Saints", "Iron Widows")
    games = [
        (_day(i).date(), result)
        for i, result in enumerate(("loss", "win", "loss", "loss", "win"), 1)
    ]

    # Edition-specific observations arrive as chapters from each data reader.
    def story(key, title, headline, detail, edition="N26", art=None, **kwargs):
        return Chapter(
            art or key,
            title,
            headline,
            detail,
            dict(SAMPLES[key]),
            edition=edition,
            variant=key,
            **kwargs,
        )

    classic = story(
        "fighter",
        "Most improved",
        "Mercy Nine",
        "4 advancements for 22 XP with The Sump Saints.",
        "N23",
        record_note="4 advancements · 22 XP",
    )
    modern = story(
        "progress",
        "Most improved",
        "Mercy Nine",
        "2 completed advancements with Sump Saints.",
        art="fighter",
        record_note="2 advancements",
    )

    def veteran(edition):
        return story(
            "veteran",
            "Built different",
            "Ratchet",
            "3 lasting injuries this year with The Sump Saints.",
            edition,
            record_note="3 lasting injuries",
        )

    post = story(
        "post",
        "Trading Post",
        "3 visits",
        "Your gangs spent 330 credits on items they still hold from those visits.",
        record_note="330 credits",
    )
    purchase = story(
        "purchase",
        "The armoury",
        "Plasma gun",
        "Night Shift paid 125 credits. Your most expensive weapon or piece of wargear still on the books.",
        reputation="The outfitter",
        record_note="125 credits",
    )
    roll = story(
        "roll", "Against the odds", "6 on D6", "Your unmodified roll on 12 May."
    )
    return {
        "empty": [],
        "archive": [],
        "starter": [Year("N23", rosters=[first])],
        "classic": [
            Year(
                "N23",
                rosters=[first, (_day(2), "Underbridge", "Escher")],
                weapons=gun,
                hires=recruits,
                battles=5,
                meetings={rival: games},
                stories=[classic, veteran("N23")],
                fallen=["Vesper", "Little Jack", "Old Sawtooth"],
            )
        ],
        "modern": [
            Year(
                "N26",
                rosters=[second, (_day(9), "The Sump Saints", "Escher")],
                hires=variety,
                weapons=tied,
                battles=7,
                cycles=3,
                stories=[modern, veteran("N26"), purchase, post, roll],
            )
        ],
        "loyal": [
            Year(
                "N23",
                rosters=[first],
                hires=recruits,
                weapons=gun,
                stories=[classic],
                battles=5,
                meetings={rival: games},
            ),
            Year(
                "N26",
                rosters=[(_day(9), "Night Shift", "Escher")],
                stories=[purchase, post, roll],
                battles=2,
                fallen=["Tin", "Ash", "Crow"],
            ),
        ],
        "change": [Year("N23", rosters=[first]), Year("N26", rosters=[second])],
        "habit": [Year("N23", weapons=gun), Year("N26", weapons=gun)],
        "bridge": [Year("N23", battles=1), Year("N26", battles=1)],
        "specialist": [Year("N23", hires=recruits)],
        "variety": [Year("N26", hires=variety)],
        "surge": [Year("N26", hires=_crew(["Gunner", "Wrecker"] * 2))],
        "collector": [Year("N23", weapons=gun)],
        "armourer": [Year("N26", weapons=tied)],
        "quartermaster": [Year("N26", weapons=gun, stories=[purchase])],
        "mentor": [Year("N23", stories=[classic])],
        "survivor": [Year("N26", stories=[veteran("N26")])],
        "trader": [Year("N26", stories=[post])],
        "outfitter": [Year("N26", stories=[purchase])],
        "rival": [
            Year(
                "N26",
                battles=5,
                meetings={
                    rival: games[:3]
                    + [(_day(4).date(), "win"), (_day(5).date(), "loss")]
                },
            )
        ],
        "campaign": [Year("N23", battles=5)],
        "fallen": [Year("N23", fallen=["Nine"])],
    }


def _url(case):
    return reverse("designsystem:wrapped_preview", args=[case])


def preview(case):
    samples = _samples()
    if case not in samples:
        raise Http404
    years = samples[case]
    stories = list(chapters(years))
    archive = case == "archive"
    props = reader_props(
        years,
        stories,
        {},
        username="Sable",
        year=2025 if archive else 2026,
        other=2026 if archive else 2025,
        alternate=_url("classic" if archive else "archive"),
        home=reverse("designsystem:wrapped"),
        create=_url("starter"),
    )
    return {"file": props, "chapters": stories, "theme": ""}


LABELS = {
    "specialist": "Favourite profile",
    "variety": "Range of profiles",
    "surge": "Busiest day",
    "armoury": "One favourite",
    "tied": "Joint favourites",
    "loyal": "Same House",
    "change": "Different Houses",
    "habit": "Same weapon",
    "bridge": "Side by side",
    "feud": "Rivalry",
    "comeback": "Comeback",
    "classic_campaign": "N23",
    "campaign": "With N26 battles",
}


@dataclass
class Plate:
    art: str
    title: str
    links: dict[str, str] = field(default_factory=dict)

    @property
    def image(self):
        return artwork(self.art)


def gallery():
    cover = Plate("cover", "Opening")
    plates = {"cover": cover}
    records = {}
    for case, label in (
        ("starter", "One gang"),
        ("classic", "N23"),
        ("modern", "N26"),
        ("loyal", "Both editions"),
        ("empty", "Empty year"),
        ("archive", "Empty archive"),
    ):
        cover.links[label] = _url(case)
    for case, years in _samples().items():
        if not years:
            continue
        stories = list(chapters(years))
        for chapter in stories:
            plate = plates.setdefault(chapter.art, Plate(chapter.art, chapter.title))
            key = chapter.variant or chapter.art
            label = LABELS.get(key, chapter.edition or "Open story")
            plate.links.setdefault(label, f"{_url(case)}#{chapter.anchor}")
        award = closing_award(stories)
        records.setdefault(
            award.reputation if award else "Without a title", _url(case) + "#record"
        )
    return [
        *plates.values(),
        Plate("gyrinx", "Closing record", dict(sorted(records.items()))),
    ]

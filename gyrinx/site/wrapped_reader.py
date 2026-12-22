"""Shared presentation for player files and the staff gallery."""

from django.core.exceptions import ValidationError
from django.templatetags.static import static

from gyrinx.site.wrapped_messages import DEFAULTS, WrappedMessage
from gyrinx.wrapped import closing_award

# Keep the question visible independently of the timed, in-character transmission.
QUESTIONS = {
    "specialist": "Which fighter profile did you recruit most often?",
    "variety": "How many different fighter profiles did you recruit?",
    "surge": "When did you recruit the most fighters in a single day?",
    "tied": "Which weapons tied for first place across your fighters?",
    "scribe": "Which gang did you create first this year?",
    "house": "Which House did you choose most often when starting a gang?",
    "armoury": "Which weapon did you give to the most fighters?",
    "bridge": "What changed between your N23 and N26 gangs, and what stayed the same?",
    "fighter": "Which fighter earned the most advancements this year?",
    "veteran": "Which fighter survived the most lasting injuries this year?",
    "feud": "Which rival did one of your gangs face most often in head-to-head battles?",
    "memorial": "Who did your gangs lose this year?",
    "campaign": "How many battles did your gangs finish with a win, loss or draw?",
    "post": "How often did your gangs visit the Trading Post, and what did they spend on the gear they kept?",
    "purchase": "Which weapon or piece of wargear still on your books cost the most?",
    "roll": "When did every die come up six in a campaign roll?",
}


def artwork(key):
    return static(f"platform/img/wrapped/{key}.webp")


def reader_props(
    years, stories, records, *, username, year, other, alternate, home, create
):
    def transmission(key, **fields):
        row = records.get(key)
        if row:
            try:
                row.clean()
            except ValidationError:
                row = None
        if not row:
            row = WrappedMessage(category=key, **DEFAULTS[key])
        return {
            "speaker": row.speaker,
            "intro": row.introduction,
            "message": row.render({"year": year, **fields}),
        }

    both = len(years) == 2
    edition = " + ".join(y.edition for y in years)
    bridge = next((c for c in stories if c.art == "bridge"), None)
    award = closing_award(stories)
    loyal = bridge and bridge.variant == "loyal"
    totals = [
        ("Gang records", sum(len(y.rosters) for y in years)),
        ("Fighters recruited", sum(y.recruits for y in years)),
        ("Battles fought", sum(y.battles for y in years)),
        ("Campaigns joined", sum(y.campaigns for y in years)),
        ("Fighters lost", sum(len(y.fallen) for y in years)),
    ]

    if both:
        opening = transmission("both", player=username)
    elif not years:
        opening = transmission("empty", player=username)
    elif len(years[0].rosters) == 1:
        opening = transmission("starter")
    else:
        opening = transmission("cover", player=username)
    return {
        "year": year,
        "other": other,
        "alternate": alternate,
        "edition": edition,
        "home": home,
        "create": create,
        "player": username,
        "reputation": award.reputation if award else "",
        "reason": award.detail if award else "",
        "totals": [[label, value] for label, value in totals if value],
        "opening": opening,
        "closing": transmission(
            "loyal_end" if loyal else "gyrinx",
            player=username,
            next_year=year + 1,
            house=years[0].summary()["house"] if loyal else "",
        ),
        "cover": artwork("cover"),
        "cat": artwork("gyrinx"),
        "comparison": [y.summary() for y in years] if both else [],
        "chapters": [
            {
                "id": c.anchor,
                "art": c.art,
                "image": artwork(c.art),
                "edition": c.edition,
                "title": c.title,
                "question": QUESTIONS[c.variant if c.variant in QUESTIONS else c.art],
                "recordNote": c.record_note,
                "headline": c.headline,
                "detail": c.detail,
                "entries": c.entries,
                "transmission": transmission(c.variant or c.art, **c.fields),
            }
            for c in stories
        ],
    }

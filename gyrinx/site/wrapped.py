"""Serve one private, read-only year file across both editions."""

from datetime import date

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from gyrinx.editions import N26, remembered_edition
from gyrinx.site.flags import requires_flag
from gyrinx.site.wrapped_messages import DEFAULTS, WrappedMessage
from gyrinx.wrapped import chapters, closing_award
from n23.core.wrapped import observations as classic_year
from n26.wrapped import observations as modern_year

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


@never_cache
@login_required
@requires_flag("wrapped")
@require_safe
def wrapped(request, year):
    today = timezone.localdate()
    if year not in (today.year, today.year - 1):
        raise Http404
    through = today if year == today.year else date(year, 12, 31)
    years = [
        record
        for read in (classic_year, modern_year)
        if (record := read(request.user, through)).active
    ]
    stories = list(chapters(years))
    records = {row.category: row for row in WrappedMessage.objects.all()}
    username = request.user.username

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
    other = today.year - int(year == today.year)

    def artwork(key):
        return static(f"platform/img/wrapped/{key}.webp")

    if both:
        opening = transmission("both", player=username)
    elif not years:
        opening = transmission("empty", player=username)
    elif len(years[0].rosters) == 1:
        opening = transmission("starter")
    else:
        opening = transmission("cover", player=username)
    props = {
        "year": year,
        "other": other,
        "alternate": reverse("wrapped", args=[other]),
        "edition": edition,
        "home": reverse(
            "n26-dashboard" if remembered_edition(request) == N26 else "core:index"
        ),
        "create": reverse(
            "n26-create-gang"
            if remembered_edition(request) == N26
            else "core:lists-new"
        ),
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
                "id": f"{c.edition.lower()}-{c.art}" if c.edition else c.art,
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
    # N23 stores its theme in a cookie. The platform and N26 use local storage.
    theme = request.COOKIES.get("theme") if remembered_edition(request) != N26 else None
    return render(
        request,
        "platform/wrapped.html",
        {
            "file": props,
            "chapters": stories,
            "theme": theme if theme in ("light", "dark", "auto") else "",
        },
    )

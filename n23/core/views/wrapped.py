from datetime import date

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from gyrinx.site.flags import requires_flag
from n23.content.models.wrapped import DEFAULTS, WrappedMessage
from n23.core.wrapped import chapters_for


@never_cache
@login_required
@requires_flag("n23-wrapped")
def wrapped(request):
    today = timezone.localdate()
    previous = today.year - 1
    reviewing_previous = request.GET.get("year") == str(previous)
    through = date(previous, 12, 31) if reviewing_previous else today
    chapters = list(chapters_for(request.user, through))
    messages = {row.category: row for row in WrappedMessage.objects.all()}

    def transmission(key, **fields):
        row = messages.get(key)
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
            "message": row.render({"year": through.year, **fields}),
        }

    reputation = next((c.reputation for c in reversed(chapters) if c.reputation), "")
    return render(
        request,
        "core/wrapped.html",
        {
            "today": through,
            "alternate_year": today.year if reviewing_previous else previous,
            "opening": transmission(
                "cover" if chapters else "empty", player=request.user.username
            ),
            "closing": transmission(
                "gyrinx", player=request.user.username, next_year=through.year + 1
            ),
            "chapters": chapters,
            "stories": [
                (
                    chapter,
                    transmission(
                        "comeback" if chapter.comeback else chapter.art,
                        **chapter.fields,
                    ),
                )
                for chapter in chapters
            ],
            "reputation": reputation,
        },
    )

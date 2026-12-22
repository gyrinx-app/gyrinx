"""Serve one private, read-only year file across both editions."""

from datetime import date

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from gyrinx.editions import N26, remembered_edition
from gyrinx.site.flags import requires_flag
from gyrinx.site.wrapped_messages import WrappedMessage
from gyrinx.site.wrapped_reader import reader_props
from gyrinx.wrapped import chapters
from n23.core.wrapped import observations as classic_year
from n26.wrapped import observations as modern_year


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
    other = today.year - int(year == today.year)
    modern = remembered_edition(request) == N26
    props = reader_props(
        years,
        stories,
        records,
        username=request.user.username,
        year=year,
        other=other,
        alternate=reverse("wrapped", args=[other]),
        home=reverse("n26-dashboard" if modern else "core:index"),
        create=reverse("n26-create-gang" if modern else "core:lists-new"),
    )
    # N23 stores its theme in a cookie. The platform and N26 use local storage.
    theme = request.COOKIES.get("theme") if not modern else None
    return render(
        request,
        "platform/wrapped.html",
        {
            "file": props,
            "chapters": stories,
            "theme": theme if theme in ("light", "dark", "auto") else "",
        },
    )

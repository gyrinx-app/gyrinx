"""A view may return an HTTP response. This rule does not scan views."""

from django.shortcuts import redirect, render


def edit_fighter(request, fighter_id):
    if fighter_id:
        return redirect("core:index")
    return render(request, "page.html")

"""A view may return an HTTP response. This rule does not scan views."""

from django.shortcuts import redirect, render


def create_gang(request):
    if request.method == "POST":
        return redirect("n26:gangs")
    return render(request, "page.html")

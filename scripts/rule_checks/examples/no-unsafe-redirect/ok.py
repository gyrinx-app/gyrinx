"""Redirects this rule does not own. scripts/lint_ast.sh requires no matches."""

from django.http import HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse

from gyrinx.http import get_return_url, safe_redirect


def validated(request):
    return safe_redirect(request, request.GET.get("next"), fallback_url="/")


def named(request):
    return redirect("core:lists")


def reversed_path():
    return HttpResponseRedirect(reverse("core:lists"))


def trusted_query(request, here):
    return redirect(f"{here}?hire={request.POST.get('hire', '')}")


def stored_return(request):
    return redirect(get_return_url(request, "/"))


def stored_name(request):
    url = request.GET.get("next")
    return redirect(url)


def keyword_named():
    return redirect(to="core:lists")


class View:
    def get(self):
        return safe_redirect(
            self.request, self.request.GET.get("next"), fallback_url="/"
        )

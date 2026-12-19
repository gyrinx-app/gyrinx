"""Redirects this rule owns. scripts/lint_ast.sh requires matches."""

from django.http import HttpResponseRedirect
from django.shortcuts import redirect


def get_query(request):
    return redirect(request.GET.get("next"))


def post_query_default(request):
    return redirect(request.POST.get("next", "/"))


def get_item(request):
    return HttpResponseRedirect(request.GET["next"])


def post_item(request):
    return redirect(request.POST["return_url"])


def referer(request):
    return redirect(request.META.get("HTTP_REFERER"))


def fallback_or(request):
    return redirect(request.GET.get("next") or "/")


def keyword_to(request):
    return redirect(to=request.GET.get("next"))


def keyword_redirect_to(request):
    return HttpResponseRedirect(redirect_to=request.POST.get("next"))


class View:
    def get(self):
        return redirect(self.request.GET.get("next"))

    def post(self):
        return HttpResponseRedirect(self.request.POST["return_url"])

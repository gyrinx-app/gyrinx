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

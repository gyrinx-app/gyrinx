"""HTTP responses this rule owns."""

from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import redirect, render
from django.template.response import SimpleTemplateResponse, TemplateResponse

from gyrinx.http import safe_redirect


def handle_http():
    return HttpResponse("ok")


def handle_redirect():
    return redirect("core:index")


def handle_http_redirect():
    return HttpResponseRedirect("/")


def handle_render():
    return render(None, "page.html")


def handle_json():
    return JsonResponse({})


def handle_simple_template():
    return SimpleTemplateResponse("page.html")


def handle_attr():
    from django import http, shortcuts

    return (
        http.HttpResponseRedirect("/"),
        shortcuts.redirect("/"),
        shortcuts.render(None, "page.html"),
        safe_redirect(None, "/"),
    )


class Handler:
    def handle(self) -> HttpResponse:
        return TemplateResponse(None, "page.html")

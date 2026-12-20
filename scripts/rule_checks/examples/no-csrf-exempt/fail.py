"""CSRF disables this rule owns. scripts/lint_ast.sh requires matches."""

import django.views.decorators.csrf as csrf
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.csrf import csrf_exempt as skip_csrf


@csrf_exempt
def save_command(request):
    return request


@skip_csrf
def aliased_command(request):
    return request


@csrf.csrf_exempt
def module_command(request):
    return request


def wrapped(view):
    return csrf_exempt(view)


class CommandView:
    @method_decorator(csrf_exempt, name="dispatch")
    def dispatch(self, request):
        return request

"""CSRF uses this rule does not own. scripts/lint_ast.sh requires no matches."""

from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie


@csrf_protect
def save_command(request):
    return request


@ensure_csrf_cookie
def show_form(request):
    return request


def failure_view_is_exempt(view):
    return getattr(view, "csrf_exempt", False)

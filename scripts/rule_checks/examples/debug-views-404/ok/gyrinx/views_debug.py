from django.conf import settings
from django.http import Http404


def debug_agent_login(request):
    if not settings.DEBUG:
        raise Http404("Debug views are only available in development")
    return None


def debug_design_system(request):
    if settings.DEBUG:
        return None
    else:
        raise Http404("Debug views are only available in development")


def feedback(request):
    return None

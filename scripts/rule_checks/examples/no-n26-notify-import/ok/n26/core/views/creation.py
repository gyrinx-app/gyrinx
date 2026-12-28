"""A local flash helper may be named notify."""

from django.contrib import messages


def flash(request, message, warning=False):
    notify = messages.warning if warning else messages.success
    notify(request, message)

"""A view owns flash messages. This rule does not scan views."""

from django.contrib import messages


def create_gang(request):
    messages.success(request, "Gang founded.")
    return request

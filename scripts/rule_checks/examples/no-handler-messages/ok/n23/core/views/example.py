"""A view owns flash messages. This rule does not scan views."""

from django.contrib import messages

from gyrinx import messages as flash_messages


def edit_fighter(request):
    messages.success(request, "Fighter updated.")
    flash_messages.info(request, "No changes were needed.")
    return request

"""Flash-message uses this rule owns."""

import django.contrib.messages
import django.contrib.messages as flash
from django.contrib import messages
from django.contrib.messages import success

from gyrinx import messages as flash_messages


def handle_import(request, text):
    messages.success(request, text)


def handle_from_module(request, text):
    success(request, text)


def handle_alias(request, text):
    flash.error(request, text)


def handle_dotted(request, text):
    django.contrib.messages.warning(request, text)


def handle_gyrinx_alias(request, text):
    flash_messages.success(request, text)


def handle_positional(messages, fighter):
    return fighter


def handle_keyword(*, messages):
    return messages


class Handler:
    def handle(self, messages):
        return messages


def handle_body(*, fighter):
    messages = fighter
    return messages


def handle_self(self):
    return self.messages

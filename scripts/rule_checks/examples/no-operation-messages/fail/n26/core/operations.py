"""Flash-message uses this rule owns."""

import django.contrib.messages
import django.contrib.messages as flash
from django.contrib import messages
from django.contrib.messages import success


def hire_import(request, text):
    messages.success(request, text)


def hire_from_module(request, text):
    success(request, text)


def hire_alias(request, text):
    flash.error(request, text)


def hire_dotted(request, text):
    django.contrib.messages.warning(request, text)


def hire_positional(messages, gang):
    return gang


def hire_keyword(*, messages):
    return messages


class Operation:
    def hire(self, messages):
        return messages


def hire_body(*, gang):
    messages = gang
    return messages


def hire_self(self):
    return self.messages

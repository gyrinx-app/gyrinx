"""Tests for the navbar unread-count badge and its context processor."""

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.urls import reverse

from gyrinx.context_processors import notifications as notifications_cp
from gyrinx.site.models import notify


def inbox_links(client):
    page = BeautifulSoup(client.get(reverse("core:index")).content, "html.parser")
    return page.find_all("a", href=reverse("core:notifications"))


@pytest.mark.django_db
def test_context_processor_anonymous_is_zero():
    request = RequestFactory().get("/")
    request.user = AnonymousUser()
    assert notifications_cp(request) == {"unread_notification_count": 0}


@pytest.mark.django_db
def test_context_processor_counts_active_unread(user):
    notify(recipient=user, subject="a")
    notify(recipient=user, subject="b")
    read = notify(recipient=user, subject="read")
    read.mark_read()
    archived = notify(recipient=user, subject="archived")
    archived.archive()

    request = RequestFactory().get("/")
    request.user = user
    assert notifications_cp(request) == {"unread_notification_count": 2}


@pytest.mark.django_db
def test_context_processor_scoped_to_user(user, make_user):
    other = make_user("other", "password")
    notify(recipient=other, subject="theirs")
    notify(recipient=user, subject="mine")

    request = RequestFactory().get("/")
    request.user = user
    assert notifications_cp(request)["unread_notification_count"] == 1


@pytest.mark.django_db
def test_inbox_links_show_the_unread_count(client, user):
    client.force_login(user)
    client.cookies["edition"] = "n23"
    clear = [link.get_text(" ", strip=True) for link in inbox_links(client)]
    assert clear
    assert [text for text in clear if any(char.isdigit() for char in text)] == []

    notify(recipient=user, subject="ping")
    unread = [link.get_text(" ", strip=True) for link in inbox_links(client)]
    assert unread
    assert all("1" in text.split() for text in unread), unread


@pytest.mark.django_db
def test_anonymous_homepage_has_no_inbox_link(client, user):
    notify(recipient=user, subject="ping")
    assert inbox_links(client) == []

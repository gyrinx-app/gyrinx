"""Custom error pages name the status, and a 500 shows one reportable id."""

import re

import pytest
from bs4 import BeautifulSoup
from django.test import RequestFactory, override_settings
from django.urls import reverse

from gyrinx.pages.views import error_500

pytestmark = pytest.mark.django_db

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


@pytest.mark.parametrize(
    ("url_name", "status", "heading"),
    [
        ("error_400", 400, "Bad Request"),
        ("error_403", 403, "Forbidden"),
        ("error_404", 404, "Page not found"),
        ("error_500", 500, "Server Error"),
    ],
)
def test_named_error_urls_render_that_status(client, url_name, status, heading):
    response = client.get(reverse(url_name))
    document = BeautifulSoup(response.content, "html.parser")

    assert response.status_code == status
    assert document.h1.get_text(strip=True) == str(status)
    assert document.h2.get_text(strip=True) == heading


@override_settings(DEBUG=False)
def test_an_unknown_url_renders_the_custom_404(client):
    response = client.get("/this-page-definitely-does-not-exist/")
    document = BeautifulSoup(response.content, "html.parser")
    heading = document.find(
        "h2", string=lambda text: text and text.strip() == "Page not found"
    )
    # The site nav also has a Home link. The recovery link sits with the heading.
    assert heading is not None
    panel = heading.find_parent("div")

    assert response.status_code == 404
    assert panel.find("h1").get_text(strip=True) == "404"
    joke = panel.select_one('[data-test-id="the-joke"]')
    assert joke is not None
    assert joke.get_text(strip=True)
    home = [link for link in panel.find_all("a") if link.get_text(strip=True) == "Home"]
    assert len(home) == 1


@pytest.mark.parametrize(
    "existing_id",
    [None, "11111111-2222-4333-8444-555555555555"],
)
def test_the_500_page_shows_one_reportable_error_id(existing_id):
    """A fresh request gets one id. A request that already has one keeps it."""
    request = RequestFactory().get("/")
    if existing_id is not None:
        request._security_error_id = existing_id

    body = error_500(request).content.decode()
    ids = _UUID.findall(body)

    assert len(ids) == 1
    if existing_id is not None:
        assert ids == [existing_id]
    assert f"<code>{ids[0]}</code>" in body
    assert "Please include this ID when reporting the issue" in body
    assert "<!DOCTYPE html>" in body

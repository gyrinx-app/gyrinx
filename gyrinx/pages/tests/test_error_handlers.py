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

    assert response.status_code == 404
    assert document.h1.get_text(strip=True) == "404"
    assert document.h2.get_text(strip=True) == "Page not found"
    joke = document.select_one('[data-test-id="the-joke"]')
    assert joke is not None
    assert joke.get_text(strip=True)
    assert any(link.get_text(strip=True) == "Home" for link in document.find_all("a"))


def test_the_500_page_shows_one_correlated_error_id():
    """The page quotes the id already on the request, once, in its own document."""
    request = RequestFactory().get("/")
    request._security_error_id = "11111111-2222-4333-8444-555555555555"

    body = error_500(request).content.decode()

    assert _UUID.findall(body) == ["11111111-2222-4333-8444-555555555555"]
    assert "<code>11111111-2222-4333-8444-555555555555</code>" in body
    assert "Please include this ID when reporting the issue" in body
    assert "<!DOCTYPE html>" in body
    assert "n26-site-nav" not in body

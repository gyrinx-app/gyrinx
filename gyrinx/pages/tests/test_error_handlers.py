import re

import pytest
from bs4 import BeautifulSoup
from django.test import RequestFactory, override_settings
from django.urls import reverse

from gyrinx.pages.views import error_500

pytestmark = pytest.mark.django_db

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


@pytest.mark.parametrize(
    ("url_name", "status"),
    [
        ("error_400", 400),
        ("error_403", 403),
        ("error_404", 404),
        ("error_500", 500),
    ],
)
def test_named_error_urls_return_that_status(client, url_name, status):
    response = client.get(reverse(url_name))
    document = BeautifulSoup(response.content, "html.parser")

    assert response.status_code == status
    assert document.h1.get_text(strip=True) == str(status)


@override_settings(DEBUG=False)
def test_an_unknown_url_renders_the_custom_404(client):
    response = client.get("/this-page-definitely-does-not-exist/")
    joke = BeautifulSoup(response.content, "html.parser").select_one(
        '[data-test-id="the-joke"]'
    )

    assert response.status_code == 404
    assert joke is not None
    assert joke.get_text(strip=True)


@pytest.mark.parametrize(
    "existing_id",
    [None, "11111111-2222-4333-8444-555555555555"],
)
def test_the_500_page_shows_one_error_id(existing_id):
    request = RequestFactory().get("/")
    if existing_id is not None:
        request._security_error_id = existing_id

    ids = _UUID.findall(error_500(request).content.decode())

    assert len(ids) == 1
    if existing_id is not None:
        assert ids == [existing_id]

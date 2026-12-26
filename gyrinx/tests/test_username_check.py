from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import Mock

import pytest
from bs4 import BeautifulSoup
from django.core.cache import cache
from django.db import connections
from django.test import Client
from django.urls import reverse
from django_recaptcha.client import RecaptchaResponse

from gyrinx.accounts import username_check
from gyrinx.accounts.models import UsernameCheckBudget

pytestmark = pytest.mark.django_db


def test_homepage_only_offers_check_for_open_anonymous_registration(
    client, settings, user
):
    def card():
        html = client.get("/").content
        return BeautifulSoup(html, "html.parser").select_one(
            "form[data-username-check]"
        )

    settings.ACCOUNT_ALLOW_SIGNUPS = True
    form = card()
    assert form["action"] == reverse("check-username")
    assert form["method"] == "post"
    assert form["data-signup"] == reverse("account_signup")
    assert form.select_one('input[name="csrfmiddlewaretoken"]')
    assert form.select_one('input[name="username"][required]')
    assert not form.select_one('input[type="password"]')
    settings.ACCOUNT_ALLOW_SIGNUPS = False
    assert card() is None
    settings.ACCOUNT_ALLOW_SIGNUPS = True
    client.force_login(user)
    assert card() is None


@pytest.mark.django_db(transaction=True)
def test_parallel_attempts_share_one_budget():
    start = Barrier(8)

    def consume(_):
        try:
            start.wait(timeout=10)
            return username_check._consume("test-network")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=8) as pool:
        waits = list(pool.map(consume, range(8)))
    assert waits.count(0) == username_check.BURST
    assert UsernameCheckBudget.objects.filter(network="test-network").count() == 1


@pytest.fixture
def verify(monkeypatch, settings):
    settings.RECAPTCHA_PRIVATE_KEY = "test"
    settings.RECAPTCHA_REQUIRED_SCORE = 0.5
    submit = Mock(
        return_value=RecaptchaResponse(
            True,
            action="check_username",
            extra_data={"hostname": "testserver", "score": 0.9},
        )
    )
    monkeypatch.setattr(username_check.client, "submit", submit)
    yield submit
    for network in UsernameCheckBudget.objects.values_list("network", flat=True):
        cache.delete(f"username-check:{network}")


def check(client, name="NewGanger", **kwargs):
    return client.post(
        reverse("check-username"),
        {"username": name, "token": "proof"},
        HTTP_ACCEPT="application/json",
        **kwargs,
    )


def test_availability_matches_registration(client, user, verify):
    assert check(client).json() == {"available": True}
    for name in (user.username.swapcase(), "admin", "bad@name", "", "a" * 151):
        response = check(client, name)
        assert response.json() == {"available": False}
        assert "no-store" in response.headers["Cache-Control"]


def test_post_only_with_csrf_and_open_registration(client, settings, verify):
    assert client.get(reverse("check-username")).status_code == 405
    assert check(Client(enforce_csrf_checks=True)).status_code == 403
    settings.ACCOUNT_ALLOW_SIGNUPS = False
    assert check(client).status_code == 403
    verify.assert_not_called()


def test_bot_checks_precede_user_lookup(client, verify, monkeypatch):
    lookup = Mock()
    monkeypatch.setattr(username_check, "SignupForm", lookup)
    proof = verify.return_value
    for field, value in [
        ("is_valid", False),
        ("action", "signup"),
        ("extra_data", {"score": 1, "hostname": "elsewhere"}),
        ("extra_data", {"score": 0.1, "hostname": "testserver"}),
    ]:
        with monkeypatch.context() as patch:
            patch.setattr(proof, field, value)
            assert check(client).status_code == 403
    verify.side_effect = TimeoutError
    assert check(client).status_code == 503
    assert client.post(reverse("check-username"), {"username": "a"}).status_code == 403
    lookup.assert_not_called()


def test_limit_shared_across_workers_and_refills(
    client, verify, settings, django_assert_num_queries, monkeypatch
):
    settings.TRUSTED_X_FORWARDED_FOR_HOPS = 2
    for i in range(6):
        assert (
            check(
                client, HTTP_X_FORWARDED_FOR=f"192.0.2.{i}, 2001:db8::{i}, 10.0.0.1"
            ).status_code
            == 200
        )
    opts = {"HTTP_X_FORWARDED_FOR": "2001:db8::7, 10.0.0.1"}
    response = check(client, **opts)
    assert response.status_code == 429
    assert 0 < int(response["Retry-After"]) <= 120
    later = username_check.timezone.now() + timedelta(seconds=30)
    with monkeypatch.context() as patch, django_assert_num_queries(0):
        patch.setattr(username_check.timezone, "now", lambda: later)
        retry = check(client, **opts)
        assert retry.status_code == 429
        assert int(retry["Retry-After"]) == int(response["Retry-After"]) - 30
    bucket = UsernameCheckBudget.objects.get()
    cache.delete(f"username-check:{bucket.pk}")
    assert check(client, **opts).status_code == 429
    assert verify.call_count == 6
    assert check(client, REMOTE_ADDR="192.0.2.44").status_code == 200
    cache.delete(f"username-check:{bucket.pk}")
    bucket.full_at -= timedelta(seconds=121)
    bucket.save()
    assert check(client, **opts).status_code == 200
    assert check(client, **opts).status_code == 429

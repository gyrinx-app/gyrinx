"""Signup refuses an account until the terms checkbox is posted.

The rendered checkbox and the Terms of Use link live in
``gyrinx/tests/test_account_refresh.py``.
"""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from django.utils import timezone


def _ignore_captcha(monkeypatch):
    monkeypatch.setattr(
        "django_recaptcha.fields.ReCaptchaField.validate",
        lambda self, value: True,
    )


def _signup(monkeypatch, **extra):
    _ignore_captcha(monkeypatch)
    data = {
        "username": "testuser",
        "email": "test@example.com",
        "password1": "complex_password_123!",
        "password2": "complex_password_123!",
        "captcha": "dummy",
        **extra,
    }
    return Client().post(reverse("account_signup"), data, follow=True)


@pytest.mark.django_db
def test_signup_requires_tos_agreement(monkeypatch):
    response = _signup(monkeypatch)
    assert get_user_model().objects.filter(username="testuser").count() == 0
    assert "tos_agreement" in response.context["form"].errors


@pytest.mark.django_db
def test_signup_with_tos_agreement_creates_profile(monkeypatch):
    before_signup = timezone.now()
    _signup(monkeypatch, tos_agreement="on")
    agreed_at = get_user_model().objects.get(username="testuser").profile.tos_agreed_at
    assert agreed_at is not None
    assert before_signup <= agreed_at <= timezone.now()

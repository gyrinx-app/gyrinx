"""The login form rejects a bad password and accepts the right one.

The form adds a captcha field on top of allauth. These tests bypass captcha
so a captcha failure cannot stand in for the credential check.
"""

import pytest
from django.urls import reverse


def _pass_captcha(monkeypatch):
    monkeypatch.setattr(
        "django_recaptcha.fields.ReCaptchaField.validate",
        lambda self, value: True,
    )


def _post_login(client, username, password):
    return client.post(
        reverse("account_login"),
        {"login": username, "password": password, "captcha": "dummy"},
    )


@pytest.mark.django_db
def test_wrong_password_stays_signed_out_and_shows_the_form_error(
    monkeypatch, client, user
):
    """A wrong password must not open a session, and the form error must be on the page."""
    _pass_captcha(monkeypatch)

    response = _post_login(client, user.username, "not-the-password")

    assert response.status_code == 200
    assert "_auth_user_id" not in client.session
    form = response.context["form"]
    assert form.errors
    assert "captcha" not in form.errors
    body = response.content.decode()
    assert any(
        message in body for messages in form.errors.values() for message in messages
    )


@pytest.mark.django_db
def test_correct_password_asks_for_email_verification_without_a_session(
    monkeypatch, client, user
):
    """A correct password is accepted. An account with no verified email gets no session."""
    _pass_captcha(monkeypatch)

    response = _post_login(client, user.username, "password")

    assert response.status_code == 302
    assert response.url == reverse("account_email_verification_sent")
    assert "_auth_user_id" not in client.session

"""The audience editor checks permissions and validates previews like saves."""

import json
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Permission, User
from django.urls import reverse

from gyrinx.accounts.models import Audience

pytestmark = pytest.mark.django_db


@pytest.fixture
def rules():
    return {
        "match": "all",
        "conditions": [
            {"field": "gangs", "edition": "combined", "op": "gte", "value": 1}
        ],
    }


@pytest.fixture
def editor(client):
    user = User.objects.create_superuser("editor")
    client.force_login(user)
    return user


def test_editor_round_trip(client, editor, rules):
    add = reverse("admin:accounts_audience_add")
    body = client.get(add).content.decode()
    assert "accounts/audience_editor.js" in body
    assert reverse("admin:accounts_audience_preview") in body
    assert "audience-criteria" in body
    data = {"name": "Gang builders", "enabled": "on", "rules": json.dumps(rules)}
    assert client.post(add, data).status_code == 302
    audience = Audience.objects.get(name="Gang builders")
    assert audience.rules == rules
    change = reverse("admin:accounts_audience_change", args=[audience.pk])
    assert f'data-audience="{audience.pk}"' in client.get(change).content.decode()
    assert client.get(reverse("admin:accounts_audience_changelist")).status_code == 200


def test_preview_uses_unsaved_rules_without_writing(client, editor, rules):
    audience = Audience.objects.create(name="Owners", rules=rules)
    edited = {"match": "any", "conditions": [rules]}
    url = reverse("admin:accounts_audience_preview")
    assert client.get(url).status_code == 405
    with patch(
        "gyrinx.accounts.audience_admin.preview_audience", return_value={"total": 7}
    ) as preview:
        result = client.post(
            url,
            {
                "audience_id": audience.pk,
                "rules": json.dumps(edited),
                "username": " Alex ",
                "search": "al",
            },
        )
        assert result.json() == {"total": 7}
        preview.assert_called_once_with(
            audience_id=audience.pk, rules=edited, username="Alex", search="al"
        )
    audience.refresh_from_db()
    assert audience.rules == rules


def test_invalid_rules_cannot_be_saved_or_previewed(client, editor):
    data = {"name": "Invalid", "rules": json.dumps({"match": "all", "conditions": []})}
    result = client.post(reverse("admin:accounts_audience_preview"), data)
    assert result.status_code == 400
    assert result.json()["error"]
    result = client.post(reverse("admin:accounts_audience_add"), data)
    assert result.context["adminform"].form.errors["rules"]
    assert not Audience.objects.filter(name="Invalid").exists()


@pytest.mark.parametrize(
    "missing", ["view_user", "view_group", "view_userprofile", "add_audience"]
)
def test_preview_requires_account_and_editor_permissions(client, rules, missing):
    staff = User.objects.create_user("staff", is_staff=True)
    staff.user_permissions.set(
        Permission.objects.filter(
            codename__in={"view_user", "view_group", "view_userprofile", "add_audience"}
            - {missing}
        )
    )
    client.force_login(staff)
    assert client.get(reverse("admin:accounts_audience_add")).status_code == 403
    assert (
        client.post(
            reverse("admin:accounts_audience_preview"), {"rules": json.dumps(rules)}
        ).status_code
        == 403
    )

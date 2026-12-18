import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse

from n23.core.models import List


@pytest.mark.django_db
def test_invalid_new_list_post_stays_on_the_form_and_saves_nothing():
    user = User.objects.create_user(username="testuser", password="testpass")
    client = Client()
    client.force_login(user)

    response = client.post(reverse("core:lists-new"), {})

    assert response.status_code == 200
    form = response.context["form"]
    assert "name" in form.errors
    assert "content_house" in form.errors
    assert form.errors["name"][0] in response.content.decode()
    assert List.objects.count() == 0

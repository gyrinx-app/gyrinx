"""Staff authoring home and documentation pages embed React island props."""

import json

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.urls import reverse

pytestmark = pytest.mark.django_db


def _props(response, name):
    document = BeautifulSoup(response.content, "html.parser")
    host = document.find(attrs={"data-react-name": name})
    assert host is not None, name
    return json.loads(document.find(id=host["data-react-props"]).string)


@pytest.fixture
def author(client):
    user = User.objects.create_user("author", is_staff=True)
    client.force_login(user)
    return user


class TestTheAuthoringHome:
    def test_staff_receive_the_index_island(self, author, client, default_pack):
        response = client.get(reverse("authoring-index"))
        assert response.status_code == 200
        props = _props(response, "authoring-index")
        assert props["title"] == "Content management"
        assert props["families"]
        assert props["switcher"]["menuLabel"] == "Find a content type"
        assert all(item["key"] != "library" for item in props["destinations"])

    def test_a_plain_user_is_turned_away(self, client, default_pack):
        client.force_login(User.objects.create_user("reader"))
        response = client.get(reverse("authoring-index"))
        assert response.status_code == 302
        assert "login" in response["Location"]


class TestTheDocumentationPages:
    def test_staff_receive_the_docs_island(self, author, client, default_pack):
        props = _props(client.get(reverse("authoring-docs")), "authoring-docs")
        assert props["title"] == "Documentation"
        assert {page["slug"] for page in props["pages"]} >= {
            "concepts",
            "recipes",
            "collections",
            "staged",
        }

    def test_staff_receive_the_document_island(self, author, client, default_pack):
        props = _props(
            client.get(reverse("authoring-doc", args=["recipes"])),
            "authoring-doc",
        )
        assert props["title"] == "Recipes"
        assert props["document"]
        assert props["contents"]

    def test_a_plain_user_is_turned_away(self, client, default_pack):
        client.force_login(User.objects.create_user("reader"))
        for name in ("authoring-docs",):
            response = client.get(reverse(name))
            assert response.status_code == 302
            assert "login" in response["Location"]
        response = client.get(reverse("authoring-doc", args=["recipes"]))
        assert response.status_code == 302
        assert "login" in response["Location"]

"""Read the display contract embedded in a real React page response."""

import json

from bs4 import BeautifulSoup
from django.urls import reverse


def island_props(response, name):
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    host = soup.select_one(f'[data-react-name="{name}"]')
    assert host is not None
    assert not host.select("[data-react-name], [x-data], [hx-target]")
    return json.loads(soup.find(id=host["data-react-props"]).string)


def founding_key(client):
    """Use the same server-issued key as a player opening Create gang."""
    response = client.get(reverse("n26-create-gang"))
    return island_props(response, "create-gang")["requestKey"]


def equip_props(response):
    fighter = response.wsgi_request.resolver_match.url_name == "n26-equip"
    return island_props(response, "fighter-edit" if fighter else "equip")


def equipment_rows(props):
    return [
        row
        for section in props["sections"]
        for category in section["categories"]
        for row in category["entries"]
    ]


def fighter_edit_props(response):
    return island_props(response, "fighter-edit")

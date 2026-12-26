import pytest


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path",
    [
        "/n23/campaign/null",
        "/n23/battle/not-a-uuid",
        "/n23/list/invalid",
        "/n23/list/1/print",
    ],
)
def test_malformed_id_returns_404(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.django_db
def test_compact_list_uuid_still_works(client, make_list):
    gang = make_list("Compact link", public=True)
    assert client.get(f"/n23/list/{gang.pk.hex}").status_code == 200

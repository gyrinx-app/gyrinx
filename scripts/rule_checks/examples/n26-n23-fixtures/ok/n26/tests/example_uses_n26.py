import pytest

pytestmark = pytest.mark.usefixtures("default_pack")


@pytest.fixture
def campaign(default_pack):
    return default_pack


def helper_builds_from_n23_name(content_fighter):
    return content_fighter


def test_uses_n26_fixtures(default_pack, make_statline, campaign, user):
    assert default_pack
    assert make_statline
    assert campaign
    assert user


@pytest.mark.parametrize("house", ["Escher", "Orlock"])
def test_parametrize_is_not_a_fixture(house, default_pack):
    assert house
    assert default_pack


class TestLocalCampaign:
    def test_uses_local_campaign(self, campaign):
        assert campaign

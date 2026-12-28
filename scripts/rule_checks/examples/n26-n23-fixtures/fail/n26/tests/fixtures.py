import pytest


@pytest.fixture
def default_pack():
    return "n26-pack"


@pytest.fixture
def make_statline():
    return "n26-statline"


@pytest.fixture
def gang_from_n23(content_fighter):
    return content_fighter

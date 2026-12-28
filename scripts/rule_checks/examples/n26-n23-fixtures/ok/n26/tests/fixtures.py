import pytest


@pytest.fixture
def default_pack():
    return "n26-pack"


@pytest.fixture
def make_statline():
    return "n26-statline"

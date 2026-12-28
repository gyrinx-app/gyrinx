import pytest


@pytest.fixture
def content_fighter():
    return "n23-fighter"


@pytest.fixture
def make_list():
    return "n23-list"


@pytest.fixture
def make_statline():
    return "platform-statline"


@pytest.fixture
def user():
    return "platform-user"


@pytest.fixture
def campaign():
    return "n23-campaign"

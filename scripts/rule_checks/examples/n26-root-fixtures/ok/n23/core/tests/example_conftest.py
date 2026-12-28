import pytest


@pytest.fixture
def logged_in_client(user):
    return user

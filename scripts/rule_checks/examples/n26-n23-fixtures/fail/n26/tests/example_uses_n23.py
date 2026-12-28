import pytest

pytestmark = pytest.mark.usefixtures("make_list")


def test_requests_content_fighter(content_fighter):
    assert content_fighter


@pytest.fixture
def gang_from_n23_list(make_list):
    return make_list


class TestCopiedN23Setup:
    def test_requests_make_list(self, make_list):
        assert make_list

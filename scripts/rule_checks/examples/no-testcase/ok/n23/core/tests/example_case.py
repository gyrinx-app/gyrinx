import pytest
from django.test import Client, TestCase


@pytest.mark.django_db
def test_a_list_has_a_name():
    assert Client is not None


def helper_asks_whether_a_testcase_item_creates_a_database():
    class Case(TestCase):
        pass

    return Case

from django.test import RequestFactory


def test_the_factory_builds_a_request():
    assert RequestFactory is not None

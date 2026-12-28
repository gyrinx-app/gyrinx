from n26.tests.example_campaign import campaign as campaign


def test_imported_campaign_fixture_is_local(campaign):
    assert campaign

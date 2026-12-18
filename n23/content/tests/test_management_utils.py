from n23.content.management.utils import data_for_type, gather_data


def test_gather_data_returns_a_list_when_the_data_directory_is_missing(tmp_path):
    result = gather_data(tmp_path)

    assert result == []
    assert data_for_type("house", result) == []

from bellhaven.demo import demo


def test_offline_demo_uses_a_read_only_fixture():
    result = demo()
    assert result["mode"] == "synthetic"
    assert result["fixture_can_write"] is False
    assert [finding["key"] for finding in result["findings"]] == ["chow:001A34WFSUYHCRBLFT"]

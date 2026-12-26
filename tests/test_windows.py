from companion.desktop import rank


def test_picks_most_recent_and_real_app():
    windows = [(1, "calculator tips - Google Chrome"), (2, "Calculator"), (3, "Calculator")]
    assert rank(windows, "Calculator")[0][0] == 2
    assert rank(windows, "#3") == [(3, "Calculator")]
    assert rank(windows, "paint") == [] and rank(windows, " ") == []

from companion.brain import quick_commands
from companion.controls import matching_tabs


def test_tab_commands():
    assert quick_commands("close this tab") == [("close_tab", {"name": ""})]
    assert quick_commands("Kai, close the YouTube tab in Brave") == [("close_tab", {"name": "youtube"})]
    assert quick_commands("close all other tabs") == [("close_tab", {"name": "others"})]
    assert quick_commands("close all brave tabs") == [("close_app", {"name": "brave"})]


def test_which_tabs():
    tabs = [("YouTube - music", False), ("GitHub", True), ("youtube.com", False)]
    assert matching_tabs(tabs, "youtube") == [0, 2]
    assert matching_tabs(tabs, "others") == [0, 2]
    assert matching_tabs(tabs, "gmail") == []

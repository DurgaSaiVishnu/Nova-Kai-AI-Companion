from companion import calc
from companion.brain import quick_commands


def test_sums():
    assert calc.evaluate(calc.normalise("2 plus 3 times 4")) == 14
    assert calc.normalise("open notepad") is None
    for text in ("what is 12 times 8?", "open calculator and calculate 12 x 8",
                 "Kai, work out 12*8 in calculator"):
        assert quick_commands(text) == [("calculate", {"expression": "12*8"})], text


def test_two_apps():
    assert [c[1]["name"] for c in quick_commands("open vscode and notepad")] == ["vscode", "notepad"]

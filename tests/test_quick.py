from companion.brain import Brain, quick_commands
from companion.desktop import app_windows
from companion.memory import Memory
from companion.tools import Tool, ToolRegistry
from companion.voice import tone


def test_quick_commands():
    brave = [("close_app", {"name": "brave"})]
    for text in ("Can you close Brave?", "close all brave windows", "kill brave please",
                 "Kai, close all windows of Brave.", "hey kai close the brave app"):
        assert quick_commands(text) == brave, text
    assert [c[1]["name"] for c in quick_commands("close brave and discord")] == ["brave", "discord"]
    for text in ("open youtube.com", "open notepad and type hi",
                 "close all windows", "hi"):
        assert quick_commands(text) == [], text


def test_close_never_waits_for_the_model():
    tool = Tool("close_app", "", {}, lambda name: f"Closed {name}.", True)
    brain = Brain(None, Memory(":memory:"), ToolRegistry([tool], lambda q: True), "")
    assert brain.chat("close brave") == "Closed brave."


def test_kai_voice_is_lower(monkeypatch):
    monkeypatch.setenv("TTS_SPEED", "0")  # ignore the speed set in .env
    assert tone("neutral", "Kai") == ("-6%", "-10Hz")
    assert tone("excited", "Nova") == ("+15%", "+12Hz")


def test_finds_windows_by_program():
    windows = [(1, "News - Brave"), (2, "Song title"), (3, "Program Manager")]
    program = {1: "brave", 2: "spotify", 3: "explorer"}.get
    assert app_windows("Brave Browser", windows, program) == [(1, "News - Brave")]
    assert app_windows("spotify", windows, program) == [(2, "Song title")]
    assert app_windows("file explorer", windows, program) == []

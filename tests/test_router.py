from companion.brain import quick_commands
from companion.router import Sentences, needs_tools
from companion.vts import pick_hotkey


def test_routing():
    assert not needs_tools("how was your day?") and needs_tools("write a poem into a file")
    assert quick_commands("open brave in full screen") == [("open_fullscreen", {"name": "brave"})]
    assert quick_commands("go to the downloads folder") == [("open_folder", {"name": "downloads"})]


def test_streamed_sentences():
    got = []
    stream = Sentences(lambda mood, text: got.append((mood, text)))
    for piece in ("[hap", "py] Hi the", "re. How are", " you?"):
        stream.feed(piece)
    stream.finish()
    assert got == [("happy", "Hi there."), ("happy", "How are you?")]


def test_hotkeys():
    keys = [{"name": "Angry Face"}, {"name": "wave"}]
    assert pick_hotkey("angry", keys, {})["name"] == "Angry Face"
    assert pick_hotkey("happy", keys, {"happy": "wave"})["name"] == "wave"
    assert pick_hotkey("idle", keys, {}) is None

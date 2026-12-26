from companion.voice import HoldToTalk, transcribe


def test_hold_to_talk():
    talk = HoldToTalk(min_frames=2)
    events = [talk.feed(b"a", held) for held in (False, True, True, False)]
    assert [e[0] for e in events] == [None, "start", None, "end"]
    assert events[-1][1] == b"aa"


def test_noise_is_dropped():
    class Part:
        def __init__(self, text, p):
            self.text, self.no_speech_prob = text, p

    class Model:
        def transcribe(self, samples, **kw):
            return [Part(" open notepad ", 0.1), Part("thanks for watching", 0.9)], None

    assert transcribe(Model(), None) == "open notepad"

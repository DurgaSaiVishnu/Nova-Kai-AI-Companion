import numpy as np

from companion.voice import tighten


def test_long_pauses_are_shortened():
    speech, silence = np.ones(2400, np.float32) * 0.5, np.zeros(24000, np.float32)
    out = tighten(np.concatenate([speech, silence, speech]))
    assert len(out) == 2400 + 2880 + 2400  # 1 s pause became 0.12 s


def test_long_opening_is_split():
    from companion.voice import pieces

    text = "Well, honestly I did not expect that, but here we are. Nice."
    assert pieces(text) == ["Well, honestly I did not expect that,", "but here we are.", "Nice."]

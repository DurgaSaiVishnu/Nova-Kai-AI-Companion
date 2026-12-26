from companion.voice import Segmenter


def run(pattern):
    seg = Segmenter(start_frames=2, end_frames=2)
    return [seg.feed(b"x", v)[0] for v in pattern]


def test_one_utterance():
    assert run([1, 1, 1, 0, 0]) == [None, "start", None, None, "end"]


def test_short_noise_is_ignored():
    assert run([1, 0, 1, 0]) == [None] * 4

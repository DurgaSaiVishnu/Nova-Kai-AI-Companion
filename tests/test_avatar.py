import numpy as np

from companion.voice import envelope


def test_envelope_follows_loudness():
    samples = np.concatenate([np.zeros(1200), np.ones(1200) * 0.5]).astype(np.float32)
    assert envelope(samples) == [0.0, 1.0]
    assert envelope(np.zeros(0)) == []

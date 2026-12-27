import pytest

from companion import config  # noqa: F401  (loads .env first, so we can undo it)


@pytest.fixture(autouse=True)
def ignore_personal_voice_settings(monkeypatch):
    for name in ("TTS_SPEED", "TTS_PITCH", "TTS_VOICE_TELUGU", "WHISPER_LANGUAGE"):
        monkeypatch.delenv(name, raising=False)

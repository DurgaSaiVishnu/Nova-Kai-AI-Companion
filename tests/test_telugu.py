from companion.router import needs_tools
from companion.voice import language, tone, voice_for


def test_telugu(monkeypatch):
    monkeypatch.setenv("WHISPER_LANGUAGE", "auto")
    assert language() is None
    assert voice_for("నమస్కారం").startswith("te-IN")
    assert needs_tools("క్రోమ్ తెరువు")


def test_pitch(monkeypatch):
    monkeypatch.setenv("TTS_PITCH", "20")
    monkeypatch.setenv("TTS_SPEED", "0")
    assert tone("neutral", "Nova") == ("+0%", "+20Hz")


def test_switch(monkeypatch):
    from companion.brain import language_rule

    assert "English" in language_rule("hello")
    monkeypatch.setenv("WHISPER_LANGUAGE", "te")
    assert language() == "te" and "Telugu" in language_rule("hello")


def test_telugu_speech_goes_to_gemini(monkeypatch):
    from companion import config, voice

    monkeypatch.setenv("WHISPER_LANGUAGE", "te")
    monkeypatch.setenv("TELUGU_STT", "gemini")
    monkeypatch.setattr(config, "API_KEY", "k")
    monkeypatch.setattr(voice, "transcribe_telugu", lambda samples: "నమస్కారం")
    assert voice.transcribe(None, None) == "నమస్కారం"


def test_wav_has_a_header():
    import numpy as np
    from companion.voice import wav_bytes

    assert wav_bytes(np.zeros(160, np.float32))[:4] == b"RIFF"


def test_telugu_speech_stays_local_by_default(monkeypatch):
    from companion import voice

    monkeypatch.setenv("WHISPER_LANGUAGE", "te")
    monkeypatch.delenv("TELUGU_STT", raising=False)
    part = type("P", (), {"text": " నమస్కారం "})()
    fake = type("M", (), {"transcribe": lambda self, s, **k: ([part], None)})()
    monkeypatch.setattr(voice, "telugu_model", lambda: fake)
    assert voice.transcribe(None, None) == "నమస్కారం"

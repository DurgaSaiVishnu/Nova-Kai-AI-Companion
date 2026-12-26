"""Mic -> voice detection -> speech-to-text, and text-to-speech -> speakers."""
import asyncio
import io
import logging
import os
import queue
import re
import threading
import time
from collections import deque

from . import config, desktop

RATE, FRAME = 16000, 480  # 30 ms frames
log = logging.getLogger(__name__)


class Segmenter:
    """Turns a stream of (frame, is_voiced) into whole utterances."""

    def __init__(self, start_frames=5, end_frames=25):
        self.start_frames, self.end_frames = start_frames, end_frames
        self.pre = deque(maxlen=10)  # keeps the first syllable
        self.frames, self.voiced, self.silent = [], 0, 0

    def feed(self, frame: bytes, voiced: bool):
        """Returns ('start', None), ('end', audio) or (None, None)."""
        if not self.frames:
            self.pre.append(frame)
            self.voiced = self.voiced + 1 if voiced else 0
            if self.voiced < self.start_frames:
                return None, None
            self.frames, self.silent = list(self.pre), 0
            return "start", None
        self.frames.append(frame)
        self.silent = 0 if voiced else self.silent + 1
        if self.silent < self.end_frames:
            return None, None
        audio = b"".join(self.frames)
        self.frames, self.voiced = [], 0
        self.pre.clear()
        return "end", audio


def envelope(samples, rate=24000) -> list[float]:
    """Loudness (0 to 1) of each 50 ms slice, used for lip sync."""
    step = rate // 20
    loud = [float((samples[i:i + step] ** 2).mean()) ** 0.5
            for i in range(0, len(samples), step)]
    peak = max(loud, default=0) or 1
    return [x / peak for x in loud]


def decode_mp3(data: bytes, rate=24000):
    """MP3 bytes to mono float samples."""
    import av
    import numpy as np

    resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
    with av.open(io.BytesIO(data), mode="r") as container:
        frames = [*container.decode(audio=0), None]  # None flushes the resampler
        chunks = [out.to_ndarray().reshape(-1)
                  for frame in frames for out in resampler.resample(frame)]
    return np.concatenate(chunks).astype(np.float32) / 32768


class HoldToTalk:
    """Same interface as Segmenter, but the key decides where speech starts and ends."""

    def __init__(self, min_frames=10):
        self.min_frames, self.frames = min_frames, []

    def feed(self, frame: bytes, held: bool):
        if held:
            self.frames.append(frame)
            return ("start" if len(self.frames) == 1 else None), None
        frames, self.frames = self.frames, []
        if len(frames) >= self.min_frames:
            return "end", b"".join(frames)
        return None, None


def load_model(status):
    """Best model on the NVIDIA GPU, falling back to a small one on the CPU."""
    import importlib.util

    import numpy as np
    from faster_whisper import WhisperModel

    nvidia = importlib.util.find_spec("nvidia")
    for base in (nvidia.submodule_search_locations if nvidia else []):
        for lib in ("cublas", "cudnn"):
            folder = os.path.join(base, lib, "bin")
            if os.path.isdir(folder):
                os.environ["PATH"] = folder + os.pathsep + os.environ["PATH"]
    status("Loading speech model (first time downloads about 1.6 GB)...")
    try:
        model = WhisperModel(os.getenv("WHISPER_MODEL", "large-v3-turbo"),
                             device="cuda", compute_type="int8_float16")
        list(model.transcribe(np.zeros(RATE, np.float32), language="en")[0])  # test the GPU
        log.info("speech recognition on GPU")
        return model
    except Exception:
        log.exception("GPU speech recognition failed, using the CPU")
        return WhisperModel("small", device="cpu", compute_type="int8")


def transcribe(model, samples) -> str:
    parts, _ = model.transcribe(
        samples, language=os.getenv("WHISPER_LANGUAGE", "en"), beam_size=5,
        vad_filter=True, condition_on_previous_text=False,
        hotwords="Nova, YouTube, Chrome, Calculator, Notepad, VS Code, Spotify")
    # drop guesses made from noise or music
    return " ".join(p.text.strip() for p in parts if p.no_speech_prob < 0.6).strip()


class Listener(threading.Thread):
    def __init__(self, on_start, on_text, on_status):
        super().__init__(daemon=True)
        self.on_start, self.on_text, self.on_status = on_start, on_text, on_status
        self.stopping = threading.Event()

    def run(self):
        try:
            import numpy as np
            import sounddevice as sd
            import webrtcvad

            model = load_model(self.on_status)
            push = os.getenv("PTT", "true").lower() == "true"
            vad, frames = webrtcvad.Vad(3), queue.Queue()
            segmenter = HoldToTalk() if push else Segmenter()
            idle = "Hold F9 to talk" if push else "Listening"

            def capture(data, *_):
                frames.put(bytes(data))

            with sd.RawInputStream(samplerate=RATE, blocksize=FRAME, channels=1,
                                   dtype="int16", callback=capture):
                self.on_status(idle)
                while not self.stopping.is_set():
                    try:
                        frame = frames.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    voiced = desktop.key_down(0x78) if push else vad.is_speech(frame, RATE)  # F9
                    event, audio = segmenter.feed(frame, voiced)
                    if event == "start":
                        self.on_start()
                        self.on_status("Hearing you...")
                    elif event == "end":
                        self.on_status("Transcribing...")
                        samples = np.frombuffer(audio, np.int16).astype(np.float32) / 32768
                        text = transcribe(model, samples)
                        if text and not self.stopping.is_set():
                            self.on_text(text)
                        self.on_status(idle)
        except Exception as exc:
            log.exception("voice input failed")
            self.on_status(f"Mic error: {exc}")


# (speed, pitch) per mood
TONES = {"happy": ("+5%", "+6Hz"), "excited": ("+15%", "+12Hz"), "sad": ("-15%", "-8Hz"),
         "angry": ("+8%", "-4Hz"), "surprised": ("+10%", "+15Hz"), "shy": ("-8%", "+4Hz")}


def sentences(text: str) -> list[str]:
    """Short pieces, so speech can start before the whole reply is synthesized."""
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if any(c.isalnum() for c in s)]


def tone(mood: str, name: str) -> tuple[str, str]:
    """Kai speaks lower and a bit slower than the plain voice, whatever the mood."""
    rate, pitch = TONES.get(mood, ("+0%", "+0Hz"))
    slower, lower = (-6, -10) if name == "Kai" else (0, 0)
    slower += int(os.getenv("TTS_SPEED", "25"))  # percent faster; adjust in .env
    return f"{int(rate[:-1]) + slower:+d}%", f"{int(pitch[:-2]) + lower:+d}Hz"


def tighten(samples, rate=24000, longest=0.12):
    """Shorten every silent stretch (commas, full stops, clip edges) to `longest` seconds."""
    import numpy as np

    step = rate // 100  # 10 ms blocks
    keep, quiet, limit = [], 0, int(longest * 100)
    for i in range(0, len(samples), step):
        block = samples[i:i + step]
        quiet = quiet + 1 if np.abs(block).max() < 0.012 else 0
        if quiet <= limit:
            keep.append(block)
    return np.concatenate(keep) if keep else samples


def pieces(text: str) -> list[str]:
    """Like sentences(), but a long opening is cut at its first comma to start sooner."""
    parts = sentences(text)
    if parts and len(parts[0]) > 40:
        cut = re.search(r"(?<=.{8})[,;:]\s+", parts[0])
        if cut:
            parts[0:1] = [parts[0][:cut.end()].strip(), parts[0][cut.end():]]
    return parts


def warm_up() -> None:
    """The first import of these takes seconds, so do it at launch."""
    try:
        import av, edge_tts, sounddevice  # noqa: F401
    except Exception:
        log.warning("speech libraries not ready", exc_info=True)


class Speaker:
    """Interruptible speech. stop() cancels both pending and playing audio."""

    def __init__(self):
        self.generation = 0
        self.lock = threading.Lock()
        self.levels, self.started = [], 0.0
        threading.Thread(target=warm_up, daemon=True).start()

    def stop(self):
        with self.lock:
            self.generation += 1
            self.levels = []
            try:
                import sounddevice as sd
                sd.stop()
            except Exception:
                log.exception("could not stop audio")

    def level(self) -> float:
        levels = self.levels
        i = int((time.monotonic() - self.started) * 20)
        return levels[i] if i < len(levels) else 0.0

    def say(self, text: str, mood: str = "neutral"):
        self.stop()
        threading.Thread(target=self._say, args=(text, self.generation, mood), daemon=True).start()

    def _say(self, text, generation, mood):
        try:
            import edge_tts
            import sounddevice as sd

            rate, pitch = tone(mood, config.NAME)
            # your own adjustment on top of the mood, e.g. TTS_RATE=-8 TTS_PITCH=-4
            default = (-5, -3) if config.NAME == "Nova" else (0, 0)
            rate = f"{int(rate.rstrip('%')) + int(os.getenv('TTS_RATE', default[0])):+d}%"
            pitch = f"{int(pitch.rstrip('Hz')) + int(os.getenv('TTS_PITCH', default[1])):+d}Hz"
            # don't read code blocks or markdown symbols aloud
            text = "".join(text.split("```")[::2]).replace("*", "").replace("#", "")

            voice = config.VOICE
            ready = queue.Queue(maxsize=2)  # synthesize ahead while playing

            async def synthesize(part) -> bytes:
                chunks = edge_tts.Communicate(part, voice, rate=rate, pitch=pitch).stream()
                return b"".join([c["data"] async for c in chunks if c["type"] == "audio"])

            def produce():
                try:
                    for part in pieces(text):
                        if generation != self.generation:
                            break
                        ready.put(tighten(decode_mp3(asyncio.run(synthesize(part)))))
                except Exception:
                    log.exception("speech synthesis failed")
                finally:
                    ready.put(None)

            asked, first = time.monotonic(), True
            threading.Thread(target=produce, daemon=True).start()
            while (samples := ready.get()) is not None:
                with self.lock:
                    if generation == self.generation:  # else just drain the queue
                        sd.play(samples, 24000)
                        if first:
                            log.info("voice started after %.1f s", time.monotonic() - asked)
                            first = False
                        self.levels, self.started = envelope(samples), time.monotonic()
                end = time.monotonic() + len(samples) / 24000
                while generation == self.generation and time.monotonic() < end:
                    time.sleep(0.02)
        except Exception:
            log.exception("speech output failed")

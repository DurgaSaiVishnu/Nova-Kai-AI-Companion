import json
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL = os.getenv("GEMINI_MODEL", "") or "gemini-3.1-flash-lite"
LLM = os.getenv("LLM", "auto").strip().lower()  # auto, gemini or ollama
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "") or "qwen3.5:4b"
AUTO_APPROVE = os.getenv("AUTO_APPROVE", "").strip().lower() == "true"
CHARACTER = os.getenv("CHARACTER", "kai").strip().lower()
NAME = "Nova" if CHARACTER == "nova" else "Kai"
VOICE = os.getenv("TTS_VOICE") or ("en-US-AvaNeural" if NAME == "Nova" else "en-US-AndrewNeural")
IDLE_SECONDS = int(os.getenv("IDLE_SECONDS", "180"))  # 0 = never talk first
VTS = os.getenv("VTS", "").strip().lower() == "true"
LIVE2D_MODEL = os.getenv("LIVE2D_MODEL", "").strip().strip('"')
DB_PATH = ROOT / "data" / "memory.db"


def personality() -> str:
    return (ROOT / "config" / ("personality.md" if NAME == "Nova" else "personality_kai.md")).read_text(encoding="utf-8")


def apps() -> dict[str, str]:
    return json.loads((ROOT / "config" / "apps.json").read_text(encoding="utf-8"))

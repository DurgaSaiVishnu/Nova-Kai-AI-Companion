# Companion (Milestones 1-2)

## Setup (Windows 11, PowerShell, Python 3.10+)
1. Unzip, then open PowerShell inside the `companion` folder.
2. `py -m venv .venv`
3. `.venv\Scripts\python -m pip install -e ".[dev]"`
4. Get a free key from https://aistudio.google.com and paste it into `.env`.
5. `.venv\Scripts\python -m pytest`
6. `.venv\Scripts\python -m companion` (add `--terminal` for no window)

## What you edit
- `.env`: API key and model name.
- `config/personality.md`: name and character.
- `config/apps.json`: apps it may open (`"spoken name": "program or full path"`).
  In a full path, write `\\` for each `\`.

## Data flow
ui -> Brain.chat -> GeminiProvider.reply -> ToolRegistry.execute -> result back to model -> ui

Free-tier prompts may be used by Google to improve its products: don't share private data.

## Not built yet
Window switching, screen reading, F12 stop, long-term facts, games, avatar.

## Voice
Use headphones, or it will hear itself. Press Mic, wait for "Listening", then talk.
Talking over it stops the speech. Replies are spoken while Mic is on (window only).
Optional `.env` settings: `WHISPER_MODEL` (default `small`; `base` is faster),
`TTS_VOICE` (default `en-US-AnaNeural`).
Speech recognition runs locally. Spoken replies are sent to Microsoft's online voice service.

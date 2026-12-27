"""Decides what a message needs, without calling any model."""
import re

ACTION = re.compile(
    r"\b(open|close|launch|start|go to|show|create|make|write|save|delete|remove|rename|type|"
    r"click|press|play|pause|search|find|switch|folder|files?|downloads|desktop|screen|camera|"
    r"holding|see me|look|calculate|volume|window|tab|send|run|do it|again|yes|that one)\b", re.I)


def needs_tools(text: str) -> bool:
    telugu = any("\u0c00" <= c <= "\u0c7f" for c in text)  # may be a command
    return telugu or bool(ACTION.search(text))


class Sentences:
    """Turns streamed text into whole sentences, after reading the leading [mood] tag."""

    def __init__(self, emit):
        self.emit, self.buffer, self.mood = emit, "", None

    def feed(self, delta: str) -> None:
        self.buffer += delta
        if self.mood is None:
            tag = re.match(r"\s*\[(\w+)\]\s*", self.buffer)
            if tag:
                self.mood, self.buffer = tag[1].lower(), self.buffer[tag.end():]
            elif self.buffer.lstrip().startswith("[") or not self.buffer.strip():
                return
            else:
                self.mood = "neutral"
        while (end := re.search(r"[.!?]\s+|\n", self.buffer)):
            self.send(self.buffer[:end.end()])
            self.buffer = self.buffer[end.end():]

    def send(self, text: str) -> None:
        if text.strip():
            self.emit(self.mood or "neutral", text.strip())

    def finish(self) -> None:
        self.send(self.buffer)
        self.buffer = ""

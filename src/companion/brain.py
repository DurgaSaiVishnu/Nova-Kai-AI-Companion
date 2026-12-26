import re

from . import desktop
from .llm import LLMProvider
from .memory import Memory
from .tools import ToolRegistry


TASK_RULES = """
To search the web, open_website with a search URL. To use a page or app:
list_controls, click the field or button, type_text, then press_keys enter.
To close something, use close_window.
For tasks with several steps: work out the steps, then do with as few calls as possible.
Put every button you can into one click_control call. Don't list controls you
already know, and check the result only once, at the end. If something fails, try a different way.
If you still cannot do it, say which step failed and why."""


MOODS = ("neutral", "happy", "excited", "sad", "angry", "surprised", "shy")
MOOD_RULE = ("\nStart every reply with one tag for how you feel about it: "
             + " ".join(f"[{m}]" for m in MOODS))


def split_mood(text: str) -> tuple[str, str]:
    found = re.search(rf"\[({'|'.join(MOODS)})\]", text, re.IGNORECASE)
    if not found:
        return "neutral", text
    clean = re.sub(rf"\[({'|'.join(MOODS)})\]\s*", "", text, flags=re.IGNORECASE)
    return found[1].lower(), clean.strip()


class Brain:
    mood = "neutral"  # feeling of the latest reply
    def __init__(self, llm: LLMProvider, memory: Memory, tools: ToolRegistry, system: str):
        self.llm, self.memory, self.tools, self.system = llm, memory, tools, system

    def initiate(self) -> tuple[str, str]:
        """Say something without being asked. No tools."""
        history = self.memory.recent(8) + [
            ("user", "(I've been quiet. Say one short new thing on your own, in character.)")]
        no_tools = ToolRegistry([], lambda q: False)
        return split_mood(self.llm.reply(self.system + MOOD_RULE, history, no_tools))

    def side_chat(self, text: str, task: str) -> tuple[str, str]:
        """A quick reply without tools while a task is still running."""
        system = (self.system + f"\nYou are busy doing this task: {task!r}. Answer briefly. "
                  "If the message asks for another action, reply with exactly LATER."
                  + MOOD_RULE)
        history = self.memory.recent(8) + [("user", text)]
        no_tools = ToolRegistry([], lambda q: False)
        return split_mood(self.llm.reply(system, history, no_tools))

    def chat(self, text: str) -> str:
        desktop.stopped.clear()
        self.tools.failures.clear()
        history = self.memory.recent() + [("user", text)]
        answer = self.llm.reply(self.system + TASK_RULES + MOOD_RULE, history, self.tools)
        # Saved only after success, so a failed call leaves no half turn.
        self.mood, answer = split_mood(answer)
        self.memory.add("user", text)
        self.memory.add("assistant", answer)
        return answer

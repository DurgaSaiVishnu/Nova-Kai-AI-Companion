import os
import re

from . import desktop
from .calc import normalise
from .router import Sentences, needs_tools
from .llm import LLMProvider
from .memory import Memory
from .tools import ToolRegistry


TASK_RULES = """
To search the web, open_website with a search URL. To use a page or app:
list_controls, click the field or button, type_text, then press_keys enter.
To close an app, use close_app. For sums, use calculate.
To write code or text in VS Code, call write_in_vscode once with the whole file.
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


POLITE = (r"^(?:(?:hey|ok|okay)\b[, ]*)?(?:(?:nova|kai)\b[, ]*)?"
          r"(?:(?:can|could|will) you |i want you to |i need you to )?(?:please )?")
NOT_AN_APP = {"then", "new", "file", "folder", "tab", "this", "that", "it", "apps",
              "video", "website", "in", "on", "everything", "type", "write", "search",
              "play", "send", "go", "create", "make", "delete", "save", "close", "open", "say"}


def quick_commands(text: str) -> list[tuple[str, dict]]:
    """'open X' and 'close X and Y' need no AI: instant, and the same every time."""
    said = re.sub(POLITE, "", text.strip().lower()).rstrip(" .!?")
    said = re.sub(r"[ ,]*\bplease$", "", said)
    full = re.fullmatch(r"(?:open|launch) (.{2,40}?) (?:in )?(?:full ?screen|maximi[sz]ed)", said)
    if full:
        return [("open_fullscreen", {"name": full[1]})]
    folder = re.fullmatch(r"(?:go to|open|show)(?: me)? (?:the |my )?(downloads|documents|desktop|pictures|music|videos)(?: folder)?", said)
    if folder:
        return [("open_folder", {"name": folder[1]})]
    sound = re.fullmatch(r"(?:turn (?:the )?)?volume (up|down)|turn (up|down) the volume|(mute|unmute)", said)
    if sound:
        return [("volume", {"change": sound[1] or sound[2] or "mute"})]
    if said in ("come back", "show yourself"):
        return [("show_face", {})]
    if said in ("what time is it", "what's the time", "what's the date"):
        return [("get_time", {})]
    sum_text = re.sub(r"^(?:open (?:the )?calculator and )?(?:calculate|compute|work out|what is|what's)? ?", "", said)
    sum_ = normalise(re.sub(r" (?:in|on|using) (?:the )?calculator$", "", sum_text))
    if sum_:
        return [("calculate", {"expression": sum_})]
    tab = re.fullmatch(r"close (?:the |my )?(.*?) ?tabs?(?: (?:in|on|of) (?:the )?brave(?: browser)?)?",
                       said)
    if tab:
        name = tab[1].strip()
        if name in ("", "this", "current"):
            return [("close_tab", {"name": ""})]
        if name in ("other", "all other", "all the other"):
            return [("close_tab", {"name": "others"})]
        if "brave" not in name.split() and not name.startswith("all"):
            return [("close_tab", {"name": name})]
    found = re.fullmatch(r"(open|launch|start|close|quit|exit|kill|shut down) (.{2,60})", said)
    if not found:
        return []
    tool = "open_app" if found[1] in ("open", "launch", "start") else "close_app"
    names = []
    for part in re.split(r",| and ", found[2]):
        part = re.sub(r"^(?:all )?(?:of )?(?:the )?(?:(?:windows|tabs) (?:of|in) )?(?:the |my )?",
                      "", part.strip())
        part = re.sub(r"(?: (?:app|windows?|tabs|completely|now))+$", "", part)
        words = set(part.split())
        if not words or len(words) > 3 or words & NOT_AN_APP or "." in part \
                or part in ("all", "windows", "window"):
            return []  # anything more involved goes to the model
        names.append(part)
    return [(tool, {"name": n}) for n in names]


def language_rule(text: str) -> str:
    """Said on every turn, so earlier chat in the other language doesn't take over."""
    telugu = os.getenv("WHISPER_LANGUAGE") == "te" or any("\u0c00" <= c <= "\u0c7f" for c in text)
    if telugu:
        return "\nReply in Telugu, in Telugu script."
    return "\nReply in English."


class Brain:
    mood = "neutral"  # feeling of the latest reply
    def __init__(self, llm: LLMProvider, memory: Memory, tools: ToolRegistry, system: str):
        self.llm, self.memory, self.tools, self.system = llm, memory, tools, system

    def see(self, image: bytes) -> tuple[str, str]:
        """React to a webcam snapshot. No tools."""
        history = self.memory.recent(6) + [
            ("user", "(Live webcam snapshot. React in one short sentence to what I'm doing "
                     "or showing. Don't identify me or judge my looks.)")]
        no_tools = ToolRegistry([], lambda q: False)
        return split_mood(self.llm.reply(self.system + MOOD_RULE, history, no_tools,
                                         image=image))

    def initiate(self) -> tuple[str, str]:
        """Say something without being asked. No tools."""
        history = self.memory.recent(8) + [
            ("user", "(I've been quiet. Say one short new thing on your own, in character.)")]
        no_tools = ToolRegistry([], lambda q: False)
        return split_mood(self.llm.reply(self.system + MOOD_RULE, history, no_tools))

    def quick(self, text: str) -> str | None:
        """Runs plain open/close commands directly. None means: ask the model."""
        results = []
        for name, args in quick_commands(text):
            result = self.tools.execute(name, args)
            if name == "open_app" and not results and result.startswith(("Error", "Several")):
                return None
            if name == "close_app" and "seem to be open" in result:  # maybe it's a tab
                tab = self.tools.execute("close_tab", args)
                if not tab.startswith("Error"):
                    result = tab
            results.append(result.removeprefix("Error: "))
        return " ".join(results) or None

    def side_chat(self, text: str, task: str) -> tuple[str, str]:
        """A quick reply without tools while a task is still running."""
        result = self.quick(text)  # open and close work even while busy
        if result:
            return "happy", result
        system = (self.system + f"\nYou are busy doing this task: {task!r}. Answer briefly. "
                  "If the message asks for another action, reply with exactly LATER."
                  + MOOD_RULE)
        history = self.memory.recent(8) + [("user", text)]
        no_tools = ToolRegistry([], lambda q: False)
        return split_mood(self.llm.reply(system, history, no_tools))

    def chat(self, text: str, on_sentence=None) -> str:
        desktop.stopped.clear()
        self.tools.failures.clear()
        result = self.quick(text)
        if result:
            self.mood = "happy"
            self.memory.add("user", text)
            self.memory.add("assistant", result)
            return result
        if on_sentence and not needs_tools(text):  # plain talk: small prompt, streamed
            stream = Sentences(on_sentence)
            history = self.memory.recent(8) + [("user", text)]
            answer = self.llm.reply(self.system + MOOD_RULE + language_rule(text), history,
                                    ToolRegistry([], lambda q: False), on_text=stream.feed)
            stream.finish()
        else:
            history = self.memory.recent(12) + [("user", text)]
            answer = self.llm.reply(self.system + TASK_RULES + MOOD_RULE + language_rule(text), history, self.tools)
        # Saved only after success, so a failed call leaves no half turn.
        self.mood, answer = split_mood(answer)
        self.memory.add("user", text)
        self.memory.add("assistant", answer)
        return answer

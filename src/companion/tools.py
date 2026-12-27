"""The only actions the model can take. Anything not registered here is impossible."""
import logging
import os
import re
import shutil
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from typing import Callable
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

from .windows import manager
from . import system, apps, calc, camera, config, editor, controls, desktop, files

log = logging.getLogger(__name__)


# What the launch screen offers
PERMISSIONS = {
    "camera": "Look through your webcam (pictures go to the AI model)",
    "apps": "Open and close apps, click, type and press keys",
    "screen": "Take screenshots (sent to Google)",
    "web": "Open websites",
    "files": "Create and read files and folders (contents go to Google)",
    "replace": "Replace existing files",
    "delete": "Delete files and items (files go to the Recycle Bin)",
    "send": "Send messages, submit and post",
    "system": "Install, uninstall, reset, and click OK / Yes / Allow",
}
CATEGORY = {"look_at_camera": "camera", "look_at_screen": "screen", "open_website": "web", "play_youtube": "web", "save_file": "files",
            "make_folder": "files", "read_file": "files", "list_files": "files",
            "delete_path": "delete", "open_folder": "files", "write_in_vscode": "files"}
CLICKS = {"pay": r"buy|pay|purchase|order|checkout",
          "send": r"send|submit|post|publish|share",
          "delete": r"delete|remove|discard|empty|don.t save",
          "system": r"install|uninstall|format|reset|erase|allow|confirm|yes|ok"}


# Here Enter sends something, or can run it
SENDS = re.compile(r"whatsapp|discord|telegram|slack|teams|messenger|instagram|gmail|outlook|"
                   r"mail|visual studio code", re.IGNORECASE)


def risky_keys(args: dict) -> bool:
    keys = str(args.get("keys", "")).lower()
    if "delete" in keys:
        return True
    return "enter" in keys and bool(SENDS.search(desktop.title_of(str(args.get("window", "")))))


def needed(name: str, args: dict) -> set[str]:
    """Which permissions one action requires. "pay" is never granted in advance."""
    needs = {CATEGORY.get(name, "apps")}
    if name == "click_control":
        clicked = str(args.get("names", ""))
        needs |= {kind for kind, words in CLICKS.items()
                  if re.search(rf"\b({words})\b", clicked, re.IGNORECASE)}
    if name == "press_keys" and risky_keys(args):
        needs.add("delete" if "delete" in str(args.get("keys", "")).lower() else "send")
    if name in ("save_file", "write_in_vscode"):
        try:
            if files.resolve(args.get("path", "")).exists():
                needs.add("replace")
        except ValueError:
            pass  # save_file itself reports the problem
    return needs


LAUNCHERS = {"open_app", "open_new_window", "open_website", "play_youtube", "open_folder",
             "open_fullscreen", "focus_window", "write_in_vscode", "calculate"}


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    run: Callable[..., str]
    needs_confirmation: bool = False


class ToolRegistry:
    def __init__(self, tools: list[Tool], confirm: Callable[[str], bool]):
        self.tools = {t.name: t for t in tools}
        self.confirm = confirm
        self.failures: dict[str, int] = {}
        self.allowed: set[str] = set()  # ticked at launch, until the app closes

    def permitted(self, name: str, args: dict) -> bool:
        needs = needed(name, args)
        if "pay" in needs:
            return self.confirm(f"This may spend money. Allow {name} {args}?")
        missing = needs - self.allowed
        if not missing:
            return True
        labels = "; ".join(PERMISSIONS[m] for m in sorted(missing))
        if not self.confirm(f"Not ticked at launch: {labels}. Allow until the app closes?"):
            return False
        self.allowed |= missing
        return True

    def execute(self, name: str, args: dict) -> str | bytes:
        """Validate, ask permission if needed, then run."""
        tool = self.tools.get(name)
        if tool is None:
            return f"Error: unknown tool {name}"
        call = f"{name} {args}"
        if self.failures.get(call, 0) >= 2:
            return "Error: this failed twice. Try another way or tell the user."
        if tool.needs_confirmation and not self.permitted(name, args):
            return "The user refused this action."
        if desktop.stopped.is_set():
            return "Stopped by the user (F12)."
        try:
            log.info("tool %s %s", name, args)
            if name in LAUNCHERS:  # one place moves the avatar out of the way
                with manager.stepping_aside() as outcome:
                    result = tool.run(**args)
                    outcome["ok"] = not str(result).startswith(("Error", "Several"))
            else:
                result = tool.run(**args)
            if isinstance(result, str) and result.startswith("Error:"):
                self.failures[call] = self.failures.get(call, 0) + 1
            return result
        except Exception as exc:  # report failures to the model, don't crash
            log.exception("tool failed")
            self.failures[call] = self.failures.get(call, 0) + 1
            return f"Error: {exc}"


def open_app(name: str) -> str:
    """Reuse the app's window if it is already open."""
    hwnd = desktop.app_window(name)
    if hwnd:
        try:
            desktop.focus_window(f"#{hwnd}")
        except Exception:
            return f"{name} is already open; click it on the taskbar"
        return f"{name} was already open; switched to window #{hwnd}"
    return open_new_window(name)


def open_new_window(name: str) -> str:
    target = config.apps().get(name.lower())
    if target:  # your own shortcuts in config/apps.json come first
        os.startfile(shutil.which(target) or target)  # Windows only
        return system.confirm_open(name)
    found = apps.match(name, apps.installed())
    if not found:
        return f"Error: no installed app matches '{name}'"
    if len(found) > 1:
        return f"Several apps match, ask which one: {', '.join(found[:10])}"
    os.startfile("shell:AppsFolder\\" + apps.installed()[found[0]])
    return system.confirm_open(found[0])


def open_website(url: str) -> str:
    if not url.startswith(("https://", "http://")):
        return "Error: only http(s) addresses are allowed"
    return "Opened" if webbrowser.open(url) else "Error: no browser opened"


def first_video(page: str) -> str | None:
    found = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', page)
    return found[1] if found else None


def play_youtube(query: str) -> str:
    """Opens the first search result directly, so nothing needs clicking."""
    search = "https://www.youtube.com/results?search_query=" + quote_plus(query)
    request = Request(search, headers={"User-Agent": "Mozilla/5.0",
                                       "Accept-Language": "en-US,en"})
    with urlopen(request, timeout=15) as response:
        video = first_video(response.read().decode("utf-8", "replace"))
    if not video:
        webbrowser.open(search)
        return "Error: opened the search page but couldn't pick a video"
    webbrowser.open(f"https://www.youtube.com/watch?v={video}")
    return "Opened the video. To pause or resume, press_keys k in the browser window."


def get_time() -> str:
    return datetime.now().strftime("%A %d %B %Y, %H:%M")


def _schema(**props: str) -> dict:
    return {
        "type": "object",
        "properties": {k: {"type": "string", "description": v} for k, v in props.items()},
        "required": list(props),
    }


def default_tools() -> list[Tool]:
    names = ", ".join(config.apps())
    return [
        Tool("open_app", "Open an app, or switch to it if already open", _schema(name=f"Any installed app, e.g. {names}, Spotify"), open_app),
        Tool("open_new_window", "Open another copy, only if the user asks for a new one",
             _schema(name=f"Any installed app, e.g. {names}, Spotify"), open_new_window),
        Tool("open_website", "Open a web address", _schema(url="Full URL"), open_website, True),
        Tool("list_windows", "List windows with ids. Any window argument also accepts #id", _schema(), desktop.list_windows),
        Tool("focus_window", "Switch to a window", _schema(title="Part of its title"),
             desktop.focus_window),
        Tool("type_text", "Type text into the focused field of a window",
             _schema(window="Part of its title", text="Text to type"),
             desktop.type_text, True),
        Tool("list_controls", "List clickable buttons and menus in a window",
             _schema(window="Part of its title", search="Word to filter by, or empty"),
             controls.list_controls),
        Tool("press_keys", "Press a key or shortcut in a window, e.g. enter, ctrl+l, pagedown",
             _schema(window="Part of its title", keys="Like ctrl+s"), desktop.press_keys, True),
        Tool("close_app", "Close an app completely (all its windows)",
             _schema(name="App name, e.g. brave"), desktop.close_app, True),
        Tool("close_tab", "Close Brave browser tabs",
             _schema(name="Word in the tab title, 'others', or empty for the current tab"),
             controls.close_tab, True),
        Tool("close_window", "Close an app or window", _schema(window="Part of its title"),
             desktop.close_window, True),
        Tool("click_control", "Click one or more buttons that are visible now, in order",
             _schema(window="Part of its title",
                     names="Exact names from list_controls, separated by ;"),
             controls.click_control, True),
        Tool("look_at_screen", "Take a screenshot to see the user's screen", _schema(),
             desktop.screenshot, True),
        Tool("save_file", "Create or replace a text file",
             _schema(path="e.g. Desktop/notes.txt", content="Full content"), files.save_file, True),
        Tool("make_folder", "Create a folder", _schema(path="e.g. Desktop/Projects"),
             files.make_folder, True),
        Tool("delete_path", "Delete a file or folder (to the Recycle Bin)",
             _schema(path="e.g. Downloads/old.txt"), files.delete_path, True),
        Tool("read_file", "Read a text file", _schema(path="File path"), files.read_file, True),
        Tool("list_files", "List a folder", _schema(folder="e.g. Desktop or Downloads"),
             files.list_files, True),
        Tool("play_youtube", "Play a video or song on YouTube. Use this for any play request",
             _schema(query="What to play"), play_youtube, True),
        Tool("look_at_camera", "See the user through the webcam right now", _schema(),
             camera.latest, True),
        Tool("write_in_vscode", "Create a file, open it in VS Code and write it while the user "
             "watches. Use for any request to write code or text in VS Code",
             _schema(path="e.g. Desktop/hello.py", content="The whole file"),
             editor.write_in_vscode, True),
        Tool("calculate", "Do a sum and show it in Calculator",
             _schema(expression="e.g. 12*8"), calc.calculate),
        Tool("open_folder", "Show a folder in File Explorer",
             _schema(name="e.g. Downloads or Documents/College"), system.open_folder, True),
        Tool("open_fullscreen", "Open an app maximised and hide the avatar",
             _schema(name="App name"), system.open_fullscreen),
        Tool("show_face", "Bring the avatar window back", _schema(), system.show_face),
        Tool("volume", "Change the volume", _schema(change="up, down or mute"), system.volume),
        Tool("get_time", "Get the current date and time", _schema(), get_time),
    ]

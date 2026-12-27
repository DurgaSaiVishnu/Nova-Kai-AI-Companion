"""Predictable actions that never need the AI, each checked where Windows allows it."""
import os
import time

from . import desktop, files


def wait_window(find, seconds=6.0):
    end = time.monotonic() + seconds
    while True:
        found = find()
        if found or time.monotonic() > end or desktop.stopped.is_set():
            return found
        time.sleep(0.15)


def confirm_open(name: str) -> str:
    try:
        ok = wait_window(lambda: desktop.app_window(name) or desktop.rank(desktop._windows(), name))
        if ok:
            hwnd = ok if isinstance(ok, int) else ok[0][0]
            if desktop._user32().GetForegroundWindow() != hwnd:
                desktop._focus(f"#{hwnd}")
    except Exception:
        ok = None
    return f"Opened {name}." if ok else f"I launched {name}, but couldn't confirm its window."


def open_folder(name: str) -> str:
    path = files.resolve(name)
    if not path.is_dir():
        return f"Error: there is no folder at {path}"
    os.startfile(path)
    found = wait_window(lambda: desktop.rank(desktop._windows(), path.name))
    if not found:
        return f"Error: I asked Explorer for {path.name}, but no window appeared"
    desktop._focus(f"#{found[0][0]}")
    return f"Opened your {path.name} folder."


def open_fullscreen(name: str) -> str:
    from . import tools

    result = tools.open_app(name)
    if result.startswith(("Error", "Several")):
        return result
    found = wait_window(lambda: desktop.rank(desktop._windows(), name), 8)
    hwnd = desktop.app_window(name) or (found[0][0] if found else None)
    if not hwnd:
        return f"Error: I launched {name}, but found no window to maximise"
    desktop._focus(f"#{hwnd}")
    desktop._user32().ShowWindow(desktop.ctypes.c_void_p(hwnd), 3)  # maximise
    return f"{name} is maximised."


def show_face() -> str:
    from .windows import manager

    if not manager.bring_back():
        return "Error: VTube Studio isn't open"
    desktop._user32().ShowWindow(desktop._face(), 9)
    return "I'm back."


def volume(change: str) -> str:
    code = {"up": 0xAF, "down": 0xAE, "mute": 0xAD}[change]
    for _ in range(1 if change == "mute" else 5):
        desktop._user32().keybd_event(code, 0, 0, 0)
        desktop._user32().keybd_event(code, 0, 2, 0)
    return "Toggled mute." if change == "mute" else f"Turned the volume {change}."

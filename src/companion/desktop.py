"""Windows desktop actions: list/focus windows, type text, screenshot, F12 check."""
import ctypes
import logging
import os
import subprocess
import threading
import time

face_hidden = False  # True while an app is full screen
stopped = threading.Event()  # set by F12, cleared at the start of each turn


def _user32():
    return ctypes.windll.user32


class _KeyInput(ctypes.Structure):
    _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("extra", ctypes.c_void_p)]


class _InputUnion(ctypes.Union):
    _fields_ = [("key", _KeyInput), ("pad", ctypes.c_byte * 32)]


class _Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _InputUnion)]


def _send_char(code: int) -> None:
    for flags in (4, 6):  # unicode key down, then up
        event = _Input(1, _InputUnion(key=_KeyInput(0, code, flags, 0, None)))
        _user32().SendInput(1, ctypes.byref(event), ctypes.sizeof(event))


def _windows() -> list[tuple[int, str]]:
    user32, found = _user32(), []
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def visit(hwnd, _):
        length = user32.GetWindowTextLengthW(ctypes.c_void_p(hwnd))
        cloaked = ctypes.c_int(0)  # hidden Store-app windows still count as "visible"
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            ctypes.c_void_p(hwnd), 14, ctypes.byref(cloaked), 4)
        if length and not cloaked.value and user32.IsWindowVisible(ctypes.c_void_p(hwnd)):
            title = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(ctypes.c_void_p(hwnd), title, length + 1)
            found.append((hwnd, title.value))
        return True

    user32.EnumWindows(proc(visit), 0)
    return found


def rank(windows: list[tuple[int, str]], wanted: str) -> list[tuple[int, str]]:
    """Best matches first. Ties keep Windows' order, so the last used one wins."""
    wanted = wanted.strip().lower()
    if wanted.startswith("#"):  # an id from list_windows
        return [w for w in windows if f"#{w[0]}" == wanted]
    if not wanted:
        return []

    def score(title: str) -> int:
        title = title.lower()
        if title == wanted:
            return 0
        return 1 if title.endswith(("- " + wanted, "google " + wanted)) else 2

    return sorted((w for w in windows if wanted in w[1].lower()), key=lambda w: score(w[1]))


def app_window(name: str) -> int | None:
    """An already open window of this app, ignoring mere mentions in other titles."""
    wanted = {"vscode": "visual studio code"}.get(name.lower(), name.lower())
    for hwnd, title in rank(_windows(), wanted):
        if title.lower() == wanted or title.lower().endswith(("- " + wanted, "google " + wanted)):
            return hwnd
    return None


def list_windows() -> str:
    return "\n".join(f"#{hwnd} {title}" for hwnd, title in _windows()) or "No windows found"


def _focus(title: str) -> int:
    for _ in range(20):  # a freshly opened app can take a few seconds to appear
        matches = rank(_windows(), title)
        if matches or stopped.is_set():
            break
        time.sleep(0.25)
    if not matches:
        raise ValueError(f"No window matches '{title}'")
    user32, hwnd = _user32(), ctypes.c_void_p(matches[0][0])
    if user32.GetForegroundWindow() == matches[0][0]:
        return matches[0][0]  # already in front, no waiting
    user32.ShowWindow(hwnd, 9 if user32.IsIconic(hwnd) else 5)  # restore if minimised
    user32.keybd_event(0x12, 0, 0, 0)  # tap Alt so Windows allows the switch
    user32.SetForegroundWindow(hwnd)
    user32.keybd_event(0x12, 0, 2, 0)
    time.sleep(0.1)
    if user32.GetForegroundWindow() != matches[0][0]:
        user32.ShowWindow(hwnd, 6)
        user32.ShowWindow(hwnd, 9)
        time.sleep(0.3)
    if user32.GetForegroundWindow() != matches[0][0]:
        raise RuntimeError("Windows did not allow switching to that window")
    return matches[0][0]


def focus_window(title: str) -> str:
    _focus(title)
    return f"Switched to {title}"


def type_text(window: str, text: str) -> str:
    """Types into one window. No Enter or other control keys, so nothing gets sent."""
    hwnd = _focus(window)
    refuse_shells(hwnd)
    user32 = _user32()
    text = "".join(c for c in text if c.isprintable())
    data = text.encode("utf-16-le")
    for i in range(0, len(data), 2):
        if stopped.is_set() or user32.GetForegroundWindow() != hwnd:
            return f"Stopped after {i // 2} characters"
        code = int.from_bytes(data[i:i + 2], "little")
        _send_char(code)
        time.sleep(0.002)
    return "Typed"


def screenshot() -> bytes:
    import mss
    import mss.tools

    with mss.mss() as screen:
        shot = screen.grab(screen.monitors[1])  # primary monitor
        return mss.tools.to_png(shot.rgb, shot.size)


def f12_down() -> bool:
    return bool(_user32().GetAsyncKeyState(0x7B) & 0x8000)


SHELLS = ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS")
KEYS = {"enter": 13, "tab": 9, "esc": 27, "space": 32, "backspace": 8, "delete": 46,
        "home": 36, "end": 35, "pageup": 33, "pagedown": 34,
        "left": 37, "up": 38, "right": 39, "down": 40, "f5": 116, "f4": 115,
        **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}}
MODIFIERS = {"ctrl": 17, "shift": 16, "alt": 18}  # no Windows key on purpose


def title_of(window: str) -> str:
    try:
        return rank(_windows(), window)[0][1]
    except Exception:
        return window


def refuse_shells(hwnd) -> None:
    """Typing into a command prompt would be running arbitrary commands."""
    name = ctypes.create_unicode_buffer(256)
    _user32().GetClassNameW(ctypes.c_void_p(hwnd), name, 256)
    if name.value in SHELLS:
        raise ValueError("Controlling a terminal window is not allowed")


def parse_keys(keys: str) -> list[int]:
    *mods, key = [k.strip() for k in keys.lower().split("+")]
    if key not in KEYS or any(m not in MODIFIERS for m in mods):
        raise ValueError(f"Unsupported keys: {keys}")
    return [MODIFIERS[m] for m in mods] + [KEYS[key]]


def press_keys(window: str, keys: str) -> str:
    codes = parse_keys(keys)
    hwnd = _focus(window)
    refuse_shells(hwnd)
    if stopped.is_set():
        return "Stopped by the user (F12)."
    for code in codes:
        _user32().keybd_event(code, 0, 0, 0)
    for code in reversed(codes):
        _user32().keybd_event(code, 0, 2, 0)
    time.sleep(0.2)
    return f"Pressed {keys}"


def close_window(window: str) -> str:
    """Asks the window to close, like clicking X, so unsaved work still gets a prompt."""
    matches = rank(_windows(), window)
    if not matches:
        return f"Error: no window matches '{window}'"
    hwnd, title = matches[0]
    if title == "VTube Studio":
        return "Error: that window is my face, I won't close it"
    if title == "Companion":
        return "Error: I can't close my own window"
    _user32().PostMessageW(ctypes.c_void_p(hwnd), 0x10, 0, 0)  # WM_CLOSE
    time.sleep(1)
    if any(h == hwnd for h, _ in _windows()):
        return "Error: still open, probably asking to save. Use list_controls and ask the user."
    return f"Closed {title}"


FACE = "VTube Studio"


def _face():
    for hwnd, title in _windows():
        if title == FACE:
            return ctypes.c_void_p(hwnd)
    return None


def pin_face(bar_height: int, move: bool) -> bool:
    """Keep VTube Studio on top. With move=True, shrink it into the bottom-right corner."""
    user32, hwnd = _user32(), _face()
    if hwnd is None:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 4)  # restore without taking focus
    x = y = w = h = 0
    flags = 0x10 | 0x1 | 0x2  # no activate, keep size and position
    if move:
        area = (ctypes.c_long * 4)()
        user32.SystemParametersInfoW(48, 0, area, 0)  # screen minus taskbar
        left, top, right, bottom = area
        w, h = int((right - left) * 0.24), int((bottom - top) * 0.42)
        x, y = right - w, bottom - bar_height - h
        user32.ShowWindow(hwnd, 9)  # un-maximize so it can be resized
        flags = 0x10
    user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), x, y, w, h, flags)
    return True


def unpin_face() -> None:
    hwnd = _face()
    if hwnd is not None:
        _user32().SetWindowPos(hwnd, ctypes.c_void_p(-2), 0, 0, 0, 0, 0x13)


def place_on_face(box_hwnd: int) -> bool:
    """Move our own box to the bottom of the avatar. Never touches VTube Studio."""
    face = _face()
    if face is None:
        return False
    user32, box = _user32(), ctypes.c_void_p(box_hwnd)
    if user32.IsIconic(face):
        return True  # leave it minimised; the box stays where it is
    target, own = (ctypes.c_long * 4)(), (ctypes.c_long * 4)()
    user32.GetWindowRect(face, target)
    user32.GetWindowRect(box, own)
    x = (target[0] + target[2] - (own[2] - own[0])) // 2
    y = target[3] - (own[3] - own[1]) - 8
    if (x, y) != (own[0], own[1]):
        user32.SetWindowPos(box, ctypes.c_void_p(-1), x, y, 0, 0, 0x11)
    return True


def face_is_fullscreen() -> bool:
    face, user32 = _face(), _user32()
    if face is None:
        return False
    rect = (ctypes.c_long * 4)()
    user32.GetWindowRect(face, rect)
    return (rect[2] - rect[0] >= user32.GetSystemMetrics(0)
            and rect[3] - rect[1] >= user32.GetSystemMetrics(1))


def key_down(code: int) -> bool:
    return bool(_user32().GetAsyncKeyState(code) & 0x8000)


ALIASES = {"brave browser": "brave", "google chrome": "chrome", "edge": "msedge",
           "microsoft edge": "msedge", "vscode": "code", "vs code": "code",
           "file explorer": "explorer", "visual studio code": "code", "word": "winword", "powerpoint": "powerpnt", "brave": "brave"}
# These hide in the tray when "closed", so their background program is ended too
TRAY = {"discord", "spotify", "steam", "telegram", "whatsapp"}


def program_of(hwnd) -> str:
    """Name of the program that owns a window, e.g. 'brave'."""
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = ctypes.c_void_p
    pid = ctypes.c_ulong()
    _user32().GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)
    if not handle or pid.value == os.getpid():
        return ""
    path, size = ctypes.create_unicode_buffer(520), ctypes.c_ulong(520)
    kernel32.QueryFullProcessImageNameW(ctypes.c_void_p(handle), 0, path, ctypes.byref(size))
    kernel32.CloseHandle(ctypes.c_void_p(handle))
    return path.value.rsplit("\\", 1)[-1].lower().removesuffix(".exe")


# Safe to end outright: browsers restore their tabs, the rest save as they go


def app_windows(name: str, windows: list, program) -> list:
    """Every window belonging to an app, by program name or the end of its title."""
    wanted = name.lower().strip()
    exe = ALIASES.get(wanted, wanted)
    return [(h, t) for h, t in windows
            if t not in ("Program Manager", "Companion", FACE)
            and ((exe and program(h).startswith(exe)) or t.lower() == wanted or t.lower().endswith("- " + wanted))]


# Safe to force: browsers restore their tabs, and chat or music apps keep nothing unsaved
FORCE = TRAY | {"brave", "chrome", "msedge", "firefox", "opera"}


def close_app(name: str) -> str:
    """Close every window of an app, without fixed waiting."""
    wanted = name.lower().strip()
    exe = ALIASES.get(wanted, wanted)
    found = app_windows(name, _windows(), program_of)
    for hwnd, _ in found:
        _user32().PostMessageW(ctypes.c_void_p(hwnd), 0x10, 0, 0)  # WM_CLOSE
    left = found
    for _ in range(10):  # returns as soon as the windows are gone, 1 s at most
        if not left:
            break
        time.sleep(0.1)
        left = app_windows(name, _windows(), program_of)
    if exe in FORCE:  # also ends background and tray processes
        done = subprocess.run(["taskkill", "/F", "/T", "/IM", f"{exe}.exe"],
                              capture_output=True)
        if done.returncode == 0:
            return f"Closed {name}."
        left = app_windows(name, _windows(), program_of)
    if left:
        return f"{name} is still open. It may be asking to save: {left[0][1]}"
    return f"Closed {name}." if found else f"Error: {name} doesn't seem to be open"


def log_failure(message: str) -> None:
    logging.getLogger(__name__).exception(message)


def shrink_face() -> bool:
    """Put VTube Studio in the bottom-right corner, on top, and check that it got there."""
    user32, hwnd = _user32(), _face()
    if hwnd is None:
        return False
    area = (ctypes.c_long * 4)()
    user32.SystemParametersInfoW(48, 0, area, 0)  # screen minus taskbar
    left, top, right, bottom = area
    w, h = int((right - left) * 0.24), int((bottom - top) * 0.42)
    for attempt in (1, 2):
        for _ in range(3):  # minimised-then-maximised needs two restores
            if user32.IsIconic(hwnd) or user32.IsZoomed(hwnd):
                user32.ShowWindow(hwnd, 9)
        user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), right - w, bottom - h, w, h, 0x60)
        time.sleep(0.3)
        rect = (ctypes.c_long * 4)()
        user32.GetWindowRect(hwnd, rect)
        if rect[2] - rect[0] <= (right - left) * 0.4:
            return True
        if attempt == 1:  # Unity fullscreen ignores resizing: Alt+Enter leaves it
            user32.SetForegroundWindow(hwnd)
            for code, flag in ((0x12, 0), (0x0D, 0), (0x0D, 2), (0x12, 2)):
                user32.keybd_event(code, 0, flag, 0)
            time.sleep(1)
    log = logging.getLogger(__name__)
    log.warning("VTube Studio would not shrink; it is %sx%s", rect[2] - rect[0], rect[3] - rect[1])
    return False

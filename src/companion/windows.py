"""One place that remembers window states and puts them back."""
import ctypes
import json
import logging
import threading
import time
from contextlib import contextmanager

from . import config, desktop

SAVED = config.ROOT / "data" / "window.json"
MAXIMISED = 3


class _Placement(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint), ("flags", ctypes.c_uint), ("show", ctypes.c_uint),
                ("points", ctypes.c_long * 4), ("rect", ctypes.c_long * 4)]


class Win32:
    def face(self):
        found = desktop._face()
        return found.value if found else None

    def get(self, hwnd) -> dict:
        u, p = desktop._user32(), _Placement(length=ctypes.sizeof(_Placement))
        u.GetWindowPlacement(ctypes.c_void_p(hwnd), ctypes.byref(p))
        rect, screen = (ctypes.c_long * 4)(), (ctypes.c_long * 10)(40)
        u.GetWindowRect(ctypes.c_void_p(hwnd), rect)
        u.MonitorFromWindow.restype = ctypes.c_void_p
        u.GetMonitorInfoW(ctypes.c_void_p(u.MonitorFromWindow(ctypes.c_void_p(hwnd), 2)), screen)
        captioned = u.GetWindowLongW(ctypes.c_void_p(hwnd), -16) & 0x00C00000 == 0x00C00000
        if u.IsIconic(ctypes.c_void_p(hwnd)):
            state = "minimised"
        elif (not captioned and rect[0] <= screen[1] and rect[1] <= screen[2]
              and rect[2] >= screen[3] and rect[3] >= screen[4]):
            state = "fullscreen"  # borderless or exclusive
        else:
            big = ((rect[2] - rect[0]) * (rect[3] - rect[1])
                   >= 0.8 * (screen[3] - screen[1]) * (screen[4] - screen[2]))
            state = "maximised" if big or u.IsZoomed(ctypes.c_void_p(hwnd)) else "windowed"
        return {"state": state, "show": p.show, "flags": p.flags,
                "rect": list(p.rect), "screen_rect": list(rect)}

    def restore(self, hwnd, saved: dict) -> None:
        p = _Placement(ctypes.sizeof(_Placement), saved["flags"],
                       MAXIMISED if saved["show"] == MAXIMISED else 4,  # 4 = don't activate
                       (-1, -1, -1, -1), tuple(saved["rect"]))
        desktop._user32().SetWindowPlacement(ctypes.c_void_p(hwnd), ctypes.byref(p))

    def minimise(self, hwnd) -> bool:
        """Same request as the title-bar button, then check Windows really did it."""
        u, window = desktop._user32(), ctypes.c_void_p(hwnd)
        u.PostMessageW(window, 0x112, 0xF020, 0)  # WM_SYSCOMMAND, SC_MINIMIZE
        for _ in range(20):
            if u.IsIconic(window):
                break
            time.sleep(0.05)
        else:
            u.ShowWindow(window, 6)  # SW_MINIMIZE
        done = bool(u.IsIconic(window))
        logging.info("VTube Studio after minimise: minimised=%s visible=%s",
                     done, bool(u.IsWindowVisible(window)))
        return done

    def shrink(self) -> bool:
        return desktop.shrink_face()

    def unpin(self, hwnd):
        desktop._user32().SetWindowPos(ctypes.c_void_p(hwnd), ctypes.c_void_p(-2),
                                       0, 0, 0, 0, 0x13)

    def foreground(self):
        return desktop._user32().GetForegroundWindow()

    def bring_forward(self, hwnd):
        u = desktop._user32()
        u.keybd_event(0x12, 0, 0, 0)
        u.SetForegroundWindow(ctypes.c_void_p(hwnd))
        u.keybd_event(0x12, 0, 2, 0)


class WindowManager:
    def __init__(self, api=None):
        self.api, self.lock, self.launches = api or Win32(), threading.RLock(), 0

    @contextmanager
    def stepping_aside(self):
        """Before a launch, move a screen-covering avatar to the corner. It stays there."""
        with self.lock:
            try:
                face = self.api.face()
                if face:
                    state = self.api.get(face)
                    logging.info("VTube Studio before launch: %s", state["state"])
                    if state["state"] in ("fullscreen", "maximised"):
                        self.before = state
                        if not self.api.shrink():
                            self.api.unpin(face)
                            self.api.minimise(face)
            except Exception:
                desktop.log_failure("could not move VTube Studio")
            try:
                yield {}
            finally:
                self.launches += 1

    def bring_back(self) -> bool:
        """Only when the user asks."""
        face = self.api.face()
        if face and getattr(self, "before", None):
            self.api.restore(face, self.before)
        return bool(face)

    def face_covers_screen(self) -> bool:
        face = self.api.face()
        return bool(face) and self.api.get(face)["state"] in ("fullscreen", "maximised")

    def enter_compact(self) -> bool:
        face = self.api.face()
        if not face:
            return False
        state = self.api.get(face)
        if state["state"] in ("fullscreen", "maximised"):
            self.before = state
        return self.api.shrink()


manager = WindowManager()

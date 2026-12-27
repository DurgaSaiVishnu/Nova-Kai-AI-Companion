"""Click-through captions that follow what is being spoken."""
import os
import time

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QLabel

from . import desktop


def option(name: str, default: str) -> str:
    return os.getenv(f"SUBTITLE_{name}", default)


class Subtitles(QLabel):
    def __init__(self, speaker, anchor):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.speaker, self.anchor = speaker, anchor  # anchor() -> QRect of Kai, or None
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignCenter)
        self.last, self.spoke_at, self.hover_at = "", -999.0, -999.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(80)

    def spoken(self, now: float) -> tuple[str, bool]:
        """Words reached so far, paced across each audio clip's length."""
        out, talking = [], False
        for text, start, length in list(self.speaker.captions):
            words = text.split()
            done = min(1.0, (now - start) / max(length, 0.1))
            talking = talking or done < 1
            out += words[:max(1, round(len(words) * done))]
        return " ".join(out), talking

    def tick(self):
        now = time.monotonic()
        text, talking = self.spoken(now)
        if text:
            self.last = text
        if talking:
            self.spoke_at = now
        rect = self.anchor()
        # only while speaking; no anchor means Kai is minimised or small
        if rect is None or not self.last or now - self.spoke_at > float(option("HOLD", "0.6")):
            return self.hide()
        screen = self.screen_for(rect)
        compact = rect.width() < screen.width() * 0.4
        if not self.place(self.last, rect, screen, compact, False):
            return self.hide()
        self.setWindowOpacity(float(option("OPACITY", "0.85")))
        self.show()

    def screen_for(self, rect: QRect) -> QRect:
        return (QGuiApplication.screenAt(rect.center())
                or QGuiApplication.primaryScreen()).availableGeometry()

    def wrapped(self, text: str, width: int) -> QRect:
        return self.fontMetrics().boundingRect(
            QRect(0, 0, width, 10000), Qt.TextWordWrap, text)

    def page(self, text: str, width: int, lines: int) -> str:
        """Cuts speech into segments of `lines` lines; returns the one being spoken."""
        limit, page = self.fontMetrics().lineSpacing() * lines, ""
        for word in (w[i:i + 18] for w in text.split() for i in range(0, len(w), 18)):
            longer = f"{page} {word}".strip()
            if page and self.wrapped(longer, width).height() > limit:
                page = word
            else:
                page = longer
        return page

    def place(self, text, rect: QRect, screen: QRect, compact: bool, hovered: bool) -> bool:
        size = int(option("SIZE", "18")) - (4 if compact else 0)
        self.setStyleSheet("background:#101114; color:white; padding:8px;"
                           f"border-radius:10px; font-size:{size}px")
        self.ensurePolished()
        lines = 1  # a single line that moves on as the speech does
        widest = int(option("MAX_WIDTH", "280" if compact else "560"))
        widest = min(widest, max(rect.width(), 180), screen.width() - 16)
        shown = self.page(text, widest - 20, lines)
        used = self.wrapped(shown, widest - 20)
        self.setText(shown)
        width = min(widest, used.width() + 24)  # no empty space around short text
        height = min(used.height(), self.fontMetrics().lineSpacing() * lines) + 20
        self.setFixedSize(width, height)

        def inside_x(x):
            return max(screen.left(), min(x, screen.right() - width + 1))

        def inside_y(y):
            return max(screen.top(), min(y, screen.bottom() - height + 1))

        middle = inside_x(rect.center().x() - width // 2)
        above = (middle, rect.top() - height - 6)
        below = (middle, rect.bottom() + 7)
        left = (rect.left() - width - 6, inside_y(rect.top()))
        right = (rect.right() + 7, inside_y(rect.top()))
        order = [above, left, right] if compact else [below, above, left, right]
        if option("POSITION", "auto") == "top":
            order.insert(0, above)
        for x, y in order:  # first spot that is on screen and clear of Kai
            box = QRect(x, y, width, height)
            if screen.contains(box) and not box.intersects(rect):
                self.move(x, y)
                return True
        if compact:
            return False  # better no bubble than one covering the character
        self.move(middle, inside_y(rect.bottom() - height - 8))  # Kai fills the screen
        return True


def kai_rect(window):
    """Where Kai is now: VTube Studio if it's running, else the chat window. None = hidden."""
    try:
        if desktop._face() is not None:
            return face_rect()
    except Exception:
        pass  # not Windows
    if window.isVisible() and not window.isMinimized():
        return window.frameGeometry()
    return None


def face_rect() -> QRect | None:
    """VTube Studio's rectangle in Qt units (primary monitor)."""
    try:
        face = desktop._face()
        if not face or desktop._user32().IsIconic(face):
            return None
        r = (desktop.ctypes.c_long * 4)()
        desktop._user32().GetWindowRect(face, r)
        small = r[2] - r[0] < desktop._user32().GetSystemMetrics(0) * 0.4
        if small and not desktop._user32().IsZoomed(face):
            return None  # shrunk to the corner: no subtitles at all
        s = QGuiApplication.primaryScreen().devicePixelRatio()
        return QRect(int(r[0] / s), int(r[1] / s), int((r[2] - r[0]) / s), int((r[3] - r[1]) / s))
    except Exception:
        return None

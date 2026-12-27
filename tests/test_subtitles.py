import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication

from companion.subtitles import Subtitles


def test_progress_hover_and_no_focus(monkeypatch):
    app = QApplication.instance() or QApplication([])
    speaker = type("S", (), {"captions": [("one two three four", time.monotonic() - 1, 2.0)]})()
    subs = Subtitles(speaker, lambda: QRect(0, 0, 100, 100))
    monkeypatch.setattr(QCursor, "pos", staticmethod(lambda: QPoint(5000, 5000)))
    subs.tick()
    assert subs.text() == "one two" and subs.isVisible()
    flags = subs.windowFlags()
    assert flags & Qt.WindowTransparentForInput and flags & Qt.WindowDoesNotAcceptFocus
    speaker.captions, subs.spoke_at = [], time.monotonic() - 60
    subs.tick()
    assert not subs.isVisible()
    monkeypatch.setattr(QCursor, "pos", staticmethod(lambda: QPoint(50, 50)))
    subs.tick()
    assert not subs.isVisible()  # hovering no longer brings it back


def test_minimise_restore_resize_and_long_text(monkeypatch):
    from PySide6.QtWidgets import QWidget
    from companion import desktop
    from companion.subtitles import kai_rect

    monkeypatch.setattr(desktop, "_face", lambda: None)  # even if VTube Studio is open

    app = QApplication.instance() or QApplication([])
    window = QWidget()
    window.setGeometry(100, 100, 300, 200)
    window.show()
    speaker = type("S", (), {"captions": [("word " * 200 + "x" * 80, time.monotonic() - 9, 1)]})()
    subs = Subtitles(speaker, lambda: kai_rect(window))
    subs.spoke_at = time.monotonic()  # it has just finished speaking
    subs.tick()
    assert subs.isVisible() and subs.width() <= 560
    assert subs.height() <= subs.fontMetrics().lineSpacing() * 6 + 24
    for _ in range(20):
        window.showMinimized()
        subs.tick()
        assert not subs.isVisible()
        window.showNormal()
        subs.tick()
        assert subs.isVisible()
    before = subs.pos()
    window.resize(400, 320)
    app.processEvents()
    subs.tick()
    assert subs.pos() != before
    overlays = [w for w in app.topLevelWidgets() if w is subs]
    assert len(overlays) == 1
    subs.close()


def test_compact_bubble_is_small_and_never_covers_kai():
    app = QApplication.instance() or QApplication([])
    subs = Subtitles(type("S", (), {"captions": []})(), lambda: None)
    screen = QRect(0, 0, 1600, 900)
    words = "this is a long spoken response " * 30
    for rect in (QRect(1216, 522, 384, 378), QRect(0, 522, 384, 378), QRect(1216, 0, 384, 378)):
        assert subs.place(words, rect, screen, True, False)
        box = subs.geometry()
        assert not box.intersects(rect) and screen.contains(box)
        assert box.width() <= 280 and box.height() <= subs.fontMetrics().lineSpacing() * 2 + 20
    assert len(subs.page(words, 260, 2)) < len(words) / 5  # split into segments
    subs.place("Hi.", QRect(1216, 522, 384, 378), screen, True, False)
    assert subs.width() < 100


def test_no_subtitles_when_vtube_studio_is_small_or_minimised(monkeypatch):
    from companion import desktop, subtitles

    QApplication.instance() or QApplication([])

    class User32:
        iconic, width = False, 300

        def IsIconic(self, hwnd):
            return self.iconic

        def IsZoomed(self, hwnd):
            return False

        def GetSystemMetrics(self, index):
            return 1600

        def GetWindowRect(self, hwnd, r):
            r[0], r[1], r[2], r[3] = 0, 0, self.width, 400

    fake = User32()
    monkeypatch.setattr(desktop, "_face", lambda: 1)
    monkeypatch.setattr(desktop, "_user32", lambda: fake)
    assert subtitles.face_rect() is None  # small corner window
    fake.width = 1600
    assert subtitles.face_rect() is not None
    fake.iconic = True
    assert subtitles.face_rect() is None

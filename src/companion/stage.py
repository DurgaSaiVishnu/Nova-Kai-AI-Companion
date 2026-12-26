"""A tiny text box floating on the VTube Studio window."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QWidget

from . import desktop


class StageBar(QWidget):
    def __init__(self, window):
        super().__init__(None, Qt.WindowStaysOnTopHint | Qt.Tool | Qt.FramelessWindowHint)
        self.window_ = window
        self.setStyleSheet("background:#1e1f22; color:#ffffff; font-size:13px")
        self.entry = QLineEdit(placeholderText="Message...")
        back = QPushButton("×")
        back.setFixedWidth(24)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.entry)
        layout.addWidget(back)
        self.setFixedSize(280, 34)
        self.entry.returnPressed.connect(self.send)
        back.clicked.connect(self.leave)
        QShortcut(QKeySequence("Esc"), self, self.leave)
        self.follow = QTimer(self)
        self.follow.timeout.connect(lambda: desktop.place_on_face(int(self.winId())))

    def send(self):
        text = self.entry.text().strip()
        self.entry.clear()
        if text:
            self.entry.setPlaceholderText("Thinking...")
            self.window_.submit(text)

    def answered(self, answer: str):
        self.entry.setPlaceholderText(answer[:60] if answer.startswith("[error]") else "Message...")

    def enter(self):
        self.show()
        if not desktop.pin_face(0, move=True):  # once: small window, bottom right
            self.hide()
            QMessageBox.information(self.window_, "Stage mode", "Open VTube Studio first.")
            return
        desktop.place_on_face(int(self.winId()))
        if desktop.face_is_fullscreen():
            QMessageBox.information(
                None, "VTube Studio is fullscreen",
                "Turn off fullscreen in VTube Studio's settings, then enter Stage mode again.")
            return self.leave()
        self.follow.start(300)
        self.window_.mic.setChecked(True)  # F9 works while you're in any app
        self.window_.hide()
        self.entry.setFocus()

    def leave(self):
        self.follow.stop()
        desktop.unpin_face()
        self.hide()
        self.window_.show()

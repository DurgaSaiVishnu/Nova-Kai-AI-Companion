import html
import logging
import os
import time
import re
import threading
from pathlib import Path

from PySide6.QtCore import QSettings, QThread, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QCheckBox, QHBoxLayout, QListWidget, QListWidgetItem, QApplication, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTextEdit, QVBoxLayout, QWidget)

from . import config, desktop
from .stage import StageBar
from .subtitles import Subtitles, kai_rect
from .windows import manager
from .brain import quick_commands
from .router import needs_tools
from .camera import Camera, change, latest
from .tools import PERMISSIONS
from .avatar import Avatar
from .vts import VTubeLink
from .voice import Listener, Speaker


class Worker(QThread):
    """Runs one chat turn off the UI thread so the window never freezes."""
    done = Signal(str)
    sentence = Signal(str, str)

    def __init__(self, brain, text):
        super().__init__()
        self.brain, self.text = brain, text

    def run(self):
        try:
            self.done.emit(self.brain.chat(self.text, self.sentence.emit))
        except Exception as exc:
            logging.exception("chat failed")
            self.done.emit(f"[error] {exc}")


class SideWorker(QThread):
    done = Signal(str, str, str)  # question, mood, answer

    def __init__(self, brain, text, task):
        super().__init__()
        self.brain, self.text, self.task = brain, text, task

    def run(self):
        try:
            self.done.emit(self.text, *self.brain.side_chat(self.text, self.task))
        except Exception as exc:
            logging.exception("side chat failed")
            self.done.emit(self.text, "sad", f"[error] {exc}")


class IdleWorker(QThread):
    done = Signal(str, str)  # mood, remark

    def __init__(self, brain):
        super().__init__()
        self.brain = brain

    def run(self):
        try:
            self.done.emit(*self.brain.initiate())
        except Exception:
            logging.exception("could not start a conversation")


class CameraWorker(QThread):
    done = Signal(str, str)

    def __init__(self, brain, image):
        super().__init__()
        self.brain, self.image = brain, image

    def run(self):
        try:
            self.done.emit(*self.brain.see(self.image))
        except Exception:
            logging.exception("camera reaction failed")


class Window(QWidget):
    ask = Signal(str, object)
    heard = Signal(str)
    voice_status = Signal(str)
    vts_connected = Signal(bool)

    def __init__(self, brain):
        super().__init__()
        self.brain = brain
        self.setWindowTitle("Companion")
        self.resize(760, 800)
        self.log, self.entry, self.status = QTextEdit(readOnly=True), QLineEdit(), QLabel("Ready")
        self.entry.setPlaceholderText("Say something and press Enter")
        self.log.setStyleSheet("background:#1e1f22; color:#ffffff; border:none; font-size:14px")
        columns = QHBoxLayout(self)
        side, layout = QVBoxLayout(), QVBoxLayout()
        columns.addLayout(side, 1)
        columns.addLayout(layout, 3)
        self.chat_list = QListWidget()
        new, clear, delete = (QPushButton(t) for t in ("New chat", "Clear chat", "Delete chat"))
        for widget in (new, self.chat_list, clear, delete):
            side.addWidget(widget)
        self.chat_buttons = (new, self.chat_list, clear, delete)
        new.clicked.connect(self.new_chat)
        clear.clicked.connect(lambda: self.remove("Clear", self.brain.memory.clear))
        delete.clicked.connect(lambda: self.remove("Delete", self.brain.memory.delete_chat))
        self.chat_list.itemClicked.connect(self.open_chat)
        self.mic = QPushButton("Mic", checkable=True)
        stop = QPushButton("Stop")
        self.voice_replies = QCheckBox("Voice replies", checked=True)
        self.speaker, self.listener, self.pending, self.busy = Speaker(), None, [], False
        self.side, self.task = None, ""
        self.avatar = Avatar(self.speaker.level)
        live = None
        if config.LIVE2D_MODEL:
            try:
                from .live2d_avatar import Live2DAvatar
                if not Path(config.LIVE2D_MODEL).is_file():
                    raise FileNotFoundError(config.LIVE2D_MODEL)
                live = Live2DAvatar(self.speaker.level, config.LIVE2D_MODEL)
            except Exception:
                logging.exception("Live2D model not loaded, using the drawn face")
        if live:  # its own column: chats | model | conversation
            self.avatar = live
            columns.insertWidget(1, live, 3)
            self.resize(1200, 700)
        for widget in (*([] if live else [self.avatar]), self.log, self.entry, self.mic, stop, self.voice_replies, self.status):
            layout.addWidget(widget)
        self.mic.toggled.connect(self.toggle_mic)
        self.camera_box, self.preview = QCheckBox("Camera reactions"), QLabel()
        self.preview.hide()
        layout.addWidget(self.camera_box)
        layout.addWidget(self.preview)
        self.camera = Camera(self.camera_frame)
        self.camera_box.toggled.connect(self.toggle_camera)
        self.seen, self.last_reaction = b"", 0.0
        self.language = QComboBox()
        self.language.addItem("Speak: English", "en")
        self.language.addItem("Speak: తెలుగు (Telugu)", "te")
        os.environ["WHISPER_LANGUAGE"] = "en"  # every launch starts in English
        self.language.currentIndexChanged.connect(
            lambda _: os.environ.update(WHISPER_LANGUAGE=self.language.currentData()))
        layout.addWidget(self.language)
        self.stage = StageBar(self)
        self.seen_launches = 0
        where = QSettings("Companion", "Kai")
        self.restoreGeometry(where.value("geometry", self.saveGeometry()))
        if os.getenv("SUBTITLES", "true").lower() == "true":
            self.subtitles = Subtitles(
                self.speaker, lambda: kai_rect(self))
            screen = QApplication.primaryScreen()
            screen.availableGeometryChanged.connect(self.sync_subtitles)
            screen.logicalDotsPerInchChanged.connect(self.sync_subtitles)
        stage_button = QPushButton("Stage mode")
        stage_button.clicked.connect(self.stage.enter)
        layout.addWidget(stage_button)
        stop.clicked.connect(self.stop_task)
        self.heard.connect(self.submit)
        self.voice_status.connect(self.status.setText)
        self.entry.returnPressed.connect(self.send)
        self.ask.connect(self.show_confirm)
        brain.tools.confirm = self.confirm
        self.hotkey = QTimer(self)
        self.hotkey.timeout.connect(self.check_stop)
        self.hotkey.start(50)
        self.vts_connected.connect(lambda on: self.avatar.setVisible(not on))
        if config.VTS:  # the built-in face hides while VTube Studio is connected
            VTubeLink(self.speaker.level, lambda: self.avatar.mood,
                      self.vts_connected.emit).start()
        self.refresh()
        self.unanswered = 0
        self.idle = QTimer(self)
        self.idle.timeout.connect(self.talk_first)
        if config.IDLE_SECONDS:
            self.idle.start(config.IDLE_SECONDS * 1000)

    def refresh(self):
        """Redraw the chat list and the open chat."""
        memory = self.brain.memory
        self.chat_list.clear()
        for chat_id, title in memory.chats():
            item = QListWidgetItem(title)
            item.setData(256, chat_id)
            self.chat_list.addItem(item)
            if chat_id == memory.chat_id:
                self.chat_list.setCurrentItem(item)
        self.log.clear()
        for role, text in memory.recent(200):
            self.show_line("You" if role == "user" else config.NAME, text)

    def new_chat(self):
        if self.brain.memory.recent(1):  # don't pile up empty chats
            self.brain.memory.new_chat()
        self.speaker.stop()
        self.refresh()

    def open_chat(self, item):
        self.speaker.stop()
        self.brain.memory.chat_id = item.data(256)
        self.refresh()

    def remove(self, verb, action):
        if QMessageBox.question(self, verb, f"{verb} this chat? This cannot be undone.") \
                == QMessageBox.Yes:
            self.speaker.stop()
            action()
            self.refresh()

    def lock_chats(self, locked):
        """No switching mid-reply, so the answer is saved in the right chat."""
        for widget in self.chat_buttons:
            widget.setEnabled(not locked)

    def rest_face(self):
        if not self.busy:
            self.avatar.mood = "listening" if self.mic.isChecked() else "idle"

    def ask_permissions(self):
        """A checklist at launch. Anything left unticked is asked about later."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Permissions for this session")
        layout = QVBoxLayout(dialog)
        boxes = {key: QCheckBox(label) for key, label in PERMISSIONS.items()}
        everything = QCheckBox("Select all")
        everything.toggled.connect(lambda on: [b.setChecked(on) for b in boxes.values()])
        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(dialog.accept)
        note = QLabel("Spending money is always asked. F12 cancels all permissions.")
        for widget in (everything, *boxes.values(), note, buttons):
            layout.addWidget(widget)
        if dialog.exec():
            self.brain.tools.allowed = {k for k, box in boxes.items() if box.isChecked()}

    def toggle_camera(self, on):
        if on and "camera" not in self.brain.tools.allowed:
            if not self.confirm_now(PERMISSIONS["camera"] + ". Allow?"):
                return self.camera_box.setChecked(False)
            self.brain.tools.allowed.add("camera")
        if on and not self.camera.start():
            self.status.setText("No camera found")
            return self.camera_box.setChecked(False)
        if not on:
            self.camera.stop()
        self.seen, self.last_reaction = b"", 0.0
        self.preview.setVisible(on)

    def confirm_now(self, question):
        return QMessageBox.question(self, "Permission", question) == QMessageBox.Yes

    def camera_frame(self, image, small):
        """React when the picture changes noticeably, at most every CAMERA_SECONDS."""
        self.preview.setPixmap(QPixmap.fromImage(image.scaledToWidth(180)))
        wait = int(os.getenv("CAMERA_SECONDS", "30"))
        thinking = getattr(self, "watcher", None) is not None and self.watcher.isRunning()
        if (self.busy or thinking or self.entry.text() or self.speaker.level() > 0
                or time.monotonic() - self.last_reaction < wait
                or (self.seen and change(self.seen, small) < 12)):
            return
        self.seen, self.last_reaction = small, time.monotonic()
        self.watcher = CameraWorker(self.brain, latest())
        self.watcher.done.connect(self.idle_remark)
        self.watcher.start()

    def sync_subtitles(self, *_):
        if hasattr(self, "subtitles"):
            self.subtitles.tick()

    def changeEvent(self, event):
        super().changeEvent(event)
        self.sync_subtitles()  # minimise and restore take effect at once

    def moveEvent(self, event):
        super().moveEvent(event)
        self.sync_subtitles()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.sync_subtitles()

    def closeEvent(self, event):
        QSettings("Companion", "Kai").setValue("geometry", self.saveGeometry())
        self.stage.follow.stop()
        if self.stage.isVisible():
            self.stage.leave()
        if hasattr(self, "subtitles"):
            self.subtitles.close()
        super().closeEvent(event)

    def check_stop(self):
        if desktop.f12_down() and (self.busy or self.mic.isChecked()):
            desktop.stopped.set()
            self.brain.tools.allowed.clear()
            self.camera_box.setChecked(False)
            self.pending.clear()
            self.mic.setChecked(False)
            self.speaker.stop()
            self.status.setText("Stopped (F12)")

    def show_line(self, who, text):
        """One bubble per message, always added at the end."""
        mine = who == "You"
        body = html.escape(text.strip())
        body = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", body).replace("\n", "<br>")
        side, colour = ("right", "#2f5d8a") if mine else ("left", "#383a40")
        self.log.append(
            f'<table align="{side}" cellpadding="9" style="margin-bottom:8px">'
            f'<tr><td bgcolor="{colour}" style="color:#ffffff">'
            f'<b>{who}</b><br>{body}</td></tr></table>')
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())

    def send(self):
        text = self.entry.text().strip()
        self.entry.clear()
        if text:
            self.submit(text)

    def submit(self, text, shown=False):
        """Typed and spoken input both arrive here."""
        self.unanswered = 0
        if config.IDLE_SECONDS:
            self.idle.start()  # restart the quiet timer
        self.speaker.stop()
        if not shown:
            self.show_line("You", text)  # visible at once, even if it has to wait
        if self.busy:
            if text.lower().strip(" .!") in ("stop", "cancel"):
                self.stop_task()
            elif self.side and self.side.isRunning():
                self.pending.append(text)
            else:
                self.side = SideWorker(self.brain, text, self.task)
                self.side.done.connect(self.side_receive)
                self.side.start()
            return
        self.busy, self.task = True, text
        self.lock_chats(True)
        self.status.setText("Working... (Stop or F12 cancels)")
        self.avatar.mood = "thinking"
        self.worker = Worker(self.brain, text)
        self.worker.done.connect(self.receive)
        self.worker.sentence.connect(self.speak_part)
        self.voice_feed = None
        if self.voice_replies.isChecked() and needs_tools(text) and not quick_commands(text):
            self.speaker.say("On it.")
        self.worker.start()

    def talk_first(self):
        # Stays quiet while busy, while you type, or after being ignored twice.
        if self.busy or self.entry.text() or self.unanswered >= 2:
            return
        self.unanswered += 1
        self.idler = IdleWorker(self.brain)
        self.idler.done.connect(self.idle_remark)
        self.idler.start()

    def idle_remark(self, mood, answer):
        if not self.busy:
            self.brain.memory.add("assistant", answer)
            self.reply(answer, mood)

    def stop_task(self):
        if self.busy:
            desktop.stopped.set()
            self.pending.clear()
        self.speaker.stop()

    def side_receive(self, question, mood, answer):
        if answer.strip().upper().startswith("LATER"):
            self.pending.append(question)
            self.show_line(config.NAME, "I'll do that right after this.")
        else:
            if not answer.startswith("[error]"):
                self.brain.memory.add("user", question)
                self.brain.memory.add("assistant", answer)
            self.reply(answer, mood)
        if not self.busy:
            self.next_pending()

    def receive(self, answer):
        self.busy = False
        launched, self.seen_launches = manager.launches != self.seen_launches, manager.launches
        if launched:  # leave the new app in front; never stay maximised
            if self.isMaximized():
                self.showNormal()
        self.reply(answer, "sad" if answer.startswith("[error]") else self.brain.mood)
        self.status.setText("Listening" if self.mic.isChecked() else "Ready")
        self.next_pending()

    def speak_part(self, mood, text):
        if self.voice_replies.isChecked():
            if self.voice_feed is None:
                self.voice_feed = self.speaker.stream(mood)
            self.avatar.mood = mood
            self.voice_feed.put(text)

    def reply(self, answer, mood):
        self.show_line(config.NAME, answer)
        self.stage.answered(answer)
        self.avatar.mood = mood
        QTimer.singleShot(8000, self.rest_face)
        if getattr(self, "voice_feed", None):  # already being spoken
            self.voice_feed.put(None)
            self.voice_feed = None
        elif self.voice_replies.isChecked() and not answer.startswith("[error]"):
            self.speaker.say(answer, mood)

    def next_pending(self):
        if self.side and self.side.isRunning() and not self.side.isFinished():
            QTimer.singleShot(200, self.next_pending)
        elif self.pending and not self.busy:
            self.submit(self.pending.pop(0), shown=True)
        elif not self.busy:
            self.lock_chats(False)
            title_list = dict(self.brain.memory.chats())
            for i in range(self.chat_list.count()):
                item = self.chat_list.item(i)
                item.setText(title_list.get(item.data(256), item.text()))

    def toggle_mic(self, on):
        self.avatar.mood = "listening" if on else "idle"
        if on:
            self.listener = Listener(self.speaker.stop, self.heard.emit, self.voice_status.emit)
            self.listener.start()
        elif self.listener:
            self.listener.stopping.set()
            self.speaker.stop()
            self.status.setText("Ready")

    def confirm(self, question: str) -> bool:
        """Called from the worker thread; waits for the dialog on the UI thread."""
        box = {"event": threading.Event(), "ok": False}
        self.ask.emit(question, box)
        box["event"].wait()
        return box["ok"]

    def show_confirm(self, question, box):
        box["ok"] = QMessageBox.question(self, "Permission", question) == QMessageBox.Yes
        box["event"].set()


def run(brain):
    app = QApplication([])
    window = Window(brain)
    window.show()
    window.ask_permissions()
    app.exec()
    if window.stage.isVisible():
        desktop.unpin_face()

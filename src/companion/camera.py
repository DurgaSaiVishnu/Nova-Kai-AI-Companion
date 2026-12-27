"""Webcam snapshots. The camera only runs while the Camera box is ticked."""
import time

from PySide6.QtCore import QBuffer, QIODevice, QObject, Qt
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoSink

_snapshot: bytes | None = None


def latest():
    """Tool result: PNG bytes of what the camera sees now."""
    return _snapshot or "Error: the camera is off. Ask the user to tick Camera."


def change(a: bytes, b: bytes) -> float:
    """Average pixel difference between two tiny grey frames (0-255)."""
    return sum(abs(x - y) for x, y in zip(a, b)) / max(1, len(a))


class Camera(QObject):
    def __init__(self, on_frame):
        super().__init__()
        self.on_frame, self.camera, self.last = on_frame, None, 0.0

    def start(self) -> bool:
        device = QMediaDevices.defaultVideoInput()
        if device.isNull():
            return False
        self.camera, self.session, self.sink = QCamera(device), QMediaCaptureSession(), QVideoSink()
        self.session.setCamera(self.camera)
        self.session.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.frame)
        self.camera.start()
        return True

    def stop(self) -> None:
        global _snapshot
        if self.camera:
            self.sink.videoFrameChanged.disconnect(self.frame)
            self.camera.stop()
            self.camera = None
        _snapshot = None

    def frame(self, video) -> None:
        global _snapshot
        now = time.monotonic()
        if now - getattr(self, "shown", 0.0) < 1 / 15:  # smooth preview, 15 a second
            return
        self.shown = now
        image = video.toImage()
        if image.isNull():
            return
        image = image.scaledToWidth(512, Qt.FastTransformation)
        if now - self.last >= 1:  # the copy for the AI is only needed once a second
            self.last = now
            buffer = QBuffer()
            buffer.open(QIODevice.WriteOnly)
            image.save(buffer, "PNG")
            _snapshot = bytes(buffer.data())
            small = image.scaled(32, 24).convertToFormat(QImage.Format_Grayscale8)
            self.small = bytes(small.constBits())
        self.on_frame(image, self.small)

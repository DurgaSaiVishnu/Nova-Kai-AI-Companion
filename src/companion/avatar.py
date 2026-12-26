"""A small original 2D character drawn with QPainter. Change COLOURS to restyle it."""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import config

COLOURS = {"hair": "#6c5ce7", "skin": "#ffe0cc", "eyes": "#00a8a8",
           "mouth": "#a8324a", "clothes": "#2d3142"}


class Avatar(QWidget):
    def __init__(self, level):
        super().__init__()
        self.level = level  # function returning mouth openness, 0 to 1
        self.mood = "idle"  # idle, happy, thinking, listening, surprised
        self.next_blink = time.monotonic() + 3
        self.setFixedHeight(230)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(33)

    def paintEvent(self, _):
        now = time.monotonic()
        blink = now > self.next_blink
        if now > self.next_blink + 0.12:
            self.next_blink = now + random.uniform(2, 5)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        speed, size = (9, 6) if self.mood == "excited" else (2, 3)
        p.translate(self.width() / 2, 110 + size * math.sin(now * speed))  # breathing / bouncing
        mouse = self.mapFromGlobal(QCursor.pos())  # eyes follow the pointer
        gaze_x = max(-4, min(4, (mouse.x() - self.width() / 2) / 60))
        gaze_y = max(-3, min(3, (mouse.y() - 110) / 60))

        def fill(colour):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLOURS.get(colour, colour)))

        def line(width=3):
            p.setPen(QPen(QColor("#2b2440"), width, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)

        kai = config.NAME == "Kai"
        hair, eyes = ("#dfe6ee", "#f0a020") if kai else ("hair", "eyes")
        if not kai:
            fill("hair")
            p.drawRoundedRect(QRectF(-85, -105, 170, 200), 80, 80)
        fill("#e2574c" if kai else "clothes")  # Kai wears a red hoodie
        p.drawRoundedRect(QRectF(-65, 65, 130, 80), 40, 40)
        fill("skin")
        p.drawEllipse(QRectF(-65, -80, 130, 150))
        fringe = QPainterPath(QPointF(-72, -15))
        fringe.cubicTo(-80, -130, 80, -130, 72, -15)
        points = (((40, -55), (5, -48), (-35, -58)) if kai else
                  ((45, -48), (25, -28), (5, -52), (-25, -30), (-45, -50)))
        for x, y in points:
            fringe.lineTo(x, y)
        fill(hair)
        p.drawPath(fringe)
        if kai:  # headphones
            line(9)
            p.drawArc(QRectF(-76, -102, 152, 180), 0, 180 * 16)
            fill("#2d3142")
            for x in (-88, 60):
                p.drawRoundedRect(QRectF(x, -30, 28, 52), 12, 12)

        for x in (-28, 28):
            if blink or self.mood == "happy":
                line()
                p.drawArc(QRectF(x - 12, -8, 24, 16), 0, 180 * 16)
                continue
            fill("#ffffff")
            p.drawEllipse(QPointF(x, 0), 14, 17 if self.mood == "surprised" else 14)
            look = -5 if self.mood == "thinking" else gaze_y
            fill(eyes)
            p.drawEllipse(QPointF(x + gaze_x, 1 + look), 9, 10)
            fill("#ffffff")
            p.drawEllipse(QPointF(x + gaze_x + 3, -3 + look), 5 if self.mood == "excited" else 3, 3)

        line()
        lift = -6 if self.mood in ("surprised", "listening", "excited") else 0
        tilt = -7 if self.mood == "thinking" else 0
        inner = {"angry": 8, "sad": -8, "shy": -4}.get(self.mood, 0)  # inner brow height
        p.drawLine(QPointF(-40, -23 + lift), QPointF(-17, -25 + lift + inner))
        p.drawLine(QPointF(17, -25 + lift + tilt + inner), QPointF(40, -23 + lift))

        shy = self.mood == "shy"
        fill("#c0ff6b81" if shy else "#80ff8fa3")  # blush
        for x in (-43, 43):
            p.drawEllipse(QPointF(x, 22), 15 if shy else 10, 8 if shy else 5)

        if self.mood == "sad":
            fill("#6ab7ff")
            p.drawEllipse(QPointF(-40, 20), 4, 7)  # tear

        openness = self.level()
        if openness > 0.05 or self.mood in ("surprised", "excited"):
            fill("mouth")
            p.drawEllipse(QPointF(0, 37), 11, 4 + 12 * max(openness, 0.2))
        elif self.mood in ("sad", "angry"):
            line()
            p.drawArc(QRectF(-14, 34, 28, 18), 20 * 16, 140 * 16)  # frown
        else:
            line()
            p.drawArc(QRectF(-14, 24, 28, 18), 200 * 16, 140 * 16)

    def mousePressEvent(self, _):
        previous, self.mood = self.mood, "shy"  # reacts when poked
        QTimer.singleShot(1500, lambda: setattr(self, "mood", previous))

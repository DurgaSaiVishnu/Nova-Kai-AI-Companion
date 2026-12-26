"""A Live2D model drawn inside the app (live2d-py)."""
import os

import live2d
from PySide6.QtCore import QTimer
from PySide6.QtGui import QCursor
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from .vts import FACES

live2d.init()


class Live2DAvatar(QOpenGLWidget):
    def __init__(self, level, model_path: str):
        super().__init__()
        self.level, self.path, self.mood, self.model = level, model_path, "idle", None
        self.setMinimumWidth(360)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(33)

    def initializeGL(self):
        live2d.glInit()
        self.model = live2d.Model()
        self.model.LoadModelJson(self.path)
        self.expressions = {e.lower(): e for e in self.model.GetExpressions()}
        self.shown_mood = None

    def resizeGL(self, width, height):
        self.model.Resize(width, height)
        self.model.SetScale(float(os.getenv("LIVE2D_SCALE", "2.0")))
        self.model.SetOffset(0.0, float(os.getenv("LIVE2D_Y", "-0.8")))

    def paintGL(self):
        live2d.clearBuffer(0.12, 0.12, 0.13, 1.0)
        model = self.model
        if model.IsMotionFinished():
            model.StartRandomMotion("Idle", 1)
        mouse = self.mapFromGlobal(QCursor.pos())
        model.Drag(mouse.x(), mouse.y())  # she looks at the pointer
        if self.mood != self.shown_mood:
            self.shown_mood = self.mood
            if self.mood in self.expressions:  # expression files named like a mood
                model.SetExpression(self.expressions[self.mood])
            else:
                model.ResetExpression()
        model.Update()
        smile, brows, tilt = FACES.get(self.mood, (0.5, 0.5, 0))
        model.SetParamById("ParamMouthOpenY", min(1.0, self.level() * 1.3))
        model.SetParamById("ParamMouthForm", smile * 2 - 1)
        for side in ("L", "R"):
            model.SetParamById(f"ParamBrow{side}Y", brows * 2 - 1)
        model.SetParamById("ParamAngleZ", tilt)
        model.Draw()

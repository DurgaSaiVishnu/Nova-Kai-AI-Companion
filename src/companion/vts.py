"""Drives a Live2D model in VTube Studio through its local WebSocket API."""
import json
import logging
import os
import threading
import time

from . import config

log = logging.getLogger(__name__)
PLUGIN = {"pluginName": "Desktop Companion", "pluginDeveloper": "Cid"}
TOKEN_FILE = config.ROOT / "data" / "vts_token.txt"

# mood: (smile 0-1, brows 0-1 where 0.5 is neutral, head tilt up/down in degrees)
FACES = {"happy": (1.0, 0.6, 0), "excited": (1.0, 0.9, 6), "sad": (0.0, 0.2, -10),
         "angry": (0.1, 0.0, -4), "surprised": (0.5, 1.0, 5), "shy": (0.7, 0.4, -8),
         "thinking": (0.4, 0.7, 8), "listening": (0.6, 0.7, 3)}


def parameters(mood: str, level: float) -> list[dict]:
    smile, brows, tilt = FACES.get(mood, (0.5, 0.5, 0))
    values = {"MouthOpen": min(1.0, level * 1.3), "MouthSmile": smile,
              "Brows": brows, "FaceAngleY": tilt}
    return [{"id": k, "value": float(v)} for k, v in values.items()]


def request(ws, kind: str, data: dict) -> dict:
    ws.send(json.dumps({"apiName": "VTubeStudioPublicAPI", "apiVersion": "1.0",
                        "requestID": "companion", "messageType": kind, "data": data}))
    reply = json.loads(ws.recv())
    if reply["messageType"] == "APIError":
        raise RuntimeError(reply["data"]["message"])
    return reply["data"]


def authenticate(ws) -> None:
    token = TOKEN_FILE.read_text() if TOKEN_FILE.exists() else ""
    if token and request(ws, "AuthenticationRequest",
                         {**PLUGIN, "authenticationToken": token})["authenticated"]:
        return
    token = request(ws, "AuthenticationTokenRequest", PLUGIN)["authenticationToken"]
    TOKEN_FILE.parent.mkdir(exist_ok=True)
    TOKEN_FILE.write_text(token)
    if not request(ws, "AuthenticationRequest",
                   {**PLUGIN, "authenticationToken": token})["authenticated"]:
        raise RuntimeError("VTube Studio rejected the plugin")


def pick_hotkey(mood: str, hotkeys: list[dict], mapping: dict) -> dict | None:
    """config/expressions.json wins; otherwise a hotkey with the mood in its name."""
    wanted = mapping.get(mood, mood).lower()
    return next((h for h in hotkeys if wanted and wanted in h["name"].lower()), None)


class VTubeLink(threading.Thread):
    def __init__(self, level, mood, on_connected):
        super().__init__(daemon=True)
        self.level, self.mood, self.on_connected = level, mood, on_connected

    def run(self):
        import websocket

        url = f"ws://localhost:{os.getenv('VTS_PORT', '8001')}"
        while True:
            try:
                ws = websocket.create_connection(url, timeout=60)  # time to click Allow
                authenticate(ws)
                self.on_connected(True)
                hotkeys = request(ws, "HotkeysInCurrentModelRequest", {})["availableHotkeys"]
                log.info("model hotkeys: %s", [h["name"] for h in hotkeys])
                file = config.ROOT / "config" / "expressions.json"
                mapping = json.loads(file.read_text()) if file.exists() else {}
                mood, active = None, None
                while True:  # values expire after 1 s, so keep sending
                    if self.mood() != mood:
                        mood = self.mood()
                        if active and active.get("type") == "ToggleExpression":
                            request(ws, "HotkeyTriggerRequest", {"hotkeyID": active["hotkeyID"]})
                        active = pick_hotkey(mood, hotkeys, mapping)
                        if active:
                            request(ws, "HotkeyTriggerRequest", {"hotkeyID": active["hotkeyID"]})
                    request(ws, "InjectParameterDataRequest",
                            {"parameterValues": parameters(self.mood(), self.level())})
                    time.sleep(0.04)
            except Exception as exc:
                log.warning("VTube Studio: %s", exc)
                self.on_connected(False)
                time.sleep(5)

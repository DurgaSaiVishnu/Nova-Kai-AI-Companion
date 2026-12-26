import json

from companion import vts


def test_parameters():
    values = {p["id"]: p["value"] for p in vts.parameters("sad", 1.0)}
    assert values["MouthOpen"] == 1.0 and values["MouthSmile"] == 0.0


def test_first_time_login_saves_token(tmp_path, monkeypatch):
    monkeypatch.setattr(vts, "TOKEN_FILE", tmp_path / "token")

    class Fake:
        def send(self, text):
            self.kind = json.loads(text)["messageType"]

        def recv(self):
            return json.dumps({"messageType": "ok", "data":
                               {"authenticationToken": "abc", "authenticated": True}})

    vts.authenticate(Fake())
    assert (tmp_path / "token").read_text() == "abc"

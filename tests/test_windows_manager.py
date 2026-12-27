from companion import windows


class Fake:
    def __init__(self, state, can_shrink=True):
        self.state, self.can_shrink, self.calls = state, can_shrink, []

    def face(self):
        return 1

    def get(self, hwnd):
        return {"state": self.state}

    def shrink(self):
        self.calls.append("shrink")
        return self.can_shrink

    def unpin(self, hwnd):
        self.calls.append("unpin")

    def minimise(self, hwnd):
        self.calls.append("minimise")

    def restore(self, hwnd, saved):
        self.calls.append("restore")


def launch(api):
    with windows.WindowManager(api).stepping_aside():
        pass
    return api.calls


def test_covering_avatar_goes_to_corner_and_stays():
    assert launch(Fake("maximised")) == ["shrink"]
    assert launch(Fake("windowed")) == []


def test_minimise_only_if_it_will_not_shrink():
    assert launch(Fake("fullscreen", False)) == ["shrink", "unpin", "minimise"]


def test_stage_mode_never_restores_by_itself():
    api = Fake("maximised")
    assert windows.WindowManager(api).enter_compact()
    assert api.calls == ["shrink"]

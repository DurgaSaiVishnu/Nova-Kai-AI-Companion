from companion.apps import match


def test_match():
    names = ["Spotify", "Paint", "Paint 3D", "Windows PowerShell"]
    assert match("spotify", names) == ["Spotify"]
    assert match("paint", names) == ["Paint"]
    assert match("powershell", names) == [] and match("", names) == []

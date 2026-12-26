import pytest

from companion.desktop import parse_keys
from companion.tools import risky_keys


def test_keys_and_risk():
    assert parse_keys("Ctrl+L") == [17, 76]
    with pytest.raises(ValueError):
        parse_keys("win+r")
    assert risky_keys({"keys": "enter", "window": "WhatsApp"})
    assert risky_keys({"keys": "shift+delete", "window": "Downloads"})
    assert not risky_keys({"keys": "enter", "window": "Google Chrome"})

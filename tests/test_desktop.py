from companion import desktop
from companion.tools import Tool, ToolRegistry


def test_f12_blocks_tools():
    ran = []
    registry = ToolRegistry([Tool("x", "", {}, lambda: ran.append(1))], lambda q: True)
    desktop.stopped.set()
    try:
        assert "Stopped" in registry.execute("x", {}) and not ran
    finally:
        desktop.stopped.clear()

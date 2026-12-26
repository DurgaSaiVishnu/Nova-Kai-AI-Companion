from companion.tools import Tool, ToolRegistry


def test_ticked_permissions_do_not_ask():
    asked = []
    tools = [Tool("click_control", "", {}, lambda **a: "ok", True)]
    registry = ToolRegistry(tools, lambda q: asked.append(q) or True)
    registry.allowed = {"apps", "send"}
    registry.execute("click_control", {"names": "Send"})
    assert not asked
    registry.execute("click_control", {"names": "Buy"})
    registry.execute("click_control", {"names": "Buy"})
    assert len(asked) == 2

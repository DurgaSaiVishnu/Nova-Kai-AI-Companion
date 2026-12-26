from companion.brain import Brain
from companion.memory import Memory
from companion.tools import Tool, ToolRegistry


class FakeLLM:
    def reply(self, system, history, tools):
        return f"echo: {history[-1][1]}"


def test_chat_is_remembered():
    brain = Brain(FakeLLM(), Memory(":memory:"), ToolRegistry([], lambda q: False), "")
    assert brain.chat("hi") == "echo: hi"
    assert brain.memory.recent() == [("user", "hi"), ("assistant", "echo: hi")]


def test_refused_tool_does_not_run():
    ran = []
    tool = Tool("danger", "", {}, lambda: ran.append(1), needs_confirmation=True)
    result = ToolRegistry([tool], lambda q: False).execute("danger", {})
    assert "refused" in result and not ran


def test_unknown_tool():
    assert "unknown" in ToolRegistry([], lambda q: True).execute("shell", {})

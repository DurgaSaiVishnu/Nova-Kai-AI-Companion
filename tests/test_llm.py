from companion.llm import FallbackProvider, OllamaProvider
from companion.tools import Tool, ToolRegistry


def test_local_model_runs_a_tool():
    replies = [{"tool_calls": [{"function": {"name": "t", "arguments": {}}}]},
               {"content": "done"}]
    provider = OllamaProvider("x")
    provider._chat = lambda messages, tools: replies.pop(0)
    registry = ToolRegistry([Tool("t", "", {}, lambda: "ok")], lambda q: True)
    assert provider.reply("", [("user", "go")], registry) == "done"


def test_falls_back_without_repeating_actions():
    class Broken:
        def __init__(self, act):
            self.act = act

        def reply(self, system, history, tools):
            if self.act:
                tools.execute("t", {})
            raise RuntimeError("429")

    class Local:
        def reply(self, *args):
            return "local"

    registry = ToolRegistry([Tool("t", "", {}, lambda: "ok")], lambda q: True)
    assert FallbackProvider(Broken(False), Local()).reply("", [], registry) == "local"
    assert "partway" in FallbackProvider(Broken(True), Local()).reply("", [], registry)


def test_chat_still_answers_after_stop():
    from companion import desktop

    provider = OllamaProvider("x")
    provider._chat = lambda messages, tools: {"content": "hello"}
    desktop.stopped.set()
    try:
        assert provider.reply("", [("user", "hi")], ToolRegistry([], lambda q: True)) == "hello"
    finally:
        desktop.stopped.clear()


def test_written_tool_call():
    from companion.llm import written_call

    text = '{"name": "open_app", "arguments": {"name": "Discord"}}'
    assert written_call(text, {"open_app"})[0]["function"]["name"] == "open_app"
    assert written_call("```json\n" + text + "\n```", {"open_app"})
    assert written_call("Sure! " + text, {"open_app"}) is None
    assert written_call(text, set()) is None

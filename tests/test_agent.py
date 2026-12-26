from companion.tools import Tool, ToolRegistry


def test_repeated_failure_is_blocked():
    runs = []

    def broken():
        runs.append(1)
        raise RuntimeError("nope")

    registry = ToolRegistry([Tool("b", "", {}, broken)], lambda q: True)
    for _ in range(3):
        result = registry.execute("b", {})
    assert len(runs) == 2 and "twice" in result

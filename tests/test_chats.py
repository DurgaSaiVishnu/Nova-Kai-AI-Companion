from companion.memory import Memory


def test_chats_are_separate_and_removable():
    memory = Memory(":memory:")
    memory.add("user", "first")
    first = memory.chat_id
    memory.new_chat()
    assert memory.recent() == []
    memory.add("user", "second")
    memory.delete_chat()
    assert memory.chat_id == first and memory.recent() == [("user", "first")]
    memory.clear()
    assert memory.recent() == []

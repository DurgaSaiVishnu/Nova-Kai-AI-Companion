from companion.voice import sentences


def test_sentences():
    assert sentences("Hi there. How are you?\n\n**") == ["Hi there.", "How are you?"]

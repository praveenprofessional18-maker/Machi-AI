from machi_ai.brain import DigitalBrain


def test_create_request_requires_tools():
    analysis = DigitalBrain().understand("create a folder")

    assert analysis.intent == "create"
    assert analysis.requires_tools is True


def test_empty_message_is_uncertain():
    assert DigitalBrain().understand("  ").uncertainty == "The request is empty."


def test_memory_is_ranked_by_matching_terms():
    entries = [{"key": "city", "value": "chennai"}, {"key": "food", "value": "idli"}]

    found = DigitalBrain().relevant_memory("which food do I like", entries)

    assert found == [entries[1]]
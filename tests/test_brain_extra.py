from machi_ai.brain import DigitalBrain

def test_tamil_script_is_detected():
    assert DigitalBrain().understand("வணக்கம்").language == "tamil"

def test_requested_language_wins():
    assert DigitalBrain().understand("hello", "tanglish").language == "tanglish"

def test_long_message_is_complex():
    assert DigitalBrain().understand("word " * 18).complexity == "complex"

def test_single_pronoun_is_ambiguous():
    assert DigitalBrain().understand("this").uncertainty == "The reference is ambiguous."

def test_context_plan_uses_history():
    brain = DigitalBrain()
    plan = brain.plan(brain.understand("earlier topic"), "earlier topic")
    assert plan[0] == "retrieve conversation context"
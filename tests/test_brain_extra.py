from machi_ai.brain import DigitalBrain

def test_tamil_script_is_detected():
    assert DigitalBrain().understand("வணக்கம்").language == "tamil"
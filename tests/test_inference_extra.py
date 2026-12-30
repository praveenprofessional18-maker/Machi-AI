from machi_ai.inference import OllamaProvider

def test_base_url_slash_is_removed():
    assert OllamaProvider("http://localhost:1/").base_url == "http://localhost:1"

def test_smaller_model_is_chosen():
    assert OllamaProvider._select_lightweight_model(("x:7b", "y:2b")) == "y:2b"
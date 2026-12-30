from machi_ai.inference import OllamaProvider

def test_base_url_slash_is_removed():
    assert OllamaProvider("http://localhost:1/").base_url == "http://localhost:1"
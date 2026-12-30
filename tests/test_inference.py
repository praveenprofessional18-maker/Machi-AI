from machi_ai.inference import OllamaProvider, OllamaStatus


def test_small_qwen_model_is_preferred():
    models = ("llama3:1b", "qwen2.5:0.5b")

    assert OllamaProvider._select_lightweight_model(models) == "qwen2.5:0.5b"


def test_no_models_gives_none():
    assert OllamaProvider._select_lightweight_model(()) is None


def test_model_size_is_read_from_name():
    assert OllamaProvider._model_size("llama3:8b") == 8.0
    assert OllamaProvider._model_size("custom") == 1000.0


def test_status_models_become_a_list():
    assert OllamaStatus(True, True, ("a",), None).to_dict()["models"] == ["a"]
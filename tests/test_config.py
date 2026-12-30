import os

import pytest

from machi_ai.config import Settings
from machi_ai.hardware import OperatingMode

MODE = next(iter(OperatingMode))


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in list(os.environ):
        if name.startswith("MACHI_"):
            monkeypatch.delenv(name)


def test_defaults(tmp_path):
    settings = Settings.load(tmp_path, MODE)

    assert settings.port == 8001
    assert settings.host == "127.0.0.1"
    assert settings.context_limit == 12
    assert settings.language_preference == "tanglish"
    assert settings.database_path == tmp_path / "machi.db"
    assert settings.ollama_model is None


def test_environment_overrides(tmp_path, monkeypatch):
    monkeypatch.setenv("MACHI_PORT", "9000")
    monkeypatch.setenv("MACHI_LANGUAGE", "English")
    monkeypatch.setenv("MACHI_OLLAMA_URL", "http://localhost:11434/")

    settings = Settings.load(tmp_path, MODE)

    assert settings.port == 9000
    assert settings.language_preference == "english"
    assert settings.ollama_url == "http://localhost:11434"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MACHI_PORT", "0"),
        ("MACHI_PORT", "70000"),
        ("MACHI_CONTEXT_LIMIT", "0"),
        ("MACHI_INFERENCE_TIMEOUT", "0"),
        ("MACHI_LANGUAGE", "french"),
    ],
)
def test_invalid_values_are_rejected(tmp_path, monkeypatch, name, value):
    monkeypatch.setenv(name, value)

    with pytest.raises(ValueError, match=name):
        Settings.load(tmp_path, MODE)

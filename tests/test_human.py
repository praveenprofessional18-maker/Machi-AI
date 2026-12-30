import pytest

from machi_ai.human import LocalSTTProvider, STTStatus


def test_unconfigured_provider_reports_unavailable():
    status = LocalSTTProvider(None).detect()

    assert status.available is False
    assert status.configured is False


def test_unconfigured_provider_cannot_transcribe():
    with pytest.raises(RuntimeError, match="No local STT endpoint"):
        LocalSTTProvider(None).transcribe("abc")


def test_trailing_slash_is_removed():
    assert LocalSTTProvider("http://localhost:9/").url == "http://localhost:9"


def test_status_to_dict():
    assert STTStatus(True, True, None).to_dict() == {
        "available": True,
        "configured": True,
        "error": None,
    }

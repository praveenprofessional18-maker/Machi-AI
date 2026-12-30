import logging

import pytest

from machi_ai.logger import configure_logging


@pytest.fixture(autouse=True)
def reset_logger():
    logger = logging.getLogger("machi_ai")

    def clear():
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

    clear()
    yield
    clear()


def test_creates_parent_folder_and_writes_message(tmp_path):
    log_path = tmp_path / "logs" / "machi.log"

    configure_logging(log_path).info("hello")

    assert "INFO hello" in log_path.read_text(encoding="utf-8")


def test_repeat_calls_do_not_add_handlers(tmp_path):
    configure_logging(tmp_path / "machi.log")
    logger = configure_logging(tmp_path / "machi.log")

    files = [h for h in logger.handlers if isinstance(h, logging.FileHandler)]
    assert len(files) == 1
    assert logger.propagate is False

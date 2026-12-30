import json
import threading
import urllib.request
from dataclasses import replace

import pytest

from machi_ai.config import Settings
from machi_ai.hardware import OperatingMode
from machi_ai.server import create_server
from machi_ai.storage import TaskStorage


@pytest.fixture
def base_url(tmp_path):
    settings = replace(Settings.load(tmp_path, OperatingMode.LITE), host="127.0.0.1", port=0)
    server = create_server(settings, TaskStorage(tmp_path / "machi.db"))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("path", ["/api/tasks", "/api/conversations", "/api/memory"])
def test_list_endpoints_return_json(base_url, path):
    with urllib.request.urlopen(base_url + path, timeout=5) as response:
        assert response.status == 200
        json.load(response)
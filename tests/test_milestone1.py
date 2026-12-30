from __future__ import annotations

import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from machi_ai.agents.core import CapabilityCheckAgent, IntentClassifierAgent, TaskPlannerAgent
from machi_ai.config import Settings
from machi_ai.hardware import OperatingMode
from machi_ai.routing import TaskRouter
from machi_ai.storage import TaskStorage


def test_operating_modes_are_ram_based() -> None:
    assert OperatingMode.from_ram_bytes(2 * 1024**3) is OperatingMode.ULTRA_LITE
    assert OperatingMode.from_ram_bytes(4 * 1024**3) is OperatingMode.LITE
    assert OperatingMode.from_ram_bytes(8 * 1024**3) is OperatingMode.STANDARD
    assert OperatingMode.from_ram_bytes(16 * 1024**3) is OperatingMode.PRO


def test_three_core_agents_execute() -> None:
    intent = IntentClassifierAgent().execute({"request": "create a website"})
    assert intent.output["intent"] == "create"
    plan = TaskPlannerAgent().execute(
        {"intent": intent.output["intent"], "request": "create a website"}
    )
    assert plan.output["steps"] == ["validate_request", "select_capabilities", "execute", "verify"]
    capability = CapabilityCheckAgent().execute({"intent": intent.output["intent"]})
    assert capability.output["ready"] is True


def test_router_persists_task_and_agent_runs() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        settings = Settings.load(Path(temp_dir))
        settings.ensure_dirs()
        storage = TaskStorage(settings.database_path)
        result = TaskRouter(storage).route("list files")
        assert result["intent"] == "inspect"
        assert result["ready"] is True
        assert storage.get_task(result["task_id"])["status"] == "completed"
        storage.record_audit("test_event", {"ok": True})
        with closing(sqlite3.connect(settings.database_path)) as connection:
            agent_run_count = connection.execute("SELECT COUNT(*) FROM agent_runs").fetchone()[0]
            audit_count = connection.execute(
                "SELECT COUNT(*) FROM audit_log WHERE event='test_event'"
            ).fetchone()[0]
        assert agent_run_count == 3
        assert audit_count == 1
        assert storage.get_memory("missing") is None
        storage.set_memory("test", {"ok": True})
        assert storage.get_memory("test") == {"ok": True}


def test_explicit_configuration_mode_is_preserved() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        settings = Settings.load(Path(temp_dir), mode=OperatingMode.ULTRA_LITE)
        assert settings.mode is OperatingMode.ULTRA_LITE


def test_invalid_route_is_rejected() -> None:
    try:
        TaskRouter().route(" ")
    except ValueError as exc:
        assert "non-empty" in str(exc)
    else:
        raise AssertionError("blank request was accepted")


def test_memory_and_conversation_title_storage() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        settings = Settings.load(Path(temp_dir), mode=OperatingMode.ULTRA_LITE)
        storage = TaskStorage(settings.database_path)
        conversation_id = storage.create_conversation()
        storage.set_memory("preferred_name", "Arun")
        assert storage.get_memory("preferred_name") == "Arun"
        assert storage.list_memory()[0]["key"] == "preferred_name"
        storage.update_conversation_title(conversation_id, "Orange project")
        assert storage.get_conversation_title(conversation_id) == "Orange project"

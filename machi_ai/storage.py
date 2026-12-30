from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request TEXT NOT NULL,
    status TEXT NOT NULL,
    result_json TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event TEXT NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS memory (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id TEXT NOT NULL,
    input_json TEXT NOT NULL,
    output_json TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS messages_conversation_idx
    ON messages(conversation_id, id);
CREATE TABLE IF NOT EXISTS permission_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    conversation_id INTEGER,
    action_json TEXT NOT NULL,
    status TEXT NOT NULL,
    result_json TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(task_id) REFERENCES tasks(id),
    FOREIGN KEY(conversation_id) REFERENCES conversations(id)
);
"""


class TaskStorage:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.executescript(SCHEMA)

    def create_task(self, request: str) -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO tasks (request, status) VALUES (?, 'pending')", (request,)
            )
            return int(cursor.lastrowid)

    def update_task(self, task_id: int, status: str, result: dict[str, Any] | None = None) -> None:
        with self._connection() as connection:
            connection.execute(
                "UPDATE tasks SET status=?, result_json=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (status, json.dumps(result) if result is not None else None, task_id),
            )

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["result"] = json.loads(result.pop("result_json")) if result["result_json"] else None
            return result

    def record_audit(self, event: str, details: dict[str, Any]) -> None:
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO audit_log (event, details_json) VALUES (?, ?)",
                (event, json.dumps(details, sort_keys=True)),
            )

    def record_agent_run(
        self, agent_id: str, input_data: dict[str, Any], output_data: dict[str, Any], status: str
    ) -> None:
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO agent_runs (agent_id, input_json, output_json, status) VALUES (?, ?, ?, ?)",
                (
                    agent_id,
                    json.dumps(input_data, sort_keys=True),
                    json.dumps(output_data, sort_keys=True),
                    status,
                ),
            )

    def set_memory(self, key: str, value: Any) -> None:
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO memory(key, value_json) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, "
                "updated_at=CURRENT_TIMESTAMP",
                (key, json.dumps(value)),
            )

    def get_memory(self, key: str) -> Any | None:
        with self._connection() as connection:
            row = connection.execute("SELECT value_json FROM memory WHERE key=?", (key,)).fetchone()
            return json.loads(row["value_json"]) if row else None

    def list_memory(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT key, value_json, updated_at FROM memory "
                "ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
            return [
                {
                    "key": row["key"],
                    "value": json.loads(row["value_json"]),
                    "updated_at": row["updated_at"],
                }
                for row in rows
            ]

    def delete_memory(self, key: str) -> bool:
        with self._connection() as connection:
            cursor = connection.execute("DELETE FROM memory WHERE key=?", (key,))
            return cursor.rowcount > 0

    def create_conversation(self, title: str = "New conversation") -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO conversations (title) VALUES (?)", (title.strip() or "New conversation",)
            )
            return int(cursor.lastrowid)

    def get_conversation_title(self, conversation_id: int) -> str:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT title FROM conversations WHERE id=?",
                (conversation_id,),
            ).fetchone()
            return str(row["title"]) if row else "New conversation"

    def update_conversation_title(self, conversation_id: int, title: str) -> None:
        clean_title = title.strip()[:60] or "New conversation"
        with self._connection() as connection:
            connection.execute(
                "UPDATE conversations SET title=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (clean_title, conversation_id),
            )

    def list_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT id, title, created_at, updated_at FROM conversations "
                "ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
            return [dict(row) for row in rows]

    def add_message(self, conversation_id: int, role: str, content: str) -> int:
        if role not in ("user", "assistant", "system"):
            raise ValueError("role must be user, assistant, or system")
        with self._connection() as connection:
            conversation = connection.execute(
                "SELECT id FROM conversations WHERE id=?", (conversation_id,)
            ).fetchone()
            if conversation is None:
                raise ValueError("conversation does not exist")
            cursor = connection.execute(
                "INSERT INTO messages (conversation_id, role, content) VALUES (?, ?, ?)",
                (conversation_id, role, content),
            )
            connection.execute(
                "UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (conversation_id,),
            )
            return int(cursor.lastrowid)

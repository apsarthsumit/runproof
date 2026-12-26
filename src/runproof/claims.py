"""Durable claims for side-effecting tool calls."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from runproof.ids import now


class ClaimStore:
    """SQLite store. Process memory is not enough: a retry may land in a new process."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS claims (
                action_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                result_json TEXT,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def get(self, action_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT status, result_json FROM claims WHERE action_id = ?",
            (action_id,),
        ).fetchone()
        if row is None:
            return None
        result = json.loads(row[1]) if row[1] is not None else None
        return {"status": row[0], "result": result}

    def begin_invoke(self, action_id: str) -> dict[str, Any] | None:
        """Store an in-flight claim, or return the claim another caller already stored.

        The check and the insert happen in one immediate transaction so two
        processes cannot both decide that the tool has not run.
        """
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            row = self._conn.execute(
                "SELECT status, result_json FROM claims WHERE action_id = ?",
                (action_id,),
            ).fetchone()
            if row is not None:
                self._conn.commit()
                result = json.loads(row[1]) if row[1] is not None else None
                return {"status": row[0], "result": result}
            self._conn.execute(
                """
                INSERT INTO claims (action_id, status, result_json, updated_at)
                VALUES (?, 'in_flight', NULL, ?)
                """,
                (action_id, now()),
            )
            self._conn.commit()
            return None
        except Exception:
            self._conn.rollback()
            raise

    def put(self, action_id: str, status: str, result: Any = None) -> None:
        payload = None if result is None else json.dumps(result)
        self._conn.execute(
            """
            INSERT INTO claims (action_id, status, result_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(action_id) DO UPDATE SET
                status = excluded.status,
                result_json = excluded.result_json,
                updated_at = excluded.updated_at
            """,
            (action_id, status, payload, now()),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

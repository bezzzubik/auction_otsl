from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class LocalEventQueue:
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS queued_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                external_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                sent_at TEXT,
                attempts INTEGER NOT NULL DEFAULT 0,
                last_error TEXT,
                UNIQUE(source, external_id)
            );

            CREATE INDEX IF NOT EXISTS idx_queued_events_status_id
            ON queued_events(status, id);

            CREATE TABLE IF NOT EXISTS device_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    @staticmethod
    def now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def enqueue(self, event: dict[str, Any]) -> bool:
        now = self.now()
        cur = self.conn.execute(
            """
            INSERT OR IGNORE INTO queued_events(source, external_id, payload_json, status, created_at, updated_at)
            VALUES (?, ?, ?, 'pending', ?, ?)
            """,
            (
                str(event["source"]),
                str(event["external_id"]),
                json.dumps(event, ensure_ascii=False, sort_keys=True),
                now,
                now,
            ),
        )
        self.conn.commit()
        return cur.rowcount > 0

    def pending_count(self) -> int:
        cur = self.conn.execute("SELECT COUNT(*) AS n FROM queued_events WHERE status = 'pending'")
        return int(cur.fetchone()["n"])

    def has_pending(self) -> bool:
        return self.pending_count() > 0

    def get_pending_batch(self, limit: int) -> list[dict[str, Any]]:
        cur = self.conn.execute(
            """
            SELECT id, payload_json
            FROM queued_events
            WHERE status = 'pending'
            ORDER BY id
            LIMIT ?
            """,
            (max(int(limit), 1),),
        )
        rows = []
        for row in cur.fetchall():
            rows.append({"id": int(row["id"]), "payload": json.loads(row["payload_json"])})
        return rows

    def mark_sent(self, ids: list[int]) -> None:
        if not ids:
            return
        now = self.now()
        placeholders = ",".join("?" for _ in ids)
        self.conn.execute(
            f"""
            UPDATE queued_events
            SET status = 'sent', updated_at = ?, sent_at = ?, last_error = NULL
            WHERE id IN ({placeholders})
            """,
            [now, now, *ids],
        )
        self.conn.commit()

    def mark_failed(self, ids: list[int], error: str) -> None:
        if not ids:
            return
        now = self.now()
        safe_error = error[:500]
        placeholders = ",".join("?" for _ in ids)
        self.conn.execute(
            f"""
            UPDATE queued_events
            SET attempts = attempts + 1, updated_at = ?, last_error = ?
            WHERE id IN ({placeholders}) AND status = 'pending'
            """,
            [now, safe_error, *ids],
        )
        self.conn.commit()

    def mark_skipped(self, ids: list[int], error: str) -> None:
        if not ids:
            return
        now = self.now()
        safe_error = error[:500]
        placeholders = ",".join("?" for _ in ids)
        self.conn.execute(
            f"""
            UPDATE queued_events
            SET status = 'skipped', updated_at = ?, last_error = ?
            WHERE id IN ({placeholders}) AND status = 'pending'
            """,
            [now, safe_error, *ids],
        )
        self.conn.commit()

    def get_meta(self, key: str) -> str | None:
        cur = self.conn.execute("SELECT value FROM device_meta WHERE key = ?", (key,))
        row = cur.fetchone()
        return str(row["value"]) if row else None

    def set_meta(self, key: str, value: str) -> None:
        self.conn.execute(
            """
            INSERT INTO device_meta(key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

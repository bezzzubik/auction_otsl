from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import AuctionLot, MatchResult


class Storage:
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS lots_seen (
                stable_id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                title TEXT,
                url TEXT,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                last_score INTEGER DEFAULT 0,
                last_confidence TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stable_id TEXT NOT NULL,
                notified_at TEXT NOT NULL,
                score INTEGER NOT NULL,
                confidence TEXT NOT NULL,
                reasons TEXT NOT NULL,
                url TEXT
            );
            """
        )
        self.conn.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def mark_seen(self, lot: AuctionLot, result: MatchResult) -> bool:
        """Возвращает True, если лот новый."""
        stable_id = lot.stable_id()
        now = self._now()
        cur = self.conn.execute("SELECT stable_id FROM lots_seen WHERE stable_id = ?", (stable_id,))
        exists = cur.fetchone() is not None
        if exists:
            self.conn.execute(
                """
                UPDATE lots_seen
                SET last_seen_at = ?, last_score = ?, last_confidence = ?, title = ?, url = ?
                WHERE stable_id = ?
                """,
                (now, result.score, result.confidence, lot.title, lot.url, stable_id),
            )
        else:
            self.conn.execute(
                """
                INSERT INTO lots_seen(stable_id, source, title, url, first_seen_at, last_seen_at, last_score, last_confidence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (stable_id, lot.source, lot.title, lot.url, now, now, result.score, result.confidence),
            )
        self.conn.commit()
        return not exists

    def was_notified(self, lot: AuctionLot) -> bool:
        stable_id = lot.stable_id()
        cur = self.conn.execute("SELECT 1 FROM notifications WHERE stable_id = ? LIMIT 1", (stable_id,))
        return cur.fetchone() is not None

    def mark_notified(self, lot: AuctionLot, result: MatchResult) -> None:
        self.conn.execute(
            """
            INSERT INTO notifications(stable_id, notified_at, score, confidence, reasons, url)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (lot.stable_id(), self._now(), result.score, result.confidence, " | ".join(result.reasons + result.warnings), lot.url),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

"""
database.py — SQLite persistence layer.

Uses Python's built-in sqlite3 (no extra dependency).
Stores every processed meeting so the history panel can reload past results.

Schema:
  meetings
    id          INTEGER PRIMARY KEY
    filename    TEXT     — original uploaded filename
    transcript  TEXT     — raw Whisper transcript
    summary     TEXT     — LLM-generated summary
    key_points  TEXT     — JSON array of discussion points
    decisions   TEXT     — JSON array of confirmed decisions
    action_items TEXT    — JSON array of action-item objects
    created_at  TEXT     — ISO-8601 timestamp
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Database lives alongside this file (excluded from git via .gitignore)
DB_PATH = Path(__file__).parent / "meetings.db"


def _get_conn() -> sqlite3.Connection:
    """Return a sqlite3 connection with row_factory set for dict-like access."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the meetings table if it doesn't already exist."""
    with _get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS meetings (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                filename     TEXT    NOT NULL,
                transcript   TEXT    NOT NULL,
                summary      TEXT    NOT NULL,
                key_points   TEXT    NOT NULL DEFAULT '[]',
                decisions    TEXT    NOT NULL DEFAULT '[]',
                action_items TEXT    NOT NULL DEFAULT '[]',
                created_at   TEXT    NOT NULL
            )
        """)
        conn.commit()


def save_meeting(
    filename: str,
    transcript: str,
    summary: str,
    key_points: list[str],
    decisions: list[str],
    action_items: list[dict],
) -> int:
    """
    Persist a processed meeting and return its new row id.

    All list/dict fields are JSON-serialised before storage so they survive
    the round-trip back to Python objects intact.
    """
    created_at = datetime.now(timezone.utc).isoformat()
    with _get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO meetings
                (filename, transcript, summary, key_points, decisions, action_items, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                filename,
                transcript,
                summary,
                json.dumps(key_points),
                json.dumps(decisions),
                json.dumps(action_items),
                created_at,
            ),
        )
        conn.commit()
        return cursor.lastrowid


def get_meeting(meeting_id: int) -> Optional[dict]:
    """Fetch a single meeting by id; returns None if not found."""
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM meetings WHERE id = ?", (meeting_id,)
        ).fetchone()

    if row is None:
        return None

    return _row_to_dict(row)


def list_meetings(limit: int = 50) -> list[dict]:
    """Return the most recent meetings (newest first) for the history panel."""
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM meetings ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()

    return [_row_to_dict(r) for r in rows]


# ─── Internal helper ──────────────────────────────────────────────────────────

def _row_to_dict(row: sqlite3.Row) -> dict:
    """Convert a sqlite3.Row to a plain dict, deserialising JSON columns."""
    d = dict(row)
    d["key_points"]   = json.loads(d["key_points"])
    d["decisions"]    = json.loads(d["decisions"])
    d["action_items"] = json.loads(d["action_items"])
    return d

"""SQLite persistence for sessions (one row per completed practice call)."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any

from . import config
from .session import Session

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    prompt_text TEXT NOT NULL,
    prompt_json TEXT NOT NULL,
    duration_s  REAL NOT NULL,
    overall     INTEGER NOT NULL,
    tier        TEXT NOT NULL,
    result_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, started_at);
"""


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def save_session(session: Session, result: dict[str, Any]) -> None:
    with _lock, _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO sessions VALUES (?,?,?,?,?,?,?,?,?)",
            (
                session.call_id,
                session.user_id,
                datetime.now(timezone.utc).isoformat(),
                session.prompt["text"],
                json.dumps(session.prompt),
                session.speaking_duration_s(),
                int(result["overall"]),
                result["tier"],
                json.dumps(result),
            ),
        )


def recent_prompt_texts(user_id: str, limit: int = 10) -> set[str]:
    with _lock, _conn() as conn:
        rows = conn.execute(
            "SELECT prompt_text FROM sessions WHERE user_id=? ORDER BY started_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return {r["prompt_text"] for r in rows}


def history(user_id: str, limit: int = 60) -> list[dict[str, Any]]:
    """Compact per-session summary for the progress chart."""
    with _lock, _conn() as conn:
        rows = conn.execute(
            "SELECT id, started_at, prompt_text, duration_s, overall, tier, result_json "
            "FROM sessions WHERE user_id=? ORDER BY started_at ASC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    out = []
    for r in rows:
        res = json.loads(r["result_json"])
        m = res.get("metrics", {})
        out.append({
            "id": r["id"],
            "started_at": r["started_at"],
            "prompt_text": r["prompt_text"],
            "duration_s": r["duration_s"],
            "overall": r["overall"],
            "tier": r["tier"],
            "wpm": m.get("wpm"),
            "fillers_per_100": (m.get("fillers") or {}).get("per_100_words"),
            "mtld": (m.get("vocabulary") or {}).get("mtld"),
            "rubric_mean": (res.get("rubric") or {}).get("mean"),
        })
    return out


def get_session(session_id: str) -> dict[str, Any] | None:
    with _lock, _conn() as conn:
        row = conn.execute("SELECT result_json FROM sessions WHERE id=?", (session_id,)).fetchone()
    return json.loads(row["result_json"]) if row else None


def streak_days(user_id: str) -> int:
    """Consecutive calendar days (UTC) ending today or yesterday with at least one session."""
    with _lock, _conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT substr(started_at, 1, 10) AS d FROM sessions WHERE user_id=? ORDER BY d DESC",
            (user_id,),
        ).fetchall()
    days = [datetime.fromisoformat(r["d"]).date() for r in rows]
    if not days:
        return 0
    today = datetime.now(timezone.utc).date()
    if (today - days[0]).days > 1:
        return 0
    streak = 1
    for a, b in zip(days, days[1:]):
        if (a - b).days == 1:
            streak += 1
        else:
            break
    return streak

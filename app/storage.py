from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from app.models import SavedJob

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "busca_emprego.db"


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_jobs (
            id TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            status TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            saved_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS search_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            terms TEXT NOT NULL,
            city TEXT NOT NULL DEFAULT '',
            uf TEXT NOT NULL DEFAULT '',
            total INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def list_saved_jobs() -> list[SavedJob]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT payload, status, notes, saved_at FROM saved_jobs ORDER BY saved_at DESC"
        ).fetchall()
    out: list[SavedJob] = []
    for row in rows:
        data = json.loads(row["payload"])
        data["status"] = row["status"]
        data["notes"] = row["notes"]
        data["saved_at"] = row["saved_at"]
        out.append(SavedJob(**data))
    return out


def upsert_saved_job(job: SavedJob) -> SavedJob:
    now = job.saved_at or datetime.now().strftime("%Y-%m-%d %H:%M")
    payload = job.model_dump()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO saved_jobs (id, payload, status, notes, saved_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                payload = excluded.payload,
                status = excluded.status,
                notes = excluded.notes
            """,
            (job.id, json.dumps(payload, ensure_ascii=False), job.status, job.notes, now),
        )
        conn.commit()
    job.saved_at = now
    return job


def delete_saved_job(job_id: str) -> bool:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM saved_jobs WHERE id = ?", (job_id,))
        conn.commit()
        return cur.rowcount > 0


def record_search(terms: list[str], city: str, uf: str, total: int) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with _connect() as conn:
        conn.execute(
            "INSERT INTO search_history (terms, city, uf, total, created_at) VALUES (?, ?, ?, ?, ?)",
            (json.dumps(terms, ensure_ascii=False), city, uf, total, now),
        )
        conn.commit()


def get_search_history(limit: int = 10) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, terms, city, uf, total, created_at FROM search_history ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "terms": json.loads(r["terms"]),
            "city": r["city"],
            "uf": r["uf"],
            "total": r["total"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]

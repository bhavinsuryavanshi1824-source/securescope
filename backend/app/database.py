import json
import sqlite3
from pathlib import Path
from typing import Any

from .config import DB_PATH, get_connection

def init_db(db_path: Path = DB_PATH) -> None:
    """Create the scan history table if it does not exist."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = get_connection(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target TEXT NOT NULL,
            findings TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    conn.close()

def save_scan(
    target: str,
    findings: list[dict[str, Any]],
    db_path: Path = DB_PATH,
) -> int:
    """Save scan findings and return the new scan ID."""
    init_db(db_path)
    conn = get_connection(db_path)
    cursor = conn.execute(
        "INSERT INTO scans (target, findings) VALUES (?, ?)",
        (target, json.dumps(findings)),
    )
    conn.commit()
    scan_id = int(cursor.lastrowid)
    conn.close()
    return scan_id

def get_scans(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    """Return saved scans, newest first."""
    init_db(db_path)
    conn = get_connection(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT id, target, findings, created_at
        FROM scans
        ORDER BY id DESC
        """
    ).fetchall()
    conn.close()
    return [
        {
            "id": row["id"],
            "target": row["target"],
            "findings": json.loads(row["findings"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]
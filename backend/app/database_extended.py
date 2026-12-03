import sqlite3, pathlib, json
from .config import DB_PATH, get_connection

def init_db(db_path: pathlib.Path = DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target TEXT NOT NULL,
                findings TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                started_at TEXT,
                finished_at TEXT,
                status TEXT NOT NULL DEFAULT 'queued',
                project_id INTEGER,
                legacy_owner_id INTEGER,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE SET NULL,
                FOREIGN KEY(legacy_owner_id) REFERENCES users(id) ON DELETE SET NULL
            );
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                hashed_password TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin','analyst','system')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(owner_id) REFERENCES users(id) ON DELETE CASCADE
            );
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                resource TEXT NOT NULL,
                timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ip_address TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );
        ''')

def save_scan(target: str, findings: list[dict], owner_id: int | None = None, db_path: pathlib.Path = DB_PATH) -> int:
    init_db(db_path)
    conn = get_connection(db_path)
    if owner_id is not None:
        cur = conn.execute(
            "INSERT INTO scans (target, findings, status, started_at, finished_at, legacy_owner_id) VALUES (?, ?, 'queued', NULL, NULL, ?)",
            (target, json.dumps(findings), owner_id),
        )
    else:
        cur = conn.execute(
            "INSERT INTO scans (target, findings, status, started_at, finished_at) VALUES (?, ?, 'queued', NULL, NULL)",
            (target, json.dumps(findings)),
        )
    conn.commit()
    return int(cur.lastrowid)

def update_scan_status(scan_id: int, status: str, db_path: pathlib.Path = DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE scans SET status = ? WHERE id = ?", (status, scan_id))

def set_scan_results(scan_id: int, findings: list[dict], started: str, finished: str, db_path: pathlib.Path = DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE scans SET findings = ?, started_at = ?, finished_at = ?, status = 'completed' WHERE id = ?",
            (json.dumps(findings), started, finished, scan_id),
        )

def get_scan(scan_id: int, db_path: pathlib.Path = DB_PATH) -> dict | None:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
        if row:
            return dict(row)
    return None

def log_audit(user_id: int, action: str, resource: str, ip: str | None = None, db_path: pathlib.Path = DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO audit_logs (user_id, action, resource, ip_address) VALUES (?, ?, ?, ?)",
            (user_id, action, resource, ip),
        )


def get_scans(db_path: pathlib.Path = DB_PATH) -> list[dict]:
    """Return all scans with owner information, newest first."""
    init_db(db_path)
    conn = get_connection(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT id, target, findings, created_at, legacy_owner_id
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
            "legacy_owner_id": row["legacy_owner_id"],
        }
        for row in rows
    ]

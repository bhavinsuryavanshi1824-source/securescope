import os
from pathlib import Path
import sqlite3

# Centralized configuration for the SecureScope application.
# The database path can be overridden with the SECURESCOPE_DB environment variable.
# If not set, it defaults to the repository root's securescope.db file.

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "securescope.db"
DB_PATH = Path(os.getenv("SECURESCOPE_DB", DEFAULT_DB_PATH))

# Optional JWT secret configuration (used by the authentication module).
# In production this should be set to a strong secret.
JWT_SECRET = os.getenv("SECURESCOPE_JWT_SECRET", "dev-secret-change-me")

def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Return a SQLite connection with foreign‑key enforcement enabled.

    Args:
        db_path: Override path for the connection; defaults to the global DB_PATH.
    """
    path = db_path if db_path is not None else DB_PATH
    # Ensure the parent directory exists.
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    # Enable foreign key constraints for every connection.
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

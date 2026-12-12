"""Schema setup and database readiness helpers."""

import time
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import OperationalError, InterfaceError

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def schema_statements() -> list[str]:
    """Split schema.sql on lines that contain only ';' (keeps function bodies intact)."""
    statements, current = [], []
    for line in SCHEMA_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip() == ";":
            sql = "\n".join(current).strip()
            if sql and not all(l.strip().startswith("--") or not l.strip() for l in current):
                statements.append(sql)
            current = []
        else:
            current.append(line)
    return statements


def apply_schema(conn: Connection) -> None:
    """Create missing catalogue tables/indexes. Never drops or rewrites data."""
    for statement in schema_statements():
        conn.exec_driver_sql(statement)


def wait_for_database(engine: Engine, timeout_seconds: float = 30.0) -> None:
    """Block until PostgreSQL accepts connections, or raise after the timeout."""
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except (OperationalError, InterfaceError) as exc:
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    "PostgreSQL is not reachable. Check DATABASE_URL, or locally start it with "
                    "backend\\scripts\\db.ps1 start."
                ) from exc
            time.sleep(1.0)

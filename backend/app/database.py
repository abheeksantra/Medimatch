"""PostgreSQL connection settings for the MediMatch API.

Credentials come only from environment variables (loaded from ``backend/.env``
when present; that file is git-ignored). Either set ``DATABASE_URL`` or the
individual ``MEDIMATCH_DB_*`` variables. See ``backend/.env.example``.

The pg8000 driver is pure Python, which matters on this PC: Windows Smart App
Control blocks compiled extension modules inside the virtual environment.
"""

import os
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Connection, Engine

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def database_url() -> URL | str:
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        return explicit
    password = os.getenv("MEDIMATCH_DB_PASSWORD")
    if not password:
        raise RuntimeError(
            "Database credentials are not configured. Run backend\\scripts\\db.ps1 init "
            "or copy backend\\.env.example to backend\\.env and fill it in."
        )
    return URL.create(
        "postgresql+pg8000",
        username=os.getenv("MEDIMATCH_DB_USER", "medimatch"),
        password=password,
        host=os.getenv("MEDIMATCH_DB_HOST", "127.0.0.1"),
        port=int(os.getenv("MEDIMATCH_DB_PORT", "5433")),
        database=os.getenv("MEDIMATCH_DB_NAME", "medimatch"),
    )


_engine: Engine | None = None


def get_engine() -> Engine:
    """Create the engine lazily so importing the app never needs a live database."""
    global _engine
    if _engine is None:
        _engine = create_engine(database_url(), pool_pre_ping=True, pool_size=5, max_overflow=5)
    return _engine


def get_conn() -> Iterator[Connection]:
    """FastAPI dependency: one pooled connection per request."""
    with get_engine().connect() as conn:
        yield conn

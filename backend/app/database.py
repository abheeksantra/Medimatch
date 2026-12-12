"""PostgreSQL connection settings for the MediMatch API.

Credentials come only from environment variables (loaded from ``backend/.env``
when present; that file is git-ignored). Either set ``DATABASE_URL`` or the
individual ``MEDIMATCH_DB_*`` variables. See ``backend/.env.example``.

``DATABASE_URL`` may be written the way hosting providers give it (for example
Neon: ``postgresql://user:pw@host/db?sslmode=require``). It is converted for
the pg8000 driver: the scheme becomes ``postgresql+pg8000`` and libpq-only
options such as ``sslmode`` and ``channel_binding`` become a TLS context.

The pg8000 driver is pure Python, which matters on this PC: Windows Smart App
Control blocks compiled extension modules inside the virtual environment.
"""

import os
import ssl
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.pool import NullPool

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# libpq connection options that pg8000 does not understand
_LIBPQ_ONLY = {"sslmode", "channel_binding", "sslrootcert", "sslcert", "sslkey", "connect_timeout"}
_SSL_OFF = {"disable", "allow", "prefer"}


def is_serverless() -> bool:
    """True on Vercel (and anywhere MEDIMATCH_SERVERLESS=1)."""
    return bool(os.getenv("VERCEL")) or os.getenv("MEDIMATCH_SERVERLESS") == "1"


def _from_database_url(raw: str) -> tuple[URL, dict]:
    url = make_url(raw.strip())
    if url.drivername in {"postgres", "postgresql", "postgresql+psycopg2", "postgresql+psycopg"}:
        url = url.set(drivername="postgresql+pg8000")
    query = dict(url.query)
    sslmode = str(query.get("sslmode", "")).lower()
    url = url.set(query={k: v for k, v in query.items() if k not in _LIBPQ_ONLY})
    connect_args: dict = {}
    remote = (url.host or "") not in LOCAL_HOSTS
    if sslmode in {"require", "verify-ca", "verify-full"} or (remote and sslmode not in _SSL_OFF):
        # Remote databases (Neon, etc.) always get certificate-verified TLS
        connect_args["ssl_context"] = ssl.create_default_context()
    return url, connect_args


def database_url() -> URL:
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        return _from_database_url(explicit)[0]
    password = os.getenv("MEDIMATCH_DB_PASSWORD")
    if not password:
        raise RuntimeError(
            "Database credentials are not configured. Set DATABASE_URL, or locally run "
            "backend\\scripts\\db.ps1 init (or copy backend\\.env.example to backend\\.env)."
        )
    return URL.create(
        "postgresql+pg8000",
        username=os.getenv("MEDIMATCH_DB_USER", "medimatch"),
        password=password,
        host=os.getenv("MEDIMATCH_DB_HOST", "127.0.0.1"),
        port=int(os.getenv("MEDIMATCH_DB_PORT", "5433")),
        database=os.getenv("MEDIMATCH_DB_NAME", "medimatch"),
    )


def database_host() -> str:
    """Host name of the configured database (never the password)."""
    return database_url().host or ""


def is_local_database() -> bool:
    return database_host() in LOCAL_HOSTS


_engine: Engine | None = None


def get_engine() -> Engine:
    """Create the engine lazily so importing the app never needs a live database."""
    global _engine
    if _engine is None:
        explicit = os.getenv("DATABASE_URL")
        url, connect_args = _from_database_url(explicit) if explicit else (database_url(), {})
        if is_serverless():
            # Each function instance is short-lived: let the provider's pooler
            # (Neon "-pooler" host) do the pooling instead of holding connections.
            _engine = create_engine(url, poolclass=NullPool, connect_args=connect_args)
        else:
            _engine = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, connect_args=connect_args)
    return _engine


def get_conn() -> Iterator[Connection]:
    """FastAPI dependency: one pooled connection per request."""
    with get_engine().connect() as conn:
        yield conn

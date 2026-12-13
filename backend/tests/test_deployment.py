"""Deployment helper: DATABASE_URL handling (no database needed)."""

from app.database import _from_database_url


def test_neon_url_becomes_pg8000_with_tls():
    url, args = _from_database_url(
        "postgresql://user:pw@ep-x-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    )
    assert url.drivername == "postgresql+pg8000"
    assert dict(url.query) == {}
    assert "ssl_context" in args


def test_local_url_has_no_tls():
    url, args = _from_database_url("postgres://u:p@127.0.0.1:5433/medimatch")
    assert url.drivername == "postgresql+pg8000"
    assert args == {}

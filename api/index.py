"""Vercel Python function: serves the MediMatch FastAPI backend at /api/*.

vercel.json rewrites every /api/... request to this function. FastAPI still
sees the original path (/api/medicines, /api/health, ...), so the routes in
backend/app/main.py are used unchanged.

The public deployment serves only the hand-compiled demo list, never the
C-DAC catalogue (its redistribution licence is unconfirmed).
"""

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

# Wording of the data notices: the deployed database holds the demo list.
os.environ.setdefault("MEDIMATCH_DATASET", "demo")
os.environ.setdefault("MEDIMATCH_SERVERLESS", "1")

from app.main import app  # noqa: E402  (path must be set first)

__all__ = ["app"]

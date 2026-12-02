"""``python -m app.matching.migrations`` — apply pending migrations."""
from __future__ import annotations

from ...database import engine
from . import run_migrations

if __name__ == "__main__":
    applied = run_migrations(engine)
    print("applied:", ", ".join(applied) if applied else "nothing to do")

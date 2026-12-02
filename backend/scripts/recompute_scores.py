"""Refresh stored match scores synchronously.

    cd backend
    .venv\\Scripts\\python.exe scripts\\recompute_scores.py

Useful after bulk edits/imports when you do not want to wait for the worker
sweep. Bounded by MATCHING_SWEEP_LIMIT.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database import SessionLocal, init_db  # noqa: E402
from app.matching.recompute import recompute_all  # noqa: E402


def main() -> int:
    init_db()
    db = SessionLocal()
    try:
        result = recompute_all(db)
        print(
            f"refreshed {result['users']} users and {result['projects']} projects "
            f"({result['scores']} pair scores stored)"
        )
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

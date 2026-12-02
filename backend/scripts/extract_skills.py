"""Run AI skill extraction for every user and project.

    cd backend
    .venv\\Scripts\\python.exe scripts\\extract_skills.py

Without LLM_API_KEY this uses the deterministic keyword extractor and makes no
network calls. Results land in ``skill_inferences`` as pending suggestions;
nothing is written to user_skills / project_skills.

Pass --force to re-extract even when the input text has not changed.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database import SessionLocal, init_db  # noqa: E402
from app.matching.extract import extract_all  # noqa: E402
from app.matching.llm import get_client  # noqa: E402


def main() -> int:
    force = "--force" in sys.argv[1:]
    init_db()
    client = get_client()
    mode = f"LLM ({client.settings.model})" if client.enabled else "keyword fallback (no LLM_API_KEY)"
    print(f"extractor: {mode}")
    db = SessionLocal()
    try:
        result = extract_all(db, force=force)
        print(f"extracted {result['users']} users and {result['projects']} projects")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

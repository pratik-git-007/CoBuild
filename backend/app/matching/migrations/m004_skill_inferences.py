"""Create the AI-inference and LLM-cache tables (step 5).

``skill_inferences`` holds pending/accepted/rejected AI skill suggestions;
``llm_cache`` memoises external model responses by input hash. ``create_all``
creates both on a fresh database, this migration adds them to existing ones.
"""
from __future__ import annotations

from sqlalchemy import Connection


def upgrade(conn: Connection) -> None:
    from ...models import LLMCache, SkillInference

    SkillInference.__table__.create(bind=conn, checkfirst=True)
    LLMCache.__table__.create(bind=conn, checkfirst=True)

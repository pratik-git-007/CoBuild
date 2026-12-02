"""Create the stored-score table (step 4).

``match_scores`` holds the last computed score/breakdown per (user, project).
The background worker owns writes; the API only reads. ``create_all`` creates it
on a fresh database, this migration adds it to existing ones.
"""
from __future__ import annotations

from sqlalchemy import Connection


def upgrade(conn: Connection) -> None:
    from ...models import MatchScoreRow

    MatchScoreRow.__table__.create(bind=conn, checkfirst=True)

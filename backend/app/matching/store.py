"""Persistence for the last computed score of each pair.

The feed reads these rows; the background worker (``recompute.py``) writes
them. ``is_fresh`` is the single definition of "good enough to serve", used by
both the feed and the sweep.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import MatchScoreRow
from .config import SCORE_VERSION, score_ttl_minutes
from .scoring import MatchScore


def _aware(value: dt.datetime | None) -> dt.datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)


def is_fresh(row: MatchScoreRow, ttl_minutes: int | None = None) -> bool:
    """True when the row was produced by this engine version and is not stale."""
    if row.engine != "ai" or row.version != SCORE_VERSION:
        return False
    computed = _aware(row.computed_at)
    if computed is None:
        return False
    ttl = ttl_minutes if ttl_minutes is not None else score_ttl_minutes()
    return dt.datetime.now(dt.timezone.utc) - computed <= dt.timedelta(minutes=ttl)


def get_score(db: Session, user_id: int, project_id: int) -> MatchScoreRow | None:
    return db.execute(
        select(MatchScoreRow).where(
            MatchScoreRow.user_id == user_id,
            MatchScoreRow.project_id == project_id,
        )
    ).scalar_one_or_none()


def fresh_rows_for_user(db: Session, user_id: int) -> list[MatchScoreRow]:
    rows = db.execute(
        select(MatchScoreRow)
        .where(MatchScoreRow.user_id == user_id)
        .order_by(MatchScoreRow.score.desc(), MatchScoreRow.project_id.asc())
    ).scalars().all()
    return [row for row in rows if is_fresh(row)]


def fresh_rows_for_project(db: Session, project_id: int) -> list[MatchScoreRow]:
    rows = db.execute(
        select(MatchScoreRow)
        .where(MatchScoreRow.project_id == project_id)
        .order_by(MatchScoreRow.score.desc(), MatchScoreRow.user_id.asc())
    ).scalars().all()
    return [row for row in rows if is_fresh(row)]


def save_score(
    db: Session,
    user_id: int,
    project_id: int,
    result: MatchScore,
    payload: dict | None = None,
) -> MatchScoreRow:
    """Insert or replace the stored row for a pair (no commit)."""
    row = get_score(db, user_id, project_id)
    if row is None:
        row = MatchScoreRow(user_id=user_id, project_id=project_id)
        db.add(row)
    row.score = round(float(result.score), 1)
    row.breakdown_json = payload if payload is not None else result.as_dict()
    row.engine = "ai"
    row.version = SCORE_VERSION
    row.computed_at = dt.datetime.now(dt.timezone.utc)
    db.flush()
    return row


def save_payload(
    db: Session,
    user_id: int,
    project_id: int,
    payload: dict,
) -> MatchScoreRow:
    """Store an already-built payload (used by the live fallback path)."""
    row = get_score(db, user_id, project_id)
    if row is None:
        row = MatchScoreRow(user_id=user_id, project_id=project_id)
        db.add(row)
    row.score = round(float(payload.get("score", 0.0)), 1)
    row.breakdown_json = payload
    row.engine = "ai"
    row.version = SCORE_VERSION
    row.computed_at = dt.datetime.now(dt.timezone.utc)
    db.flush()
    return row


def delete_user_scores(db: Session, user_id: int) -> int:
    result = db.execute(delete(MatchScoreRow).where(MatchScoreRow.user_id == user_id))
    return int(result.rowcount or 0)


def delete_project_scores(db: Session, project_id: int) -> int:
    result = db.execute(
        delete(MatchScoreRow).where(MatchScoreRow.project_id == project_id)
    )
    return int(result.rowcount or 0)


def item_from_row(row: MatchScoreRow) -> dict:
    """Shape read by the existing routers (project/user added by the caller)."""
    data = dict(row.breakdown_json or {})
    return {
        "score": row.score,
        "components": data.get("components") or {},
        "reasons": data.get("reasons") or [],
        "must_have_coverage": data.get("must_have_coverage", 1.0),
        "matched_skill_ids": data.get("matched_skill_ids") or [],
        "breakdown": data,
    }

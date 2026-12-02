"""FR-5: Swipe interface backend.

FR-5.2 right / left / save, FR-5.3 right swipe -> owner's Interested queue,
FR-5.7 undo last swipe, FR-5.9 limited weekly super interest,
FR-5.11 button controls are a frontend concern backed by these endpoints,
NFR-13 swipes stored reliably (single transaction per action).
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_verified_user
from ..matching import engine_name, score_match
from ..models import Match, Project, ProjectStatus, Swipe, User
from ..ratelimit import limit_swipe
from ..schemas import SwipeIn, SwipeOut
from ..serializers import match_out, project_out

router = APIRouter(prefix="/api/swipes", tags=["swipes"])
settings = get_settings()


@router.post("", response_model=SwipeOut, status_code=status.HTTP_201_CREATED)
def swipe(
    payload: SwipeIn,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    limit_swipe(user.id)

    project = db.get(Project, payload.project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")

    if payload.direction == "right":
        if project.status == ProjectStatus.FULL:
            raise HTTPException(status.HTTP_409_CONFLICT, "Project team is full")
        if project.status in (ProjectStatus.CLOSED, ProjectStatus.COMPLETED):
            raise HTTPException(status.HTTP_409_CONFLICT, "Project is closed")

    is_super = False
    if payload.is_super and payload.direction == "right":
        # FR-5.9: limited super interests per user per week
        week_ago = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)
        used = db.execute(
            select(func.count(Swipe.id)).where(
                Swipe.user_id == user.id,
                Swipe.is_super.is_(True),
                Swipe.created_at >= week_ago,
            )
        ).scalar_one()
        if used >= settings.super_interest_per_week:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Used all {settings.super_interest_per_week} super interests "
                "for this week.",
            )
        is_super = True

    existing = db.execute(
        select(Swipe).where(
            Swipe.user_id == user.id, Swipe.project_id == payload.project_id
        )
    ).scalar_one_or_none()

    if existing:
        if existing.direction == payload.direction and existing.is_super == is_super:
            return _out(existing, db)
        # Re-swiping replaces the previous action (undo re-issues a swipe).
        # Re-confirming a right swipe must not downgrade a super interest.
        if payload.direction == "right" and not is_super and existing.is_super:
            return _out(existing, db)
        existing.direction = payload.direction
        existing.is_super = is_super
        existing.created_at = dt.datetime.now(dt.timezone.utc)
        db.commit()
        db.refresh(existing)
        _after_swipe(project.id, payload.direction)
        return _out(existing, db)

    swipe_row = Swipe(
        user_id=user.id,
        project_id=payload.project_id,
        direction=payload.direction,
        is_super=is_super,
    )
    db.add(swipe_row)
    try:
        db.commit()
    except IntegrityError:
        # Concurrent duplicate (e.g. double-click): fall back to the stored row.
        db.rollback()
        existing = db.execute(
            select(Swipe).where(
                Swipe.user_id == user.id, Swipe.project_id == payload.project_id
            )
        ).scalar_one_or_none()
        if existing is None:
            raise
        return _out(existing, db)
    db.refresh(swipe_row)
    _after_swipe(project.id, payload.direction)
    return _out(swipe_row, db)


def _after_swipe(project_id: int, direction: str) -> None:
    """Queue an owner-side refresh; scoring never happens in the request."""
    if direction == "right" and engine_name() == "ai":
        from ..matching.recompute import enqueue_project

        enqueue_project(project_id)


def _out(row: Swipe, db: Session) -> SwipeOut:
    """FR-5.3/FR-5.6: a right swipe may already be matched (owner accepted
    earlier via invite) — surface the match so the UI can open chat."""
    match = None
    if row.direction == "right":
        m = db.execute(
            select(Match).where(
                Match.project_id == row.project_id,
                Match.candidate_id == row.user_id,
            )
        ).scalar_one_or_none()
        if m:
            match = match_out(m, db)
    return SwipeOut(
        id=row.id,
        project_id=row.project_id,
        direction=row.direction,
        is_super=row.is_super,
        match=match,
    )


@router.delete("/undo")
def undo_last_swipe(
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-5.7: undo the most recent swipe."""
    last = db.execute(
        select(Swipe)
        .where(Swipe.user_id == user.id)
        .order_by(Swipe.created_at.desc(), Swipe.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if last is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No swipe to undo")
    data = {"project_id": last.project_id, "direction": last.direction}
    db.delete(last)
    db.commit()
    return {"status": "undone", **data}


@router.get("/saved")
def saved_projects(
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-5.2: projects the candidate saved for later."""
    rows = db.execute(
        select(Swipe).where(
            Swipe.user_id == user.id, Swipe.direction == "saved"
        ).order_by(Swipe.created_at.desc())
    ).scalars().all()
    out = []
    for row in rows:
        project = db.get(Project, row.project_id)
        if project:
            out.append(project_out(project, db, user))
    return out


@router.get("/recent")
def recent_swipes(
    limit: int = 20,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Swipe).where(Swipe.user_id == user.id)
        .order_by(Swipe.created_at.desc()).limit(limit)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "project_id": r.project_id,
            "direction": r.direction,
            "is_super": r.is_super,
            "created_at": r.created_at,
            "score": _recent_score(db, user, r.project_id),
        }
        for r in rows
    ]


def _recent_score(db: Session, user: User, project_id: int) -> float | None:
    project = db.get(Project, project_id)
    if project is None:
        return None
    if engine_name() == "ai":
        from ..matching.feed import pair_item

        item = pair_item(db, user.id, project_id)
        return item["score"] if item else None
    return score_match(user, project, db)["score"]


@router.get("/super-remaining")
def super_remaining(user: User = Depends(get_verified_user), db: Session = Depends(get_db)):
    week_ago = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)
    used = db.execute(
        select(func.count(Swipe.id)).where(
            Swipe.user_id == user.id,
            Swipe.is_super.is_(True),
            Swipe.created_at >= week_ago,
        )
    ).scalar_one()
    return {"remaining": max(0, settings.super_interest_per_week - used)}

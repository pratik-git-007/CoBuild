"""FR-4: Compatibility scoring, ranked suggestions and filters.

FR-4.6 ranked Suggested Projects feed (batched, already-swiped excluded),
FR-4.8 reasons behind each score, FR-4.9 filters by domain / time / mode.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_verified_user
from ..matching import rank_projects_for_candidate
from ..models import Project, ProjectStatus, User
from ..schemas import SuggestedProjectOut
from ..serializers import project_out

router = APIRouter(prefix="/api/suggestions", tags=["suggestions"])
settings = get_settings()


@router.get("/projects", response_model=list[SuggestedProjectOut])
def suggested_projects(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=50),          # FR-5.12 batches of 10
    domain: str | None = None,                            # FR-4.9
    max_hours: int | None = Query(default=None, ge=0),    # FR-4.9
    mode: str | None = None,                              # FR-4.9
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """Ranked Suggested Projects feed for the signed-in candidate."""
    stmt = select(Project).where(Project.status == ProjectStatus.OPEN)
    if domain:
        stmt = stmt.where(Project.domain.ilike(domain.strip()))
    if max_hours is not None:
        stmt = stmt.where(Project.hours_per_week <= max_hours)
    if mode:
        # "either" mode satisfies any candidate preference
        stmt = stmt.where(Project.mode.in_([mode, "either"]))

    projects = db.execute(stmt.limit(1000)).scalars().all()
    ranked = rank_projects_for_candidate(user, projects, db)  # hard filters inside

    page = ranked[offset : offset + limit]
    return [
        SuggestedProjectOut(
            project=project_out(row["project"], db, user),
            score=row["score"],
            components=row["components"],
            reasons=row["reasons"],
        )
        for row in page
    ]


@router.get("/projects/count")
def suggested_count(user: User = Depends(get_verified_user), db: Session = Depends(get_db)):
    projects = db.execute(
        select(Project).where(Project.status == ProjectStatus.OPEN).limit(1000)
    ).scalars().all()
    return {"count": len(rank_projects_for_candidate(user, projects, db))}

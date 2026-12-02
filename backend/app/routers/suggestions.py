"""FR-4: Compatibility scoring, ranked suggestions and filters.

FR-4.6 ranked Suggested Projects feed (batched, already-swiped excluded),
FR-4.8 reasons behind each score, FR-4.9 filters by domain / time / mode.

The AI engine reads precomputed scores (step 4); the legacy engine keeps its
live loop so ``MATCHING_ENGINE=legacy`` is a full rollback.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_verified_user
from ..matching import engine_name, rank_projects_for_candidate
from ..matching.reasons import public_breakdown
from ..models import Project, ProjectStatus, User
from ..schemas import SuggestedProjectOut
from ..serializers import project_out

router = APIRouter(prefix="/api/suggestions", tags=["suggestions"])
settings = get_settings()


def _breakdown_kwargs(item: dict) -> dict:
    """Step 6: attach weights/matched/missing/related to each suggestion."""
    return public_breakdown(item.get("breakdown"))


def _legacy_feed(
    db: Session,
    user: User,
    offset: int,
    limit: int,
    domain: str | None,
    max_hours: int | None,
    mode: str | None,
):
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
            **_breakdown_kwargs(row),
        )
        for row in page
    ]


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
    if engine_name() == "ai":
        from ..matching.feed import project_feed

        return [
            SuggestedProjectOut(
                project=project_out(item["project"], db, user),
                score=item["score"],
                components=item["components"],
                reasons=item["reasons"],
                matched_skill_ids=item.get("matched_skill_ids", []),
                **_breakdown_kwargs(item),
            )
            for item in project_feed(
                db,
                user,
                offset=offset,
                limit=limit,
                domain=domain,
                max_hours=max_hours,
                mode=mode,
            )
        ]

    return _legacy_feed(db, user, offset, limit, domain, max_hours, mode)


@router.get("/projects/count")
def suggested_count(user: User = Depends(get_verified_user), db: Session = Depends(get_db)):
    if engine_name() == "ai":
        from ..matching.feed import project_feed_count

        return {"count": project_feed_count(db, user)}

    projects = db.execute(
        select(Project).where(Project.status == ProjectStatus.OPEN).limit(1000)
    ).scalars().all()
    return {"count": len(rank_projects_for_candidate(user, projects, db))}

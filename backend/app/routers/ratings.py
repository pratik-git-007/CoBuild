"""FR-9: Ratings and reputation.

FR-9.1 prompt after completion/leave, FR-9.2 reputation from ratings,
FR-9.3 response rate + completed projects as stats, FR-9.4 aggregates only
(individual ratings are never exposed).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, get_verified_user
from ..models import Match, MatchStatus, Project, ProjectStatus, Rating, User
from ..notify import notify
from ..schemas import RatingAggregate, RatingIn
from ..serializers import user_out

router = APIRouter(prefix="/api/ratings", tags=["ratings"])


def _recompute_reputation(db: Session, user_id: int) -> float:
    """FR-9.2: weighted average of aggregate ratings -> 0..5 scale."""
    rows = db.execute(
        select(Rating).where(Rating.ratee_id == user_id)
    ).scalars().all()
    if not rows:
        return 0.6  # neutral default (new user)
    avg = sum(
        (r.reliability + r.communication + r.skill) / 3 for r in rows
    ) / len(rows)
    return round(avg, 2)


def _bump_response_rate(db: Session, user_id: int) -> None:
    """FR-9.3: responses to invitations / decisions made."""
    user = db.get(User, user_id)
    if user:
        db.flush()


@router.post("", status_code=status.HTTP_201_CREATED)
def submit_rating(
    payload: RatingIn,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    match = db.execute(
        select(Match).where(
            Match.project_id == payload.project_id,
            Match.candidate_id == payload.ratee_id,
        )
    ).scalar_one_or_none()
    project = db.get(Project, payload.project_id)
    if project is None or match is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such collaboration")

    # Only teammates of this project may rate each other
    participant_ids = {project.owner_id, payload.ratee_id}
    if user.id not in participant_ids or user.id == payload.ratee_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cannot rate this user")

    # FR-9.1: prompt appears when the project is completed or a member left
    if project.status not in (
        ProjectStatus.COMPLETED, ProjectStatus.CLOSED, ProjectStatus.FULL
    ) and match.status not in (MatchStatus.ENDED, MatchStatus.EXPIRED):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Ratings open after the project completes or a member leaves",
        )

    existing = db.execute(
        select(Rating).where(
            Rating.project_id == payload.project_id,
            Rating.rater_id == user.id,
            Rating.ratee_id == payload.ratee_id,
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Already rated")

    rating = Rating(
        project_id=payload.project_id,
        rater_id=user.id,
        ratee_id=payload.ratee_id,
        reliability=payload.reliability,
        communication=payload.communication,
        skill=payload.skill,
    )
    db.add(rating)

    ratee = db.get(User, payload.ratee_id)
    if ratee:
        ratee.reputation = _recompute_reputation(db, payload.ratee_id)
        notify(
            db, ratee, "rating",
            "You received a rating",
            f"Your teammate on “{project.title}” rated you.",
            link=f"/users/{ratee.id}",
        )
    db.commit()
    return {"status": "recorded"}


@router.get("/pending")
def pending_ratings(
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-9.1: projects where ratings are due for this user."""
    from ..models import ProjectStatus as PS

    own_projects = db.execute(
        select(Project).where(Project.owner_id == user.id)
    ).scalars().all()
    member_matches = db.execute(
        select(Match).where(
            Match.candidate_id == user.id,
            Match.status.in_([MatchStatus.TEAMMATE, MatchStatus.ENDED, MatchStatus.EXPIRED]),
        )
    ).scalars().all()

    project_ids = {p.id for p in own_projects if p.status in (
        PS.COMPLETED, PS.CLOSED, PS.FULL
    )}
    project_ids |= {m.project_id for m in member_matches}

    pending = []
    for pid in project_ids:
        project = db.get(Project, pid)
        if project is None:
            continue
        # Everyone who was on the team
        team = db.execute(
            select(Match).where(Match.project_id == pid)
        ).scalars().all()
        team_ids = {project.owner_id} | {m.candidate_id for m in team}
        team_ids.discard(user.id)
        for tid in team_ids:
            already = db.execute(
                select(Rating).where(
                    Rating.project_id == pid,
                    Rating.rater_id == user.id,
                    Rating.ratee_id == tid,
                )
            ).scalar_one_or_none()
            if already is None:
                target = db.get(User, tid)
                if target:
                    pending.append(
                        {
                            "project_id": pid,
                            "project_title": project.title,
                            "ratee_id": tid,
                            "ratee_name": target.name,
                        }
                    )
    return pending


@router.get("/user/{user_id}", response_model=RatingAggregate)
def user_rating_aggregate(
    user_id: int,
    db: Session = Depends(get_db),
):
    """FR-9.4: aggregates only — individual ratings are never returned."""
    rows = db.execute(select(Rating).where(Rating.ratee_id == user_id)).scalars().all()
    if not rows:
        return RatingAggregate()
    return RatingAggregate(
        count=len(rows),
        reliability=round(sum(r.reliability for r in rows) / len(rows), 2),
        communication=round(sum(r.communication for r in rows) / len(rows), 2),
        skill=round(sum(r.skill for r in rows) / len(rows), 2),
        average=round(sum(
            (r.reliability + r.communication + r.skill) / 3 for r in rows
        ) / len(rows), 2),
    )


@router.get("/stats/{user_id}")
def user_stats(
    user_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """FR-9.3: response rate and completed projects as profile statistics."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return {
        "reputation": target.reputation,
        "response_rate": target.response_rate,
        "completed_projects": target.completed_projects,
        "ratings_count": db.execute(
            select(func.count(Rating.id)).where(Rating.ratee_id == user_id)
        ).scalar_one(),
    }

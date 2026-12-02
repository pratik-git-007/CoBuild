"""FR-3: Project posting and management, plus owner-side queues
(FR-4.7 suggested candidates, FR-5.4 interested queue, FR-5.5 invitations,
FR-5.10 decline reasons, FR-8 team management).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user, get_verified_user
from ..matching import engine_name, rank_candidates_for_project, score_match
from ..models import (
    Decision,
    Match,
    MatchStatus,
    OwnerDecision,
    Project,
    ProjectSkill,
    ProjectStatus,
    Swipe,
    User,
)
from ..notify import notify
from ..schemas import (
    DecisionIn,
    InterestedCandidateOut,
    ProjectIn,
    ProjectOut,
    ProjectUpdate,
    SkillSuggestionAccept,
    SkillSuggestionOut,
    SuggestedCandidateOut,
)
from ..serializers import has_decision, project_out, skill_inference_out, user_out

router = APIRouter(prefix="/api/projects", tags=["projects"])
settings = get_settings()


def _breakdown_kwargs(item: dict) -> dict:
    """Step 6: weights/matched/missing/related for an owner-side candidate."""
    from ..matching.reasons import public_breakdown

    return public_breakdown(item.get("breakdown"))


def _load_project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return project


def _require_owner(project: Project, user: User) -> None:
    if project.owner_id != user.id and not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your project")


def _refresh_project_scores(db: Session, project_id: int) -> None:
    """Drop stale owner-side scores and queue a background refresh."""
    if engine_name() != "ai":
        return
    from ..matching.recompute import enqueue_extract_project, enqueue_project
    from ..matching.store import delete_project_scores

    delete_project_scores(db, project_id)
    db.commit()
    enqueue_project(project_id)
    enqueue_extract_project(project_id)


def _candidate_rows(db: Session, project: Project, candidates: list[User]) -> list[dict]:
    """Score the interested queue with the active engine."""
    if engine_name() == "ai":
        from ..matching.feed import candidate_items

        return candidate_items(db, project, [candidate.id for candidate in candidates])
    return rank_candidates_for_project(project, candidates, db)


def _apply_skills(project: Project, skills: list, db: Session) -> None:
    """Replace a project's required skills.

    ``create_project`` passes validated ``ProjectSkillIn`` models, while
    ``update_project`` passes plain dicts (``ProjectUpdate.model_dump()``).
    Accept both shapes and ignore duplicate skill ids.
    """
    project.skills.clear()
    db.flush()
    seen: set[int] = set()
    for item in skills:
        if isinstance(item, dict):
            skill_id = item.get("skill_id")
            priority = item.get("priority") or "must"
            min_proficiency = item.get("min_proficiency") or "intermediate"
        else:
            skill_id = item.skill_id
            priority = item.priority
            min_proficiency = item.min_proficiency
        if skill_id is None or skill_id in seen:
            continue
        seen.add(skill_id)
        project.skills.append(
            ProjectSkill(
                skill_id=skill_id,
                priority=priority,
                min_proficiency=min_proficiency,
            )
        )


# --------------------------------------------------------------------------- #
# FR-3.1 – FR-3.3 create
# --------------------------------------------------------------------------- #
@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectIn,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    active = db.execute(
        select(func.count(Project.id)).where(
            Project.owner_id == user.id,
            Project.status.in_([ProjectStatus.OPEN, ProjectStatus.PAUSED]),
        )
    ).scalar_one()
    if active >= settings.max_active_projects:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Active project limit reached ({settings.max_active_projects}). "
            "Close a project first.",
        )
    project = Project(owner_id=user.id, **payload.model_dump(exclude={"skills"}))
    db.add(project)
    db.flush()
    _apply_skills(project, payload.skills, db)
    db.commit()
    db.refresh(project)
    _refresh_project_scores(db, project.id)
    return project_out(project, db, user)


# --------------------------------------------------------------------------- #
# List / detail
# --------------------------------------------------------------------------- #
@router.get("")
def list_projects(
    mine: bool = False,
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Project)
    if mine:
        stmt = stmt.where(Project.owner_id == user.id)
    if status_filter:
        stmt = stmt.where(Project.status == status_filter)
    projects = db.execute(
        stmt.order_by(Project.created_at.desc()).limit(200)
    ).scalars().all()
    return [project_out(p, db, user) for p in projects]


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _load_project(db, project_id)
    return project_out(project, db, user)


# --------------------------------------------------------------------------- #
# FR-3.4 edit / pause / close / delete, FR-3.5 mark full
# --------------------------------------------------------------------------- #
@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    project = _load_project(db, project_id)
    _require_owner(project, user)
    data = payload.model_dump(exclude_unset=True)
    skills = data.pop("skills", None)

    new_status = data.get("status")
    if new_status and new_status not in (
        ProjectStatus.OPEN, ProjectStatus.PAUSED, ProjectStatus.CLOSED,
        ProjectStatus.FULL, ProjectStatus.COMPLETED,
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid status")

    for field, value in data.items():
        setattr(project, field, value)
    if skills is not None:
        _apply_skills(project, skills, db)

    # FR-3.5: marking full closes the project to new interest automatically
    if new_status == ProjectStatus.FULL:
        project.status = ProjectStatus.FULL

    db.commit()
    db.refresh(project)
    _refresh_project_scores(db, project.id)
    return project_out(project, db, user)


@router.delete("/{project_id}")
def delete_project(
    project_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    project = _load_project(db, project_id)
    _require_owner(project, user)
    db.delete(project)
    db.commit()
    return {"status": "deleted"}


# --------------------------------------------------------------------------- #
# FR-5.4 owner's Interested queue (candidates who swiped right)
# --------------------------------------------------------------------------- #
@router.get("/{project_id}/interested", response_model=list[InterestedCandidateOut])
def interested_queue(
    project_id: int,
    include_suggested: bool = False,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    project = _load_project(db, project_id)
    _require_owner(project, user)

    swiped_ids = [
        row[0]
        for row in db.execute(
            select(Swipe.user_id).where(
                Swipe.project_id == project_id, Swipe.direction == "right"
            )
        ).all()
    ]

    results: list[InterestedCandidateOut] = []
    if swiped_ids:
        candidates = db.execute(
            select(User).where(User.id.in_(swiped_ids))
        ).scalars().all()
        ranked = _candidate_rows(db, project, candidates)
        for row in ranked:
            swipe = db.execute(
                select(Swipe).where(
                    Swipe.project_id == project_id,
                    Swipe.user_id == row["user"].id,
                    Swipe.direction == "right",
                )
            ).scalars().first()
            results.append(
                InterestedCandidateOut(
                    user=user_out(row["user"], user),
                    score=row["score"],
                    components=row["components"],
                    reasons=row["reasons"],
                    is_super=bool(swipe and swipe.is_super),
                    has_interest=True,
                    decision=has_decision(db, project_id, row["user"].id),
                    **_breakdown_kwargs(row),
                )
            )

    # FR-5.5: suggested candidates who have not shown interest yet
    if include_suggested:
        seen = set(swiped_ids)
        if engine_name() == "ai":
            from ..matching.feed import candidate_suggestions

            ranked_suggested = candidate_suggestions(db, project, limit=20)
        else:
            all_users = db.execute(
                select(User).where(
                    User.id != project.owner_id,
                    User.is_verified.is_(True),
                    User.status == "active",
                ).limit(500)
            ).scalars().all()
            ranked_suggested = rank_candidates_for_project(project, all_users, db)
        for row in ranked_suggested:
            if row["user"].id in seen:
                continue
            results.append(
                InterestedCandidateOut(
                    user=user_out(row["user"], user),
                    score=row["score"],
                    components=row["components"],
                    reasons=row["reasons"],
                    has_interest=False,
                    decision=has_decision(db, project_id, row["user"].id),
                    **_breakdown_kwargs(row),
                )
            )

    # Super interests always float to the top (FR-5.9)
    results.sort(
        key=lambda r: (r.is_super, r.has_interest, r.score), reverse=True
    )
    return results


# --------------------------------------------------------------------------- #
# FR-4.7 ranked suggested candidates for this project
# --------------------------------------------------------------------------- #
@router.get("/{project_id}/suggestions", response_model=list[SuggestedCandidateOut])
def project_suggestions(
    project_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    project = _load_project(db, project_id)
    _require_owner(project, user)
    if engine_name() == "ai":
        from ..matching.feed import candidate_suggestions

        return [
            SuggestedCandidateOut(
                user=user_out(row["user"], user), score=row["score"],
                components=row["components"], reasons=row["reasons"],
                matched_skill_ids=row.get("matched_skill_ids", []),
                **_breakdown_kwargs(row),
            )
            for row in candidate_suggestions(db, project, limit=limit)
        ]

    candidates = db.execute(
        select(User)
        .where(User.is_verified.is_(True), User.status == "active")
        .limit(1000)
    ).scalars().all()
    ranked = rank_candidates_for_project(project, candidates, db)
    return [
        SuggestedCandidateOut(
            user=user_out(row["user"], user), score=row["score"],
            components=row["components"], reasons=row["reasons"],
            **_breakdown_kwargs(row),
        )
        for row in ranked[:limit]
    ]


# --------------------------------------------------------------------------- #
# Step 6: AI skill suggestions for this project (owner only)
# --------------------------------------------------------------------------- #
def _project_inference(db: Session, project_id: int, inference_id: int):
    from ..matching.extract import get_inference
    from ..models import InferenceStatus

    row = get_inference(db, inference_id)
    if row is None or row.entity_type != "project" or row.entity_id != project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Suggestion not found")
    if row.status == InferenceStatus.REJECTED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Suggestion was rejected")
    return row


@router.get("/{project_id}/skill-suggestions", response_model=list[SkillSuggestionOut])
def project_skill_suggestions(
    project_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """Pending skills the extractor found in the project's own text (step 6)."""
    from ..matching.extract import inferences_for
    from ..models import InferenceStatus

    project = _load_project(db, project_id)
    _require_owner(project, user)
    return [
        skill_inference_out(row)
        for row in inferences_for(
            db, "project", project_id, [InferenceStatus.SUGGESTED]
        )
    ]


@router.post(
    "/{project_id}/skill-suggestions/{inference_id}/accept",
    response_model=SkillSuggestionOut,
)
def accept_project_skill_suggestion(
    project_id: int,
    inference_id: int,
    payload: SkillSuggestionAccept | None = None,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    from ..matching.extract import accept_inference

    project = _load_project(db, project_id)
    _require_owner(project, user)
    row = _project_inference(db, project_id, inference_id)
    options = payload or SkillSuggestionAccept()
    accept_inference(
        db,
        row,
        priority=options.priority,
        min_proficiency=options.min_proficiency,
    )
    db.commit()
    db.refresh(row)
    _refresh_project_scores(db, project_id)
    return skill_inference_out(row)


@router.post(
    "/{project_id}/skill-suggestions/{inference_id}/reject",
    response_model=SkillSuggestionOut,
)
def reject_project_skill_suggestion(
    project_id: int,
    inference_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    from ..matching.extract import reject_inference

    project = _load_project(db, project_id)
    _require_owner(project, user)
    row = _project_inference(db, project_id, inference_id)
    reject_inference(db, row)
    db.commit()
    db.refresh(row)
    return skill_inference_out(row)


# --------------------------------------------------------------------------- #
# FR-5.4 / FR-5.5 / FR-5.6 / FR-5.10 owner decisions
# --------------------------------------------------------------------------- #
@router.post("/{project_id}/decisions")
def decide(
    project_id: int,
    payload: DecisionIn,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    project = _load_project(db, project_id)
    _require_owner(project, user)

    if project.status == ProjectStatus.FULL and payload.decision in (
        Decision.ACCEPT, Decision.INVITE
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Project team is full"
        )

    candidate = db.get(User, payload.candidate_id)
    if candidate is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Candidate not found")

    decision = OwnerDecision(
        project_id=project_id,
        candidate_id=payload.candidate_id,
        decision=payload.decision,
        reason=payload.reason.strip(),
    )
    db.add(decision)

    match = None
    if payload.decision in (Decision.ACCEPT, Decision.INVITE):
        # FR-5.6: match exists when candidate interest AND owner acceptance
        # both exist (an invite counts as pre-acceptance).
        interested = db.execute(
            select(Swipe).where(
                Swipe.project_id == project_id,
                Swipe.user_id == payload.candidate_id,
                Swipe.direction == "right",
            )
        ).scalar_one_or_none()
        already = db.execute(
            select(Match).where(
                Match.project_id == project_id,
                Match.candidate_id == payload.candidate_id,
            )
        ).scalar_one_or_none()
        if already is not None:
            match = already
        elif interested is not None or payload.decision == Decision.INVITE:
            match = Match(project_id=project_id, candidate_id=payload.candidate_id)
            db.add(match)
            db.flush()
            from ..models import Chat, ChatMember

            chat = Chat(type="direct", match_id=match.id)
            db.add(chat)
            db.flush()
            db.add_all(
                [
                    ChatMember(chat_id=chat.id, user_id=project.owner_id),
                    ChatMember(chat_id=chat.id, user_id=payload.candidate_id),
                ]
            )
            notify(
                db, candidate, "match",
                f"New match on “{project.title}”",
                f"{user.name or 'The owner'} accepted you as a teammate.",
                link=f"/matches/{match.id}",
            )
            notify(
                db, project.owner_id, "interest",
                f"New match on “{project.title}”",
                f"You matched with {candidate.name}.",
                link=f"/matches/{match.id}",
            )

    db.commit()
    if match:
        db.refresh(match)
    _refresh_project_scores(db, project_id)
    return {
        "status": "ok",
        "decision": payload.decision,
        "match_id": match.id if match else None,
    }


# --------------------------------------------------------------------------- #
# FR-8 team management
# --------------------------------------------------------------------------- #
@router.get("/{project_id}/team")
def project_team(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = _load_project(db, project_id)
    members = db.execute(
        select(Match).where(
            Match.project_id == project_id, Match.status == MatchStatus.TEAMMATE
        )
    ).scalars().all()
    member_data = []
    for m in members:
        u = db.get(User, m.candidate_id)
        if u:
            member_data.append(
                {
                    "id": u.id, "name": u.name, "reputation": u.reputation,
                    "match_id": m.id,
                }
            )
    return {
        "team_size": project.team_size,
        "filled": len(member_data),
        "open_slots": max(0, project.team_size - len(member_data)),
        "members": member_data,
    }


@router.post("/{project_id}/team/{match_id}/promote")
def promote_member(
    project_id: int,
    match_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-8.1: owner marks an accepted candidate as a team member."""
    project = _load_project(db, project_id)
    _require_owner(project, user)
    match = db.get(Match, match_id)
    if match is None or match.project_id != project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    match.status = MatchStatus.TEAMMATE
    db.commit()
    return {"status": "teammate"}


@router.post("/{project_id}/team/{match_id}/remove")
def remove_member(
    project_id: int,
    match_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-8.3: owner removes a team member (member can also leave via /matches)."""
    project = _load_project(db, project_id)
    _require_owner(project, user)
    match = db.get(Match, match_id)
    if match is None or match.project_id != project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    match.status = MatchStatus.ENDED
    db.commit()
    return {"status": "removed"}

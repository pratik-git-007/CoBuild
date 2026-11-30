"""FR-10.2-10.4: administrator tooling — reports triage, user moderation,
skill list management, and the admin dashboard.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_admin
from ..models import (
    Match,
    Message,
    Project,
    ProjectStatus,
    Report,
    Skill,
    Swipe,
    User,
    UserStatus,
)
from ..schemas import AdminStats, ReportOut, SkillOut
from ..serializers import user_out

router = APIRouter(prefix="/api/admin", tags=["admin"])


# --------------------------------------------------------------------------- #
# FR-10.4 dashboard
# --------------------------------------------------------------------------- #
@router.get("/stats", response_model=AdminStats)
def dashboard(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    def count(model, *where) -> int:
        stmt = select(func.count(model.id))
        for clause in where:
            stmt = stmt.where(clause)
        return db.execute(stmt).scalar_one()

    return AdminStats(
        users=count(User),
        verified_users=count(User, User.is_verified.is_(True)),
        projects=count(Project),
        open_projects=count(Project, Project.status == ProjectStatus.OPEN),
        matches=count(Match),
        messages=count(Message),
        reports_open=count(Report, Report.status == "open"),
        skills=count(Skill),
    )


@router.get("/users")
def list_users(
    q: str = "",
    limit: int = Query(default=100, le=500),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(User).order_by(User.created_at.desc()).limit(limit)
    if q:
        stmt = select(User).where(
            (User.email.ilike(f"%{q}%")) | (User.name.ilike(f"%{q}%"))
        ).order_by(User.created_at.desc()).limit(limit)
    users = db.execute(stmt).scalars().all()
    return [
        {
            **user_out(u, admin),
            "email": u.email,
            "is_verified": u.is_verified,
            "status": u.status,
            "is_admin": u.is_admin,
        }
        for u in users
    ]


# --------------------------------------------------------------------------- #
# FR-10.1 / FR-10.2 reports review + content/user actions
# --------------------------------------------------------------------------- #
@router.get("/reports", response_model=list[ReportOut])
def list_reports(
    status_filter: str | None = Query(default=None, alias="status"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(Report)
    if status_filter:
        stmt = stmt.where(Report.status == status_filter)
    rows = db.execute(stmt.order_by(Report.created_at.desc()).limit(500)).scalars().all()
    return [ReportOut.model_validate(r) for r in rows]


@router.post("/reports/{report_id}/action")
def act_on_report(
    report_id: int,
    payload: dict,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """FR-10.2: review reports, remove content, suspend or ban users."""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")

    action = payload.get("action", "dismiss")
    resolution = str(payload.get("resolution", ""))[:500]

    if action == "dismiss":
        report.status = "dismissed"
    elif action == "remove_content":
        report.status = "actioned"
        _remove_target(report, db)
    elif action in ("suspend", "ban"):
        report.status = "actioned"
        target_user_id = None
        if report.target_type == "profile":
            target_user_id = report.target_id
        elif report.target_type == "project":
            project = db.get(Project, report.target_id)
            target_user_id = project.owner_id if project else None
        elif report.target_type == "message":
            message = db.get(Message, report.target_id)
            target_user_id = message.sender_id if message else None
        if target_user_id:
            target = db.get(User, target_user_id)
            if target and not target.is_admin:
                target.status = (
                    UserStatus.SUSPENDED if action == "suspend" else UserStatus.BANNED
                )
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown action")

    report.resolution = resolution
    db.commit()
    return {"status": report.status, "action": action}


def _remove_target(report: Report, db: Session) -> None:
    if report.target_type == "project":
        project = db.get(Project, report.target_id)
        if project:
            project.status = ProjectStatus.CLOSED
            project.description = "[removed by moderation]"
            project.title = "[removed]"
    elif report.target_type == "message":
        message = db.get(Message, report.target_id)
        if message:
            message.text = "[removed by moderation]"
    elif report.target_type == "profile":
        user = db.get(User, report.target_id)
        if user and not user.is_admin:
            user.status = UserStatus.SUSPENDED


# --------------------------------------------------------------------------- #
# FR-10.3 manage master skill list + merge duplicates
# --------------------------------------------------------------------------- #
@router.get("/skills/pending", response_model=list[SkillOut])
def pending_skills(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Skill).where(Skill.is_approved.is_(False)).order_by(Skill.created_at.desc())
    ).scalars().all()
    return [SkillOut.model_validate(s) for s in rows]


@router.post("/skills/{skill_id}/approve", response_model=SkillOut)
def approve_skill(
    skill_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Normalise a free-text skill into the master list (FR-2.3 / FR-10.3)."""
    skill = db.get(Skill, skill_id)
    if skill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill not found")
    skill.is_approved = True
    db.commit()
    db.refresh(skill)
    return SkillOut.model_validate(skill)


@router.post("/skills/{skill_id}/category")
def set_skill_category(
    skill_id: int,
    payload: dict,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    skill = db.get(Skill, skill_id)
    if skill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill not found")
    skill.category = str(payload.get("category", ""))[:80]
    skill.is_approved = True
    db.commit()
    return SkillOut.model_validate(skill)


@router.post("/skills/merge")
def merge_skills(
    payload: dict,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """FR-10.3: merge duplicate skills into one master entry."""
    from ..models import ProjectSkill, UserSkill

    source_id = payload.get("source_skill_id")
    target_id = payload.get("target_skill_id")
    if not source_id or not target_id or source_id == target_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Provide two different skills")
    source = db.get(Skill, source_id)
    target = db.get(Skill, target_id)
    if source is None or target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill not found")

    # Drop user duplicates, then re-point
    dup_users = db.execute(
        select(UserSkill.user_id).where(UserSkill.skill_id == target_id)
    ).scalars().all()
    for us in db.execute(
        select(UserSkill).where(UserSkill.skill_id == source_id)
    ).scalars():
        if us.user_id in dup_users:
            db.delete(us)
        else:
            us.skill_id = target_id

    for ps in db.execute(
        select(ProjectSkill).where(ProjectSkill.skill_id == source_id)
    ).scalars():
        existing = db.execute(
            select(ProjectSkill).where(
                ProjectSkill.project_id == ps.project_id,
                ProjectSkill.skill_id == target_id,
            )
        ).scalar_one_or_none()
        if existing:
            db.delete(ps)
        else:
            ps.skill_id = target_id

    related = set(target.related_skill_ids or []) | set(source.related_skill_ids or [])
    related.discard(source_id)
    target.related_skill_ids = sorted(related)
    db.delete(source)
    db.commit()
    return {"status": "merged", "target_skill_id": target_id}


# --------------------------------------------------------------------------- #
# Data export for admins isn't needed; users export via /api/auth/account.
# --------------------------------------------------------------------------- #
@router.post("/users/{user_id}/status")
def set_user_status(
    user_id: int,
    payload: dict,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if target.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot change your own status")
    new_status = payload.get("status")
    if new_status not in (
        UserStatus.ACTIVE, UserStatus.SUSPENDED, UserStatus.BANNED
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid status")
    target.status = new_status
    db.commit()
    return {"user_id": user_id, "status": target.status}


@router.post("/users/{user_id}/verify")
def verify_user(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin can manually verify a user (e.g. after out-of-band confirmation)."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    target.is_verified = True
    db.commit()
    return {"user_id": user_id, "is_verified": True}

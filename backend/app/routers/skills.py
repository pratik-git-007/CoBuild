"""Master skill list (FR-2.2 predefined list, FR-10.3 admin management)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import ProjectSkill, Skill, User, UserSkill
from ..schemas import SkillCreate, SkillOut

router = APIRouter(prefix="/api/skills", tags=["skills"])


@router.get("")
def list_skills(
    q: str = "",
    include_pending: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Skill).order_by(Skill.category, Skill.name)
    if not include_pending:
        stmt = stmt.where(Skill.is_approved.is_(True))
    if q:
        stmt = stmt.where(
            or_(Skill.name.ilike(f"%{q}%"), Skill.category.ilike(f"%{q}%"))
        )
    return [SkillOut.model_validate(s) for s in db.execute(stmt).scalars()]


@router.post("", response_model=SkillOut, status_code=status.HTTP_201_CREATED)
def create_skill(
    payload: SkillCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Users may propose skills; unlisted ones await admin normalisation."""
    existing = db.execute(
        select(Skill).where(Skill.name.ilike(payload.name.strip()))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Skill already exists")
    skill = Skill(
        name=payload.name.strip(),
        category=payload.category.strip(),
        is_approved=user.is_admin,
        created_by=user.id,
    )
    db.add(skill)
    db.commit()
    db.refresh(skill)
    return SkillOut.model_validate(skill)


# --------------------------------------------------------------------------- #
# FR-10.3 admin: manage master skill list, merge duplicates
# --------------------------------------------------------------------------- #
@router.post("/admin/merge")
def merge_skills(
    payload: dict,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    source_id = payload.get("source_skill_id")
    target_id = payload.get("target_skill_id")
    if not source_id or not target_id or source_id == target_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Provide two different skills")
    source = db.get(Skill, source_id)
    target = db.get(Skill, target_id)
    if source is None or target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill not found")

    # Re-point user skills
    duplicates = db.execute(
        select(UserSkill).where(
            UserSkill.skill_id == source_id,
            UserSkill.user_id.in_(
                select(UserSkill.user_id).where(UserSkill.skill_id == target_id)
            ),
        )
    ).scalars().all()
    for dup in duplicates:
        db.delete(dup)
    for us in db.execute(
        select(UserSkill).where(UserSkill.skill_id == source_id)
    ).scalars():
        us.skill_id = target_id

    # Re-point project skills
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

    # Absorb related-skill links
    related = set(target.related_skill_ids or []) | set(source.related_skill_ids or [])
    related.discard(source_id)
    target.related_skill_ids = sorted(related)
    db.delete(source)
    db.commit()
    return {"status": "merged", "target_skill_id": target_id}

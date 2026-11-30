"""FR-2: User profile management, skills, proof of work, completeness."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, get_optional_user
from ..models import ProofLink, Skill, User, UserSkill
from ..schemas import (
    ProfileCompleteness,
    ProfileUpdate,
    ProofLinkIn,
    ProofLinkOut,
    SkillCreate,
    UserSkillIn,
    UserSkillOut,
)
from ..serializers import self_out, user_out

router = APIRouter(prefix="/api/profile", tags=["profile"])


def completeness(user: User) -> tuple[int, list[str]]:
    """FR-2.7: profile completeness indicator."""
    checks = {
        "name": bool(user.name.strip()),
        "bio": len(user.bio.strip()) >= 30,
        "college": bool(user.college.strip()),
        "year": bool(user.year.strip()),
        "at least 3 skills": len(user.skills) >= 3,
        "availability": user.availability_hours > 0,
        "interest domains": bool(user.interests),
        "proof of work": len(user.proof_links) >= 1,
    }
    done = [k for k, v in checks.items() if v]
    missing = [k for k, v in checks.items() if not v]
    return round(100 * len(done) / len(checks)), missing


@router.get("/me")
def get_my_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = self_out(user)
    percent, missing = completeness(user)
    data["completeness"] = {"percent": percent, "missing": missing}
    return data


@router.get("/export")
def export_my_data(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """NFR-11: export all personal data held about the user."""
    from ..models import Message, OwnerDecision, Rating, Swipe

    swipes = db.execute(
        select(Swipe).where(Swipe.user_id == user.id)
    ).scalars().all()
    ratings = db.execute(
        select(Rating).where((Rating.rater_id == user.id) | (Rating.ratee_id == user.id))
    ).scalars().all()
    messages = db.execute(
        select(Message).where(Message.sender_id == user.id)
    ).scalars().all()
    decisions = db.execute(
        select(OwnerDecision).where(OwnerDecision.candidate_id == user.id)
    ).scalars().all()
    return {
        "profile": self_out(user),
        "completeness": {"percent": completeness(user)[0], "missing": completeness(user)[1]},
        "swipes": [
            {"project_id": s.project_id, "direction": s.direction,
             "is_super": s.is_super, "created_at": str(s.created_at)}
            for s in swipes
        ],
        "ratings_given": [
            {"project_id": r.project_id, "ratee_id": r.ratee_id,
             "reliability": r.reliability, "communication": r.communication,
             "skill": r.skill, "created_at": str(r.created_at)}
            for r in ratings
        ],
        "messages": [
            {"chat_id": m.chat_id, "text": m.text, "created_at": str(m.created_at)}
            for m in messages
        ],
        "decisions_against": [
            {"project_id": d.project_id, "decision": d.decision,
             "created_at": str(d.created_at)}
            for d in decisions
        ],
    }


@router.patch("/me")
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    result = self_out(user)
    percent, missing = completeness(user)
    result["completeness"] = {"percent": percent, "missing": missing}
    return result


@router.get("/users/{user_id}")
def get_public_profile(
    user_id: int,
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user_out(user, viewer)


@router.get("/completeness", response_model=ProfileCompleteness)
def get_completeness(user: User = Depends(get_current_user)):
    percent, missing = completeness(user)
    return ProfileCompleteness(percent=percent, missing=missing)


# --------------------------------------------------------------------------- #
# Skills (FR-2.2 / FR-2.3)
# --------------------------------------------------------------------------- #
@router.get("/skills")
def list_my_skills(user: User = Depends(get_current_user)):
    return [UserSkillOut(id=us.id, skill_id=us.skill_id,
                         name=us.skill.name if us.skill else "",
                         category=us.skill.category if us.skill else "",
                         proficiency=us.proficiency,
                         wants_to_learn=us.wants_to_learn)
            for us in user.skills]


@router.post("/skills", response_model=UserSkillOut, status_code=status.HTTP_201_CREATED)
def add_skill(
    payload: UserSkillIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    skill = db.get(Skill, payload.skill_id)
    if skill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill not found")
    existing = db.execute(
        select(UserSkill).where(
            UserSkill.user_id == user.id, UserSkill.skill_id == payload.skill_id
        )
    ).scalar_one_or_none()
    if existing:
        existing.proficiency = payload.proficiency
        existing.wants_to_learn = payload.wants_to_learn
        db.commit()
        db.refresh(existing)
        return UserSkillOut(
            id=existing.id, skill_id=existing.skill_id, name=skill.name,
            category=skill.category, proficiency=existing.proficiency,
            wants_to_learn=existing.wants_to_learn,
        )
    us = UserSkill(
        user_id=user.id,
        skill_id=payload.skill_id,
        proficiency=payload.proficiency,
        wants_to_learn=payload.wants_to_learn,
    )
    db.add(us)
    db.commit()
    db.refresh(us)
    return UserSkillOut(
        id=us.id, skill_id=us.skill_id, name=skill.name, category=skill.category,
        proficiency=us.proficiency, wants_to_learn=us.wants_to_learn,
    )


@router.post("/skills/free-text", response_model=UserSkillOut, status_code=status.HTTP_201_CREATED)
def add_free_text_skill(
    payload: SkillCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """FR-2.3: free-text skills are recorded pending normalisation by an
    admin (FR-10.3), then merged into the master list."""
    name = payload.name.strip()
    skill = db.execute(
        select(Skill).where(Skill.name.ilike(name))
    ).scalar_one_or_none()
    if skill is None:
        skill = Skill(
            name=name,
            category=payload.category.strip(),
            is_approved=False,  # pending admin review
            created_by=user.id,
        )
        db.add(skill)
        db.flush()
        created = True
    us = db.execute(
        select(UserSkill).where(UserSkill.user_id == user.id, UserSkill.skill_id == skill.id)
    ).scalar_one_or_none()
    if us is None:
        us = UserSkill(user_id=user.id, skill_id=skill.id, proficiency="intermediate")
        db.add(us)
    db.commit()
    db.refresh(us)
    return UserSkillOut(
        id=us.id, skill_id=us.skill_id, name=skill.name, category=skill.category,
        proficiency=us.proficiency, wants_to_learn=us.wants_to_learn,
    )


@router.delete("/skills/{skill_id}")
def remove_skill(
    skill_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    us = db.execute(
        select(UserSkill).where(UserSkill.user_id == user.id, UserSkill.skill_id == skill_id)
    ).scalar_one_or_none()
    if us is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill not on profile")
    db.delete(us)
    db.commit()
    return {"status": "removed"}


# --------------------------------------------------------------------------- #
# Proof of work (FR-2.4)
# --------------------------------------------------------------------------- #
@router.get("/proof")
def list_proof(user: User = Depends(get_current_user)):
    return [ProofLinkOut.model_validate(p) for p in user.proof_links]


@router.post("/proof", response_model=ProofLinkOut, status_code=status.HTTP_201_CREATED)
def add_proof(
    payload: ProofLinkIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.type not in ("github", "portfolio", "project"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid proof type")
    if not payload.url.strip() and not payload.title.strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Provide a URL or description")
    proof = ProofLink(user_id=user.id, **payload.model_dump())
    db.add(proof)
    db.commit()
    db.refresh(proof)
    return ProofLinkOut.model_validate(proof)


@router.delete("/proof/{proof_id}")
def delete_proof(
    proof_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proof = db.get(ProofLink, proof_id)
    if proof is None or proof.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Proof link not found")
    db.delete(proof)
    db.commit()
    return {"status": "deleted"}

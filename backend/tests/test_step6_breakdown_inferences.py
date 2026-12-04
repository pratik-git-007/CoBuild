"""Step 6: breakdown exposed to the API + accept/reject of AI skill suggestions."""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.matching.adapter import candidate_profile, project_profile, skill_name_map
from app.matching.extract import (
    ExtractionResult,
    InferredSkill,
    accept_inference,
    get_inference,
    inferences_for,
    reject_inference,
    store_inferences,
)
from app.matching.reasons import breakdown_payload, public_breakdown
from app.matching.scoring import score_pair
from app.models import (
    InferenceStatus,
    Project,
    ProjectSkill,
    Skill,
    SkillInference,
    User,
    UserSkill,
)
from app.schemas import SuggestedProjectOut
from app.serializers import project_out, skill_inference_out


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        for name, category in (
            ("React", "frontend"),
            ("Figma", "design"),
            ("Python", "programming"),
        ):
            session.add(Skill(name=name, category=category))
        session.commit()
        yield session


def make_user(db: Session, email: str = "candidate@example.com", **kwargs) -> User:
    user = User(
        email=email,
        name=email.split("@")[0],
        bio=kwargs.pop("bio", "I build React dashboards and design Figma flows."),
        availability_hours=kwargs.pop("availability_hours", 8),
        interests=kwargs.pop("interests", ["Web"]),
        is_verified=True,
        **kwargs,
    )
    db.add(user)
    db.flush()
    return user


def make_project(db: Session, owner: User, skills: dict[str, str]) -> Project:
    project = Project(
        owner_id=owner.id,
        title="Web app",
        description="A React dashboard",
        pitch="React dashboard",
        domain="Web",
        hours_per_week=8,
        team_size=3,
    )
    db.add(project)
    db.flush()
    for name, priority in skills.items():
        skill = db.query(Skill).filter(Skill.name == name).one()
        db.add(
            ProjectSkill(
                project_id=project.id,
                skill_id=skill.id,
                priority=priority,
                min_proficiency="intermediate",
            )
        )
    db.flush()
    return project


def store(db: Session, entity_type: str, entity_id: int, *names: str) -> None:
    result = ExtractionResult(
        tuple(InferredSkill(name, 0.9) for name in names), "llm", "test-model"
    )
    store_inferences(db, entity_type, entity_id, result, "hash-" + str(entity_id))


def skill_id(db: Session, name: str) -> int:
    return db.query(Skill).filter(Skill.name == name).one().id


# --------------------------------------------------------------------------- #
# Breakdown payload / schema
# --------------------------------------------------------------------------- #
def test_public_breakdown_defaults_are_safe():
    assert public_breakdown(None) == {
        "weights": {},
        "matched": [],
        "partial": [],
        "related": [],
        "missing": [],
        "flags": [],
        "matched_skills": [],
        "missing_skills": [],
        "post_type": "project",
        "best_role": None,
        "role_scores": [],
    }


def test_suggested_project_schema_carries_full_breakdown(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db)
    project = make_project(db, owner, {"React": "must", "Figma": "nice"})
    db.add(UserSkill(user_id=candidate.id, skill_id=skill_id(db, "React"), proficiency="advanced"))
    db.flush()

    names = skill_name_map(db)
    target = project_profile(project, db, names)
    person = candidate_profile(candidate, db, names)
    result = score_pair(person, target, semantic_similarity=0.8)
    payload = breakdown_payload(
        result,
        {requirement.skill.name: requirement.skill_id for requirement in project.skills},
        person,
        target,
    )

    out = SuggestedProjectOut(
        project=project_out(project, db, candidate),
        score=payload["score"],
        components=payload["components"],
        reasons=payload["reasons"],
        matched_skill_ids=payload["matched_skill_ids"],
        **public_breakdown(payload),
    )

    assert out.weights["must_have"] == 0.4
    assert out.matched_skills == ["React"]
    assert out.missing_skills == ["Figma"]
    assert out.matched[0].status == "matched"
    assert out.missing[0].name == "Figma"
    assert out.matched_skill_ids == [skill_id(db, "React")]


# --------------------------------------------------------------------------- #
# Accept / reject: users
# --------------------------------------------------------------------------- #
def test_accept_user_inference_adds_skill_and_marks_accepted(db):
    user = make_user(db)
    store(db, "user", user.id, "React")
    row = inferences_for(db, "user", user.id, [InferenceStatus.SUGGESTED])[0]

    accept_inference(db, row, proficiency="advanced")
    db.commit()

    assert row.status == InferenceStatus.ACCEPTED
    stored = db.execute(
        select(UserSkill).where(
            UserSkill.user_id == user.id, UserSkill.skill_id == skill_id(db, "React")
        )
    ).scalar_one()
    assert stored.proficiency == "advanced"
    assert inferences_for(db, "user", user.id, [InferenceStatus.SUGGESTED]) == []


def test_accept_is_idempotent_and_keeps_manual_edits(db):
    user = make_user(db)
    store(db, "user", user.id, "React")
    row = inferences_for(db, "user", user.id)[0]

    # The person adds the same skill manually before reviewing the suggestion.
    db.add(
        UserSkill(
            user_id=user.id,
            skill_id=skill_id(db, "React"),
            proficiency="beginner",
        )
    )
    db.flush()

    accept_inference(db, row, proficiency="advanced")
    accept_inference(db, row, proficiency="advanced")
    db.commit()

    stored = db.execute(
        select(UserSkill).where(
            UserSkill.user_id == user.id, UserSkill.skill_id == skill_id(db, "React")
        )
    ).scalars().all()
    assert len(stored) == 1
    assert stored[0].proficiency == "beginner"  # manual edit wins
    assert row.status == InferenceStatus.ACCEPTED


def test_reject_user_inference_never_returns(db):
    user = make_user(db)
    store(db, "user", user.id, "Figma")
    row = inferences_for(db, "user", user.id)[0]

    reject_inference(db, row)
    db.commit()
    assert row.status == InferenceStatus.REJECTED
    assert db.execute(
        select(UserSkill).where(UserSkill.user_id == user.id)
    ).scalars().all() == []

    # Same extraction again must not resurrect the rejected suggestion.
    store(db, "user", user.id, "Figma")
    db.commit()
    assert inferences_for(db, "user", user.id, [InferenceStatus.SUGGESTED]) == []
    kept = db.execute(select(SkillInference).where(SkillInference.id == row.id)).scalar_one()
    assert kept.status == InferenceStatus.REJECTED


# --------------------------------------------------------------------------- #
# Accept / reject: projects
# --------------------------------------------------------------------------- #
def test_accept_project_inference_adds_requirement(db):
    owner = make_user(db, "owner@example.com")
    project = make_project(db, owner, {})
    store(db, "project", project.id, "Python")
    row = inferences_for(db, "project", project.id)[0]

    accept_inference(db, row, priority="must", min_proficiency="advanced")
    db.commit()

    requirement = db.execute(
        select(ProjectSkill).where(
            ProjectSkill.project_id == project.id,
            ProjectSkill.skill_id == skill_id(db, "Python"),
        )
    ).scalar_one()
    assert requirement.priority == "must"
    assert requirement.min_proficiency == "advanced"
    assert row.status == InferenceStatus.ACCEPTED


def test_reject_project_inference_is_kept(db):
    owner = make_user(db, "owner@example.com")
    project = make_project(db, owner, {})
    store(db, "project", project.id, "Python")
    row = inferences_for(db, "project", project.id)[0]

    reject_inference(db, row)
    db.commit()
    assert row.status == InferenceStatus.REJECTED
    store(db, "project", project.id, "Python")
    db.commit()
    assert inferences_for(db, "project", project.id, [InferenceStatus.SUGGESTED]) == []


def test_skill_inference_serializer_shape(db):
    user = make_user(db)
    store(db, "user", user.id, "React")
    row = inferences_for(db, "user", user.id)[0]
    data = skill_inference_out(row)

    assert data["name"] == "React"
    assert data["category"] == "frontend"
    assert data["status"] == InferenceStatus.SUGGESTED
    assert data["confidence"] == pytest.approx(0.9)
    assert data["source"] == "llm"
    assert data["model"] == "test-model"
    assert get_inference(db, row.id) is row

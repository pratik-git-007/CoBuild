"""Model-level tests for post types and role tables (step 1)."""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base
from app.models import (
    Compensation,
    HackathonMode,
    PostType,
    Project,
    ProjectRole,
    ProjectRoleSkill,
    Skill,
    StartupCommitment,
    StartupStage,
    User,
)


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def make_user(db: Session, email: str = "owner@example.com") -> User:
    user = User(email=email, name="Owner")
    db.add(user)
    db.flush()
    return user


def make_skill(db: Session, name: str) -> Skill:
    skill = Skill(name=name)
    db.add(skill)
    db.flush()
    return skill


def test_project_defaults_to_project_post_type(db: Session):
    owner = make_user(db)
    project = Project(owner_id=owner.id, title="Campus app")
    db.add(project)
    db.commit()
    db.refresh(project)

    assert project.post_type == PostType.PROJECT
    assert project.event_name == ""
    assert project.event_url == ""
    assert project.start_date is None
    assert project.end_date is None
    assert project.registration_deadline is None
    assert project.location == ""
    assert project.track_or_theme == ""
    assert project.max_team_size is None
    assert project.industry == ""
    assert project.commitment is None
    assert project.compensation == ""
    assert project.compensation_notes == ""
    assert project.looking_for_role == ""


def test_user_defaults_for_post_type_preferences(db: Session):
    user = make_user(db)
    db.commit()
    db.refresh(user)

    assert user.open_to == []
    assert user.startup_commitment == ""
    assert user.hackathon_experience is False


def test_post_type_enum_values_match_api_contract():
    assert PostType.ALL == ["project", "hackathon", "startup"]
    assert HackathonMode.ALL == ["online", "offline", "hybrid"]
    assert StartupStage.ALL == ["idea", "mvp", "early_traction", "revenue"]
    assert StartupCommitment.ALL == ["part_time", "full_time", "flexible"]
    assert Compensation.ALL == ["equity", "paid", "unpaid", "negotiable"]


def test_role_skills_cascade_with_project(db: Session):
    owner = make_user(db)
    skill = make_skill(db, "React")
    project = Project(owner_id=owner.id, title="Typed project", post_type=PostType.STARTUP)
    db.add(project)
    db.flush()

    role = ProjectRole(project_id=project.id, title="Frontend", commitment="part_time", slots=2)
    db.add(role)
    db.flush()
    db.add(
        ProjectRoleSkill(
            role_id=role.id,
            skill_id=skill.id,
            priority="must",
            min_proficiency="intermediate",
        )
    )
    db.commit()

    role_id = role.id
    db.delete(project)
    db.commit()

    assert db.get(ProjectRole, role_id) is None
    assert db.query(ProjectRoleSkill).count() == 0


def test_role_skill_is_unique_per_role(db: Session):
    owner = make_user(db)
    skill = make_skill(db, "Python")
    project = Project(owner_id=owner.id, title="Typed project")
    db.add(project)
    db.flush()
    role = ProjectRole(project_id=project.id, title="Backend")
    db.add(role)
    db.flush()
    db.add(ProjectRoleSkill(role_id=role.id, skill_id=skill.id))
    db.commit()

    db.add(ProjectRoleSkill(role_id=role.id, skill_id=skill.id))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

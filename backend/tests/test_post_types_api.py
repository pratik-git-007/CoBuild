"""API/schema tests for post types and role payloads (step 2)."""
from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Project, Skill, User
from app.routers.profiles import update_profile
from app.routers.projects import create_project, list_projects, update_project
from app.schemas import (
    ProfileUpdate,
    ProjectIn,
    ProjectRoleIn,
    ProjectSkillIn,
    ProjectUpdate,
)
from app.serializers import project_out


@pytest.fixture(autouse=True)
def legacy_engine(monkeypatch):
    # The project router queues background recomputes under the AI engine.
    # These are API tests, so keep scoring out of the way.
    monkeypatch.setenv("MATCHING_ENGINE", "legacy")


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture()
def user(db):
    owner = User(email="owner@example.com", name="Owner", is_verified=True)
    db.add(owner)
    db.commit()
    db.refresh(owner)
    return owner


def make_skill(db: Session, name: str) -> Skill:
    skill = Skill(name=name)
    db.add(skill)
    db.commit()
    db.refresh(skill)
    return skill


def skill_in(skill: Skill, priority: str = "must", level: str = "intermediate"):
    return ProjectSkillIn(
        skill_id=skill.id, priority=priority, min_proficiency=level
    )


def test_create_hackathon_with_roles(db, user):
    python = make_skill(db, "Python")
    design = make_skill(db, "UI/UX Design")
    payload = ProjectIn(
        title="HackCampus 2026",
        description="Build something useful in 36 hours.",
        pitch="Campus hackathon team",
        domain="AI",
        post_type="hackathon",
        event_name="HackCampus 2026",
        event_url="https://example.com/hackcampus",
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 2),
        registration_deadline=date(2026, 2, 25),
        mode="hybrid",
        location="Pune",
        track_or_theme="AI for campus",
        max_team_size=4,
        team_size=3,
        skills=[skill_in(python)],
        roles=[
            ProjectRoleIn(
                title="ML engineer",
                commitment="flexible",
                slots=2,
                skills=[skill_in(python)],
            ),
            ProjectRoleIn(
                title="Designer",
                commitment="flexible",
                slots=1,
                skills=[skill_in(design, "nice", "beginner")],
            ),
        ],
    )

    out = create_project(payload, user, db)

    assert out["post_type"] == "hackathon"
    assert out["event_name"] == "HackCampus 2026"
    assert out["start_date"] == date(2026, 3, 1)
    assert out["registration_deadline"] == date(2026, 2, 25)
    assert out["mode"] == "hybrid"
    assert [role["title"] for role in out["roles"]] == ["ML engineer", "Designer"]
    assert out["roles"][0]["slots"] == 2
    assert out["roles"][0]["skills"][0]["name"] == "Python"
    # The flat legacy list is the union of role skills.
    assert {s["name"] for s in out["skills"]} == {"Python", "UI/UX Design"}
    assert out["safety_flags"] == []


def test_create_startup_with_compensation(db, user):
    python = make_skill(db, "Python")
    payload = ProjectIn(
        title="FinTrack",
        post_type="startup",
        stage="mvp",
        industry="Fintech",
        mode="remote",
        commitment="part_time",
        compensation="equity",
        compensation_notes="2% equity vesting over one year.",
        looking_for_role="Backend developer",
        team_size=2,
        skills=[skill_in(python)],
        roles=[
            ProjectRoleIn(
                title="Backend developer",
                commitment="part_time",
                slots=1,
                skills=[skill_in(python, "must", "advanced")],
            )
        ],
    )

    out = create_project(payload, user, db)

    assert out["post_type"] == "startup"
    assert out["stage"] == "mvp"
    assert out["compensation"] == "equity"
    assert out["commitment"] == "part_time"
    assert out["roles"][0]["commitment"] == "part_time"
    assert out["safety_flags"] == []


def test_startup_without_compensation_is_allowed_but_flagged(db, user):
    python = make_skill(db, "Python")
    out = create_project(
        ProjectIn(
            title="No pay startup",
            post_type="startup",
            stage="idea",
            mode="remote",
            skills=[skill_in(python)],
        ),
        user,
        db,
    )

    assert out["post_type"] == "startup"
    assert out["compensation"] == ""
    assert out["safety_flags"] == ["missing_compensation"]

    with pytest.raises(ValidationError):
        ProjectIn(
            title="Bad compensation",
            post_type="startup",
            stage="idea",
            mode="remote",
            compensation="crypto",
            skills=[skill_in(python)],
        )


def test_hackathon_date_and_team_validation(db, user):
    python = make_skill(db, "Python")
    base = dict(
        title="Bad hackathon",
        post_type="hackathon",
        event_name="Bad",
        start_date=date(2026, 3, 2),
        end_date=date(2026, 3, 1),
        mode="online",
        skills=[skill_in(python)],
    )
    with pytest.raises(ValidationError):
        ProjectIn(**base)

    with pytest.raises(ValidationError):
        ProjectIn(
            **{
                **base,
                "end_date": date(2026, 3, 3),
                "registration_deadline": date(2026, 3, 2),
            }
        )

    with pytest.raises(ValidationError):
        ProjectIn(
            **{
                **base,
                "end_date": date(2026, 3, 3),
                "max_team_size": 2,
                "team_size": 3,
            }
        )


def test_project_type_still_rejects_startup_stage(db, user):
    python = make_skill(db, "Python")
    with pytest.raises(ValidationError):
        ProjectIn(title="Plain project", stage="mvp", skills=[skill_in(python)])


def test_legacy_flat_payload_gets_a_default_role(db, user):
    python = make_skill(db, "Python")
    out = create_project(
        ProjectIn(title="Legacy project", team_size=3, skills=[skill_in(python)]),
        user,
        db,
    )

    assert out["post_type"] == "project"
    assert len(out["roles"]) == 1
    assert out["roles"][0]["title"] == "Teammate"
    assert out["roles"][0]["slots"] == 2  # team_size 3 includes the owner
    assert out["roles"][0]["skills"][0]["name"] == "Python"


def test_update_replaces_roles_and_derives_flat_skills(db, user):
    python = make_skill(db, "Python")
    design = make_skill(db, "UI/UX Design")
    created = create_project(
        ProjectIn(
            title="Role project",
            skills=[skill_in(python)],
            roles=[
                ProjectRoleIn(title="Backend", slots=1, skills=[skill_in(python)])
            ],
        ),
        user,
        db,
    )

    out = update_project(
        created["id"],
        ProjectUpdate(
            roles=[
                ProjectRoleIn(
                    title="Designer",
                    slots=2,
                    skills=[skill_in(design, "nice", "beginner")],
                )
            ]
        ),
        user,
        db,
    )

    assert [role["title"] for role in out["roles"]] == ["Designer"]
    assert out["roles"][0]["slots"] == 2
    assert [s["name"] for s in out["skills"]] == ["UI/UX Design"]
    assert out["skills"][0]["priority"] == "nice"


def test_list_projects_filters_by_post_type(db, user):
    python = make_skill(db, "Python")
    create_project(
        ProjectIn(title="Plain project", skills=[skill_in(python)]), user, db
    )
    create_project(
        ProjectIn(
            title="Hack",
            post_type="hackathon",
            event_name="Hack",
            start_date=date(2026, 4, 1),
            end_date=date(2026, 4, 2),
            mode="online",
            skills=[skill_in(python)],
        ),
        user,
        db,
    )

    rows = list_projects(
        mine=True, status_filter=None, post_type="hackathon", db=db, user=user
    )
    assert [row["title"] for row in rows] == ["Hack"]


def test_profile_preferences_round_trip(db, user):
    out = update_profile(
        ProfileUpdate(
            open_to=["startup", "hackathon"],
            startup_commitment="part_time",
            hackathon_experience=True,
        ),
        user,
        db,
    )

    assert out["open_to"] == ["startup", "hackathon"]
    assert out["startup_commitment"] == "part_time"
    assert out["hackathon_experience"] is True


def test_invalid_open_to_is_rejected():
    with pytest.raises(ValidationError):
        ProfileUpdate(open_to=["internship"])


def test_startup_without_compensation_is_flagged(db, user):
    project = Project(
        owner_id=user.id,
        title="Legacy startup",
        post_type="startup",
        stage="idea",
        compensation="",
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    out = project_out(project, db, user)
    assert out["safety_flags"] == ["missing_compensation"]
    # NFR-10: no contact details in a project payload.
    assert "email" not in out
    assert "owner_email" not in out

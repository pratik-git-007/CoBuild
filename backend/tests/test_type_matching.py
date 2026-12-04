"""Step 5: type-aware components, per-role scoring and type filtering."""
from __future__ import annotations

import datetime as dt
import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.matching.adapter import candidate_profile, project_profile, skill_name_map
from app.matching.config import DEFAULT_WEIGHTS
from app.matching.feed import _matches_filters
from app.matching.reasons import breakdown_payload, build_reasons, public_breakdown
from app.matching.scoring import (
    CandidateProfile,
    CandidateSkill,
    ProjectProfile,
    RequiredSkill,
    RoleProfile,
    score_pair,
)
from app.matching.type_config import (
    HACKATHON_CONFIG,
    PROJECT_CONFIG,
    STARTUP_CONFIG,
    component_labels,
    extra_components,
    hackathon_timeline_fit,
    score_typed_pair,
    startup_commitment_fit,
    startup_compensation_fit,
    startup_industry_fit,
    team_openness_fit,
    type_config,
    weights_for,
)
from app.models import (
    PostType,
    Project,
    ProjectRole,
    ProjectRoleSkill,
    ProjectSkill,
    Skill,
    User,
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def cand(name: str, level: str = "advanced", category: str = "", **kwargs) -> CandidateSkill:
    return CandidateSkill(
        name=name, category=category, proficiency=level, **kwargs
    )


def req(
    name: str,
    priority: str = "must",
    level: str = "intermediate",
    category: str = "",
) -> RequiredSkill:
    return RequiredSkill(
        name=name, category=category, priority=priority, min_proficiency=level
    )


def candidate(*skills: CandidateSkill, **kwargs) -> CandidateProfile:
    return CandidateProfile(skills=tuple(skills), evidence=10, **kwargs)


def role(title: str, skills: tuple[RequiredSkill, ...], **kwargs) -> RoleProfile:
    return RoleProfile(title=title, skills=skills, **kwargs)


def project(
    *skills: RequiredSkill,
    post_type: str = PostType.PROJECT,
    **kwargs,
) -> ProjectProfile:
    return ProjectProfile(
        skills=tuple(skills),
        text="React dashboard build Figma design",
        post_type=post_type,
        **kwargs,
    )


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
        session.rollback()


# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #
def test_type_weights_are_normalised_and_project_is_unchanged():
    for config in (PROJECT_CONFIG, HACKATHON_CONFIG, STARTUP_CONFIG):
        assert config.total_weight == pytest.approx(1.0)
        assert sum(config.base_weights.as_dict().values()) == pytest.approx(1.0)

    assert PROJECT_CONFIG.base_weights == DEFAULT_WEIGHTS
    assert weights_for(PostType.PROJECT) == DEFAULT_WEIGHTS
    assert type_config(None) is PROJECT_CONFIG
    assert type_config("unknown") is PROJECT_CONFIG


def test_component_labels_are_exposed_for_the_ui():
    assert set(component_labels(PostType.HACKATHON)) == {
        "timeline_fit",
        "team_fit",
        "experience_fit",
    }
    assert set(component_labels(PostType.STARTUP)) == {
        "commitment_fit",
        "compensation_fit",
        "industry_fit",
    }
    assert component_labels(PostType.PROJECT) == {}


def test_extra_components_only_exist_for_new_types():
    person = candidate(cand("React"))
    assert extra_components(person, project()) == {}
    assert set(extra_components(person, project(post_type=PostType.HACKATHON))) == {
        "timeline_fit",
        "team_fit",
        "experience_fit",
    }
    assert set(extra_components(person, project(post_type=PostType.STARTUP))) == {
        "commitment_fit",
        "compensation_fit",
        "industry_fit",
    }


# --------------------------------------------------------------------------- #
# Hackathon components
# --------------------------------------------------------------------------- #
def test_hackathon_timeline_fit():
    today = dt.date(2026, 3, 1)
    short = project(
        post_type=PostType.HACKATHON,
        start_date=dt.date(2026, 3, 7),
        end_date=dt.date(2026, 3, 8),
    )
    assert hackathon_timeline_fit(candidate(), short, today=today) == 1.0

    expired = project(
        post_type=PostType.HACKATHON,
        start_date=dt.date(2026, 2, 1),
        end_date=dt.date(2026, 2, 2),
    )
    assert hackathon_timeline_fit(candidate(), expired, today=today) == 0.0

    long_event = project(
        post_type=PostType.HACKATHON,
        start_date=dt.date(2026, 3, 5),
        end_date=dt.date(2026, 3, 26),
    )
    person = candidate(availability_timeline="1-2 weeks")
    assert hackathon_timeline_fit(person, long_event, today=today) == pytest.approx(
        2 / 4
    )

    undated = project(post_type=PostType.HACKATHON)
    assert hackathon_timeline_fit(candidate(), undated, today=today) == 0.6


def test_team_openness_and_hackathon_experience():
    event = project(
        post_type=PostType.HACKATHON,
        team_size=3,
        roles=(role("Frontend", (req("React"),), slots=1),),
    )
    assert team_openness_fit(event, event.roles[0]) == pytest.approx(0.733)

    full = project(
        post_type=PostType.HACKATHON,
        team_size=2,
        roles=(role("Frontend", (req("React"),), slots=0),),
    )
    assert team_openness_fit(full, full.roles[0]) == 0.3

    experienced = candidate(cand("React"), hackathon_experience=True)
    newcomer = candidate(cand("React"), hackathon_experience=False)
    assert extra_components(experienced, event)["experience_fit"] == 1.0
    assert extra_components(newcomer, event)["experience_fit"] == 0.6


# --------------------------------------------------------------------------- #
# Startup components
# --------------------------------------------------------------------------- #
def test_startup_commitment_fit():
    startup = project(post_type=PostType.STARTUP, commitment="part_time")
    assert startup_commitment_fit(
        candidate(startup_commitment="part_time"), startup
    ) == 1.0
    assert startup_commitment_fit(
        candidate(startup_commitment="flexible"), startup
    ) == 0.75
    assert startup_commitment_fit(
        candidate(startup_commitment="full_time"), startup
    ) == 0.35
    assert startup_commitment_fit(candidate(), startup) == 0.6

    flexible = project(post_type=PostType.STARTUP, commitment="flexible")
    assert startup_commitment_fit(
        candidate(startup_commitment="part_time"), flexible
    ) == 0.85

    # Role-level commitment wins over the project default.
    role_level = role("Engineer", (req("React"),), commitment="full_time")
    assert startup_commitment_fit(
        candidate(startup_commitment="part_time"), startup, role_level
    ) == 0.35


def test_startup_compensation_fit():
    assert startup_compensation_fit(project(post_type=PostType.STARTUP, compensation="paid")) == 1.0
    assert startup_compensation_fit(project(post_type=PostType.STARTUP, compensation="equity")) == 0.9
    assert startup_compensation_fit(project(post_type=PostType.STARTUP, compensation="negotiable")) == 0.85
    assert startup_compensation_fit(project(post_type=PostType.STARTUP, compensation="unpaid")) == 0.45
    assert startup_compensation_fit(project(post_type=PostType.STARTUP, compensation="")) == 0.0


def test_startup_industry_fit():
    startup = project(post_type=PostType.STARTUP, industry="AI")
    assert startup_industry_fit(candidate(interests=("AI",)), startup) == 1.0
    assert startup_industry_fit(candidate(interests=("ML",)), startup) == 0.7
    assert startup_industry_fit(
        candidate(cand("Python", category="AI")), startup
    ) == 0.4
    assert startup_industry_fit(candidate(interests=("Design",)), startup) == 0.2
    assert startup_industry_fit(candidate(), project(post_type=PostType.STARTUP)) == 0.6


# --------------------------------------------------------------------------- #
# Role scoring
# --------------------------------------------------------------------------- #
def test_project_type_keeps_original_score_and_attaches_best_role():
    person = candidate(cand("React"))
    requirements = (req("React"),)
    single = project(
        *requirements,
        roles=(role("Frontend", requirements),),
    )
    typed = score_typed_pair(person, single)
    base = score_pair(person, single)

    assert typed.score == base.score
    assert typed.components == base.components
    assert typed.best_role is not None
    assert typed.best_role.title == "Frontend"
    assert typed.best_role.score == pytest.approx(base.score)


def test_hackathon_scores_each_role_and_picks_the_best():
    person = candidate(
        cand("React", "advanced", "frontend"),
        cand("Figma", "beginner", "design"),
        hackathon_experience=True,
    )
    hackathon = project(
        post_type=PostType.HACKATHON,
        start_date=dt.date.today() + dt.timedelta(days=10),
        end_date=dt.date.today() + dt.timedelta(days=12),
        registration_deadline=dt.date.today() + dt.timedelta(days=7),
        team_size=4,
        roles=(
            role("Frontend dev", (req("React", level="intermediate"),), slots=2),
            role("Designer", (req("Figma", level="advanced"),), slots=1),
        ),
    )

    result = score_typed_pair(person, hackathon)

    assert result.post_type == PostType.HACKATHON
    assert result.best_role is not None
    assert result.best_role.title == "Frontend dev"
    assert result.score == result.best_role.score
    assert len(result.role_scores) == 2
    assert result.role_scores[0].score > result.role_scores[1].score
    assert {"timeline_fit", "team_fit", "experience_fit"} <= set(result.components)
    assert {"timeline_fit", "team_fit", "experience_fit"} <= set(result.weights)
    assert sum(result.weights.values()) == pytest.approx(1.0)
    assert result.matched_skills == ["React"]


def test_startup_scores_best_role_and_flags_missing_compensation():
    person = candidate(cand("React", "advanced", "frontend"), startup_commitment="part_time")
    startup = project(
        post_type=PostType.STARTUP,
        stage="mvp",
        industry="AI",
        commitment="part_time",
        compensation="",
        team_size=2,
        roles=(role("Frontend", (req("React"),), slots=1, commitment="part_time"),),
    )

    result = score_typed_pair(person, startup)

    assert result.post_type == PostType.STARTUP
    assert result.best_role is not None and result.best_role.title == "Frontend"
    assert "missing_compensation" in result.flags
    assert result.components["compensation_fit"] == 0.0
    assert "commitment_fit" in result.components
    assert {"commitment_fit", "compensation_fit", "industry_fit"} <= set(result.weights)
    assert sum(result.weights.values()) == pytest.approx(1.0)
    reasons = build_reasons(result, person, startup)
    assert "Compensation is not specified — ask before committing" in reasons


def test_startup_with_compensation_has_no_safety_flag():
    person = candidate(cand("React"))
    startup = project(
        post_type=PostType.STARTUP,
        compensation="equity",
        commitment="flexible",
        roles=(role("Engineer", (req("React"),)),),
    )
    result = score_typed_pair(person, startup)
    reasons = build_reasons(result, person, startup)

    assert "missing_compensation" not in result.flags
    assert any(reason.startswith("Compensation: equity") for reason in reasons)


# --------------------------------------------------------------------------- #
# Reasons / payload / filtering
# --------------------------------------------------------------------------- #
def test_hackathon_reasons_include_dates_and_experience():
    person = candidate(cand("React"), hackathon_experience=True)
    hackathon = project(
        post_type=PostType.HACKATHON,
        start_date=dt.date.today() + dt.timedelta(days=10),
        end_date=dt.date.today() + dt.timedelta(days=11),
        registration_deadline=dt.date.today() + dt.timedelta(days=2),
        roles=(role("Frontend", (req("React"),), slots=2),),
    )
    result = score_typed_pair(person, hackathon)
    reasons = build_reasons(result, person, hackathon)

    assert "Registration closes in 2 days" in reasons
    assert "You have hackathon experience" in reasons
    assert any(reason.startswith("Best fit: Frontend") for reason in reasons)
    assert len(reasons) <= 6


def test_breakdown_payload_is_json_safe_and_includes_role_fields():
    person = candidate(cand("React"))
    hackathon = project(
        post_type=PostType.HACKATHON,
        start_date=dt.date.today() + dt.timedelta(days=10),
        end_date=dt.date.today() + dt.timedelta(days=11),
        roles=(role("Frontend", (req("React"),), slots=2),),
    )
    result = score_typed_pair(person, hackathon)
    payload = breakdown_payload(
        result,
        {"React": 1},
        person,
        hackathon,
    )

    assert payload["post_type"] == PostType.HACKATHON
    assert payload["best_role"]["title"] == "Frontend"
    assert len(payload["role_scores"]) == 1
    assert payload["reasons"]
    json.dumps(payload)

    public = public_breakdown(payload)
    assert public["best_role"]["title"] == "Frontend"
    assert public["post_type"] == PostType.HACKATHON


def test_type_filter_matches_only_the_requested_post_type():
    startup = ProjectProfile(post_type=PostType.STARTUP)
    hackathon = ProjectProfile(post_type=PostType.HACKATHON)
    legacy = ProjectProfile(post_type="")

    assert _matches_filters(startup, post_type="startup")
    assert not _matches_filters(startup, post_type="hackathon")
    assert _matches_filters(hackathon, post_type="hackathon")
    assert _matches_filters(legacy, post_type="project")
    assert not _matches_filters(legacy, post_type="startup")

    # Existing filters still work alongside the type filter.
    assert _matches_filters(
        ProjectProfile(post_type=PostType.HACKATHON, mode="online", hours_per_week=6),
        max_hours=8,
        mode="online",
        post_type="hackathon",
    )


def test_expired_hackathons_are_hidden_from_discover():
    from app.matching.feed import is_expired_hackathon

    today = dt.date.today()
    expired = ProjectProfile(
        post_type=PostType.HACKATHON,
        end_date=today - dt.timedelta(days=1),
    )
    live = ProjectProfile(
        post_type=PostType.HACKATHON,
        end_date=today + dt.timedelta(days=2),
    )

    assert is_expired_hackathon(expired)
    assert not _matches_filters(expired)
    assert not is_expired_hackathon(live)
    assert _matches_filters(live)
    # A past date on an ordinary project is just a normal deadline.
    assert not is_expired_hackathon(
        ProjectProfile(post_type=PostType.PROJECT, end_date=today - dt.timedelta(days=1))
    )


# --------------------------------------------------------------------------- #
# Adapter wiring
# --------------------------------------------------------------------------- #
def test_adapter_populates_roles_and_type_preferences(db):
    owner = User(email="owner-type@example.com", name="Owner")
    candidate_user = User(
        email="candidate-type@example.com",
        name="Candidate",
        open_to=["hackathon", "startup"],
        startup_commitment="part_time",
        hackathon_experience=True,
    )
    skill = Skill(name="React", category="frontend")
    db.add_all([owner, candidate_user, skill])
    db.flush()

    post = Project(
        owner_id=owner.id,
        title="AI Hack",
        post_type=PostType.HACKATHON,
        event_name="AI Hack",
        start_date=dt.date.today() + dt.timedelta(days=5),
        end_date=dt.date.today() + dt.timedelta(days=7),
        registration_deadline=dt.date.today() + dt.timedelta(days=2),
        mode="hybrid",
        team_size=3,
        max_team_size=6,
    )
    db.add(post)
    db.flush()
    db.add(
        ProjectSkill(
            project_id=post.id,
            skill_id=skill.id,
            priority="must",
            min_proficiency="intermediate",
        )
    )
    project_role = ProjectRole(
        project_id=post.id, title="Frontend dev", slots=2, commitment="part_time"
    )
    db.add(project_role)
    db.flush()
    db.add(
        ProjectRoleSkill(
            role_id=project_role.id,
            skill_id=skill.id,
            priority="must",
            min_proficiency="intermediate",
        )
    )
    db.flush()

    names = skill_name_map(db)
    target = project_profile(post, db, names)
    person = candidate_profile(candidate_user, db, names)

    assert target.post_type == PostType.HACKATHON
    assert target.roles[0].title == "Frontend dev"
    assert target.roles[0].skills[0].name == "React"
    assert target.start_date == post.start_date
    assert target.max_team_size == 6
    assert person.open_to == ("hackathon", "startup")
    assert person.startup_commitment == "part_time"
    assert person.hackathon_experience is True

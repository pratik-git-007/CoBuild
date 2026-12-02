"""End-to-end retrieval tests: SQLite vector store + deterministic scorer."""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.matching.embedder import reset_embedder
from app.matching.retrieval import (
    eligible_project_ids,
    embedding_status,
    rank_projects,
    rank_users,
    retrieve_project_ids,
    score_ids,
    sync_all_embeddings,
)
from app.models import (
    Match,
    MatchStatus,
    Project,
    Skill,
    User,
    UserSkill,
    UserStatus,
)


@pytest.fixture(autouse=True)
def hash_backend(monkeypatch):
    monkeypatch.setenv("MATCHING_EMBEDDING_BACKEND", "hash")
    reset_embedder()
    yield
    reset_embedder()


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
        session.rollback()


def make_skill(db: Session, name: str, category: str = "") -> Skill:
    existing = db.query(Skill).filter(Skill.name == name).one_or_none()
    if existing is not None:
        return existing
    skill = Skill(name=name, category=category)
    db.add(skill)
    db.flush()
    return skill


def make_user(
    db: Session,
    email: str,
    skills: dict[str, str] | None = None,
    *,
    interests: tuple[str, ...] = (),
    hours: int = 8,
    timeline: str = "1-3 months",
    bio: str = "",
    status: str = UserStatus.ACTIVE,
) -> User:
    user = User(
        email=email,
        name=email.split("@")[0],
        bio=bio,
        availability_hours=hours,
        availability_timeline=timeline,
        interests=list(interests),
        status=status,
    )
    db.add(user)
    db.flush()
    for name, proficiency in (skills or {}).items():
        db.add(
            UserSkill(
                user_id=user.id,
                skill_id=make_skill(db, name).id,
                proficiency=proficiency,
            )
        )
    db.flush()
    return user


def make_project(
    db: Session,
    owner: User,
    title: str,
    must: dict[str, str] | None = None,
    nice: dict[str, str] | None = None,
    *,
    domain: str = "web",
    hours: int = 8,
    status: str = "open",
    team_size: int = 3,
    description: str = "",
) -> Project:
    from app.models import ProjectSkill

    project = Project(
        owner_id=owner.id,
        title=title,
        description=description or title,
        pitch=title,
        domain=domain,
        hours_per_week=hours,
        status=status,
        team_size=team_size,
    )
    db.add(project)
    db.flush()
    for name, level in (must or {}).items():
        db.add(
            ProjectSkill(
                project_id=project.id,
                skill_id=make_skill(db, name).id,
                priority="must",
                min_proficiency=level,
            )
        )
    for name, level in (nice or {}).items():
        db.add(
            ProjectSkill(
                project_id=project.id,
                skill_id=make_skill(db, name).id,
                priority="nice",
                min_proficiency=level,
            )
        )
    db.flush()
    return project


def fill_team(db: Session, project: Project, users: list[User]) -> None:
    for user in users:
        db.add(Match(project_id=project.id, candidate_id=user.id, status=MatchStatus.TEAMMATE))
    db.flush()


# --------------------------------------------------------------------------- #
# Retrieval + ranking
# --------------------------------------------------------------------------- #
def test_rank_projects_puts_the_best_skill_match_first(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(
        db,
        "candidate@example.com",
        {"React": "advanced", "TypeScript": "advanced", "REST APIs": "intermediate"},
        interests=("web",),
    )
    good = make_project(
        db, owner, "React dashboard", {"React": "intermediate", "TypeScript": "intermediate"}
    )
    bad = make_project(
        db, owner, "Rust firmware", {"Rust": "advanced", "Embedded C": "advanced"}, domain="systems"
    )
    db.commit()

    ranked = rank_projects(db, candidate, limit=5)
    assert [item.project.id for item in ranked][0] == good.id
    assert ranked[0].score.score > ranked[-1].score.score
    assert set(ranked[0].score.matched_skills) == {"React", "TypeScript"}
    assert bad.id in {item.project.id for item in ranked}


def test_own_completed_full_and_swiped_projects_are_excluded(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    own = make_project(db, candidate, "My own project", {"React": "beginner"})
    open_project = make_project(db, owner, "Open React", {"React": "beginner"})
    closed = make_project(db, owner, "Closed", {"React": "beginner"}, status="closed")
    completed = make_project(db, owner, "Done", {"React": "beginner"}, status="completed")
    full = make_project(db, owner, "Full", {"React": "beginner"}, team_size=1)
    fill_team(db, full, [make_user(db, "teammate@example.com")])
    swiped = make_project(db, owner, "Already swiped", {"React": "beginner"})
    from app.models import Swipe

    db.add(Swipe(user_id=candidate.id, project_id=swiped.id, direction="left"))
    db.commit()

    ids = set(eligible_project_ids(db, candidate.id))
    assert open_project.id in ids
    for excluded in (own.id, closed.id, completed.id, full.id, swiped.id):
        assert excluded not in ids

    assert swiped.id in set(eligible_project_ids(db, candidate.id, include_swiped=True))
    db.commit()


def test_retrieval_honours_the_pool_size(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    for index in range(60):
        make_project(db, owner, f"React project {index}", {"React": "beginner"})
    db.commit()

    assert len(retrieve_project_ids(db, candidate, pool=50)) == 50
    assert len(retrieve_project_ids(db, candidate, pool=7)) == 7
    assert len(rank_projects(db, candidate, pool=5, limit=50)) == 5


def test_missing_embeddings_are_created_lazily(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    make_project(db, owner, "React app", {"React": "beginner"})
    db.commit()

    status = embedding_status(db)
    assert status["user"]["stored"] == 0
    rank_projects(db, candidate, limit=1)
    assert embedding_status(db)["project"]["stored"] == 1


def test_semantic_similarity_comes_from_the_embedding(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(
        db,
        "candidate@example.com",
        {"React": "advanced"},
        bio="I build React dashboards for student clubs.",
    )
    make_project(
        db,
        owner,
        "Campus dashboard",
        {"React": "beginner"},
        description="React dashboard for student clubs.",
    )
    db.commit()

    ranked = rank_projects(db, candidate, limit=1)
    assert ranked[0].score.semantic_similarity > 0.0
    assert ranked[0].score.components["semantic"] == pytest.approx(
        ranked[0].score.semantic_similarity
    )


def test_rank_users_returns_best_candidate_and_skips_owner_and_suspended(db):
    owner = make_user(db, "owner@example.com", {"React": "advanced"})
    strong = make_user(db, "strong@example.com", {"React": "advanced", "TypeScript": "advanced"})
    weak = make_user(db, "weak@example.com", {"Figma": "beginner"}, interests=("design",))
    suspended = make_user(
        db, "suspended@example.com", {"React": "advanced"}, status=UserStatus.SUSPENDED
    )
    project = make_project(
        db, owner, "React frontend", {"React": "intermediate", "TypeScript": "intermediate"}
    )
    db.commit()

    ranked = rank_users(db, project, limit=5)
    ids = [item.user.id for item in ranked]
    assert ids[0] == strong.id
    assert ids == [strong.id, weak.id]
    assert owner.id not in ids and suspended.id not in ids


def test_excluded_candidates_are_skipped(db):
    owner = make_user(db, "owner@example.com")
    seen = make_user(db, "seen@example.com", {"React": "advanced"})
    fresh = make_user(db, "fresh@example.com", {"React": "intermediate"})
    project = make_project(db, owner, "React", {"React": "beginner"})
    db.commit()

    ranked = rank_users(db, project, exclude_user_ids=[seen.id])
    assert [item.user.id for item in ranked] == [fresh.id]


# --------------------------------------------------------------------------- #
# One pair + sync
# --------------------------------------------------------------------------- #
def test_score_ids_matches_the_ranking_and_returns_a_breakdown(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    project = make_project(
        db, owner, "React app", {"React": "intermediate", "TypeScript": "intermediate"}
    )
    db.commit()

    ranked = rank_projects(db, candidate, limit=1)[0].score
    pair = score_ids(db, candidate.id, project.id)
    assert pair is not None
    assert pair.as_dict() == ranked.as_dict()
    assert pair.missing_skills == ["TypeScript"]
    assert pair.must_have_coverage == pytest.approx(0.5)
    assert score_ids(db, 999, project.id) is None


def test_sync_all_embeddings_is_idempotent(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    make_project(db, owner, "React", {"React": "beginner"})
    db.commit()

    assert sync_all_embeddings(db) == {"users": 2, "projects": 1}
    assert sync_all_embeddings(db) == {"users": 0, "projects": 0}
    assert embedding_status(db)["user"]["stored"] == 2
    assert embedding_status(db)["project"]["stored"] == 1

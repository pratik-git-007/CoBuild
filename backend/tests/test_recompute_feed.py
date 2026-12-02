"""Background recompute + stored-score feed (step 4)."""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base
from app.matching import recompute
from app.matching.embedder import reset_embedder
from app.matching.feed import (
    candidate_items,
    candidate_suggestions,
    pair_item,
    project_feed,
)
from app.matching.recompute import RecomputeWorker, recompute_project, recompute_user
from app.matching.store import fresh_rows_for_project, fresh_rows_for_user
from app.models import (
    MatchScoreRow,
    Project,
    ProjectSkill,
    Skill,
    Swipe,
    User,
    UserSkill,
)


@pytest.fixture(autouse=True)
def hash_backend(monkeypatch):
    monkeypatch.setenv("MATCHING_EMBEDDING_BACKEND", "hash")
    monkeypatch.setenv("MATCHING_ENGINE", "ai")
    reset_embedder()
    yield
    reset_embedder()


@pytest.fixture()
def engine():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    yield engine


@pytest.fixture()
def db(engine):
    with Session(engine) as session:
        yield session


def make_skill(db: Session, name: str, category: str = "") -> Skill:
    existing = db.query(Skill).filter(Skill.name == name).one_or_none()
    if existing:
        return existing
    skill = Skill(name=name, category=category)
    db.add(skill)
    db.flush()
    return skill


def make_user(db, email, skills=None, *, hours=8, interests=(), bio="", verified=True):
    user = User(
        email=email,
        name=email.split("@")[0],
        bio=bio,
        availability_hours=hours,
        availability_timeline="1-3 months",
        interests=list(interests),
        is_verified=verified,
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


def make_project(db, owner, title, must=None, nice=None, *, domain="web", hours=8, team_size=3):
    project = Project(
        owner_id=owner.id,
        title=title,
        description=title,
        pitch=title,
        domain=domain,
        hours_per_week=hours,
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


# --------------------------------------------------------------------------- #
# Recompute
# --------------------------------------------------------------------------- #
def test_recompute_user_stores_top_projects(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced", "TypeScript": "advanced"})
    good = make_project(db, owner, "React app", {"React": "intermediate"})
    bad = make_project(db, owner, "Rust firmware", {"Rust": "advanced"}, domain="systems")
    db.commit()

    stored = recompute_user(db, candidate.id)
    assert stored == 2

    rows = fresh_rows_for_user(db, candidate.id)
    assert [row.project_id for row in rows][0] == good.id
    assert {row.project_id for row in rows} == {good.id, bad.id}
    top = rows[0]
    assert top.breakdown_json["reasons"]
    assert top.breakdown_json["matched_skills"] == ["React"]


def test_recompute_project_stores_candidates_but_not_owner(db):
    owner = make_user(db, "owner@example.com", {"React": "advanced"})
    strong = make_user(db, "strong@example.com", {"React": "advanced", "TypeScript": "advanced"})
    weak = make_user(db, "weak@example.com", {"Figma": "beginner"})
    project = make_project(db, owner, "React app", {"React": "intermediate"})
    db.commit()

    recompute_project(db, project.id)
    rows = fresh_rows_for_project(db, project.id)
    assert [row.user_id for row in rows][0] == strong.id
    assert owner.id not in {row.user_id for row in rows}
    assert weak.id in {row.user_id for row in rows}


def test_worker_coalesces_and_processes_jobs(engine):
    SessionFactory = sessionmaker(bind=engine)
    with SessionFactory() as setup:
        owner = make_user(setup, "owner@example.com")
        candidate = make_user(setup, "candidate@example.com", {"React": "advanced"})
        project = make_project(setup, owner, "React", {"React": "beginner"})
        setup.commit()
        candidate_id, project_id = candidate.id, project.id

    worker = RecomputeWorker(session_factory=SessionFactory)
    assert worker.enqueue("user", candidate_id) is True
    assert worker.enqueue("user", candidate_id) is False  # coalesced
    assert worker.handle_once(timeout=0) is True
    assert worker.pending == set()

    with SessionFactory() as check:
        assert fresh_rows_for_user(check, candidate_id)

    assert worker.enqueue("project", project_id) is True
    worker.handle_once(timeout=0)
    with SessionFactory() as check:
        assert fresh_rows_for_project(check, project_id)


def test_sweep_queues_stale_entities(db, monkeypatch):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    project = make_project(db, owner, "React", {"React": "beginner"})
    db.commit()

    queued: list[tuple[str, int]] = []
    monkeypatch.setattr(recompute, "enqueue_user", lambda uid: queued.append(("user", uid)))
    monkeypatch.setattr(recompute, "enqueue_project", lambda pid: queued.append(("project", pid)))

    result = recompute.run_sweep(db)
    assert result == {"users": 2, "projects": 1}
    assert ("user", candidate.id) in queued
    assert ("project", project.id) in queued


# --------------------------------------------------------------------------- #
# Feed
# --------------------------------------------------------------------------- #
def test_project_feed_reads_stored_scores_then_reuses_them(db, monkeypatch):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    good = make_project(db, owner, "React app", {"React": "intermediate"})
    make_project(db, owner, "Rust", {"Rust": "advanced"}, domain="systems")
    db.commit()
    recompute_user(db, candidate.id)

    def boom(*_args, **_kwargs):
        raise AssertionError("feed must not rescore when stored rows are fresh")

    monkeypatch.setattr("app.matching.feed.rank_projects", boom)
    feed = project_feed(db, candidate, limit=10)
    assert feed[0]["project"].id == good.id
    assert feed[0]["components"]["must_have"] == 1.0
    assert feed[0]["reasons"]


def test_project_feed_falls_back_and_stores_when_missing(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    make_project(db, owner, "React app", {"React": "intermediate"})
    db.commit()

    assert fresh_rows_for_user(db, candidate.id) == []
    feed = project_feed(db, candidate, limit=5)
    assert len(feed) == 1
    assert fresh_rows_for_user(db, candidate.id)  # stored for next time


def test_project_feed_excludes_swiped_and_respects_filters(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    keep = make_project(db, owner, "React web", {"React": "beginner"}, domain="web", hours=5)
    swiped = make_project(db, owner, "React mobile", {"React": "beginner"}, domain="mobile", hours=5)
    db.add(Swipe(user_id=candidate.id, project_id=swiped.id, direction="left"))
    make_project(db, owner, "React heavy", {"React": "beginner"}, domain="web", hours=20)
    db.commit()

    feed = project_feed(db, candidate, limit=10, domain="web", max_hours=10)
    assert [item["project"].id for item in feed] == [keep.id]


def test_candidate_items_and_suggestions_use_stored_scores(db):
    owner = make_user(db, "owner@example.com")
    strong = make_user(db, "strong@example.com", {"React": "advanced"})
    weak = make_user(db, "weak@example.com", {"Figma": "beginner"})
    project = make_project(db, owner, "React", {"React": "intermediate"})
    db.commit()

    recompute_project(db, project.id)
    rows = fresh_rows_for_project(db, project.id)
    assert rows

    items = candidate_items(db, project, [strong.id, weak.id])
    assert items[0]["user"].id == strong.id
    assert items[0]["components"]["must_have"] == 1.0

    suggestions = candidate_suggestions(db, project, limit=5)
    assert suggestions[0]["user"].id == strong.id
    assert all(item["user"].id != owner.id for item in suggestions)


def test_pair_item_returns_a_breakdown(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    project = make_project(db, owner, "React", {"React": "intermediate", "Figma": "nice"})
    db.commit()

    item = pair_item(db, candidate.id, project.id)
    assert item is not None
    assert item["score"] > 0
    assert item["breakdown"]["missing_skills"] == ["Figma"]
    assert pair_item(db, 999, project.id) is None


# --------------------------------------------------------------------------- #
# Engine selection
# --------------------------------------------------------------------------- #
def test_engine_defaults_to_ai_and_can_roll_back(monkeypatch):
    from app.matching.config import engine_name

    monkeypatch.delenv("MATCHING_ENGINE", raising=False)
    assert engine_name() == "ai"
    monkeypatch.setenv("MATCHING_ENGINE", "legacy")
    assert engine_name() == "legacy"
    monkeypatch.setenv("MATCHING_ENGINE", "nonsense")
    assert engine_name() == "ai"


def test_stored_rows_are_one_per_pair(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com", {"React": "advanced"})
    project = make_project(db, owner, "React", {"React": "beginner"})
    db.commit()

    recompute_user(db, candidate.id)
    recompute_user(db, candidate.id)
    rows = db.execute(select(MatchScoreRow)).scalars().all()
    assert len(rows) == 1

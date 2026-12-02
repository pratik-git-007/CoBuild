"""Stored-score persistence, freshness and deterministic reasons (step 4)."""
from __future__ import annotations

import datetime as dt

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.matching.config import SCORE_VERSION
from app.matching.reasons import breakdown_payload, build_reasons, learning_coverage
from app.matching.scoring import (
    CandidateProfile,
    CandidateSkill,
    ProjectProfile,
    RequiredSkill,
    score_pair,
)
from app.matching.store import (
    delete_project_scores,
    delete_user_scores,
    fresh_rows_for_project,
    fresh_rows_for_user,
    get_score,
    is_fresh,
    item_from_row,
    save_payload,
    save_score,
)
from app.models import MatchScoreRow


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def make_pair():
    candidate = CandidateProfile(
        skills=(
            CandidateSkill("React", "advanced", "frontend"),
            CandidateSkill("TypeScript", "intermediate", "programming"),
            CandidateSkill("Figma", "beginner", "design", wants_to_learn=True),
        ),
        availability_hours=10,
        interests=("web",),
        text="React TypeScript dashboards",
        evidence=10,
    )
    project = ProjectProfile(
        skills=(
            RequiredSkill("React", "must", "intermediate", "frontend"),
            RequiredSkill("TypeScript", "must", "intermediate", "programming"),
            RequiredSkill("Figma", "nice", "intermediate", "design"),
        ),
        hours_per_week=8,
        domain="web",
        deadline_days=30,
        text="React TypeScript dashboard",
    )
    return candidate, project, score_pair(candidate, project)


def test_save_and_read_a_score(db):
    _, _, result = make_pair()
    row = save_score(db, 1, 2, result)
    db.commit()

    fetched = get_score(db, 1, 2)
    assert fetched is not None and fetched.id == row.id
    assert fetched.score == pytest.approx(result.score)
    assert fetched.breakdown_json["must_have_coverage"] == result.must_have_coverage
    assert is_fresh(fetched)
    assert [r.id for r in fresh_rows_for_user(db, 1)] == [row.id]
    assert [r.id for r in fresh_rows_for_project(db, 2)] == [row.id]


def test_stale_or_old_version_rows_are_not_fresh(db):
    _, _, result = make_pair()
    row = save_score(db, 1, 2, result)
    db.commit()

    row.computed_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)
    assert not is_fresh(row)
    assert fresh_rows_for_user(db, 1) == []

    row.computed_at = dt.datetime.now(dt.timezone.utc)
    row.version = "1.0"
    assert not is_fresh(row)


def test_saving_twice_updates_the_same_row(db):
    _, _, result = make_pair()
    save_score(db, 1, 2, result)
    db.commit()
    save_score(db, 1, 2, result)
    db.commit()

    rows = db.query(MatchScoreRow).all()
    assert len(rows) == 1


def test_invalidation_removes_only_that_side(db):
    _, _, result = make_pair()
    save_score(db, 1, 2, result)
    save_score(db, 3, 2, result)
    db.commit()

    assert delete_user_scores(db, 1) == 1
    db.commit()
    assert db.query(MatchScoreRow).count() == 1
    assert delete_project_scores(db, 2) == 1
    db.commit()
    assert db.query(MatchScoreRow).count() == 0


def test_payload_contains_reasons_and_component_keys(db):
    candidate, project, result = make_pair()
    skill_ids = {"React": 11, "TypeScript": 12, "Figma": 13}
    payload = breakdown_payload(result, skill_ids, candidate, project)
    save_payload(db, 1, 2, payload)
    db.commit()

    item = item_from_row(get_score(db, 1, 2))
    assert item["score"] == pytest.approx(result.score)
    assert set(item["components"]) >= {
        "must_have",
        "semantic",
        "nice_to_have",
        "availability",
        "interest",
        "skill",
        "learning",
        "reputation",
    }
    assert item["matched_skill_ids"] == [11, 12, 13]
    assert isinstance(item["reasons"], list) and item["reasons"]
    assert item["breakdown"]["version"] == SCORE_VERSION


def test_reasons_only_mention_real_skills():
    candidate, project, result = make_pair()
    reasons = build_reasons(result)
    known = {skill.name for skill in candidate.skills} | {
        requirement.name for requirement in project.skills
    }
    assert any("React" in reason for reason in reasons)
    for reason in reasons:
        for token in ("React", "TypeScript", "Figma"):
            if token in reason:
                assert token in known
    assert len(reasons) <= 6


def test_learning_coverage_reads_wants_to_learn():
    candidate, project, _ = make_pair()
    # Figma is the only requirement marked wants_to_learn -> 1 of 3.
    assert learning_coverage(candidate, project) == pytest.approx(1 / 3, abs=1e-3)
    assert learning_coverage(CandidateProfile(), project) == 0.0

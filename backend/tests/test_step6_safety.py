"""Step 6: safety — reporting on every post type, compensation flags, privacy."""
from __future__ import annotations

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import (
    Chat,
    ChatMember,
    Match,
    MatchStatus,
    PostType,
    Project,
    User,
)
from app.routers.admin import act_on_report
from app.routers.projects import create_project
from app.routers.reports import create_report
from app.schemas import ProjectIn, PublicUserOut, ReportIn
from app.serializers import chat_out, match_out, project_out, user_out


@pytest.fixture(autouse=True)
def legacy_engine(monkeypatch):
    # Post creation can queue background recomputes under the AI engine.
    monkeypatch.setenv("MATCHING_ENGINE", "legacy")


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def make_user(db: Session, email: str, *, admin: bool = False, **kwargs) -> User:
    user = User(
        email=email,
        name=kwargs.pop("name", email.split("@")[0].title()),
        is_verified=True,
        is_admin=admin,
        **kwargs,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def make_post(db: Session, owner: User, post_type: str, **kwargs) -> Project:
    project = Project(
        owner_id=owner.id,
        title=kwargs.pop("title", f"{post_type.title()} post"),
        post_type=post_type,
        **kwargs,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


# --------------------------------------------------------------------------- #
# Reporting works for every post type
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "post_type", [PostType.PROJECT, PostType.HACKATHON, PostType.STARTUP]
)
def test_every_post_type_can_be_reported(db, post_type):
    owner = make_user(db, "owner@example.com")
    reporter = make_user(db, "reporter@example.com")
    post = make_post(db, owner, post_type)

    report = create_report(
        ReportIn(
            target_type="project",
            target_id=post.id,
            reason="Misleading role or scam",
        ),
        reporter,
        db,
    )

    assert report.target_type == "project"
    assert report.target_id == post.id
    assert report.status == "open"

    # The same user cannot open a second report for the same post.
    with pytest.raises(HTTPException) as exc:
        create_report(
            ReportIn(
                target_type="project",
                target_id=post.id,
                reason="Reporting again",
            ),
            reporter,
            db,
        )
    assert exc.value.status_code == 409


def test_reporting_a_missing_target_is_rejected(db):
    reporter = make_user(db, "reporter@example.com")

    with pytest.raises(HTTPException) as exc:
        create_report(
            ReportIn(target_type="project", target_id=999_999, reason="Gone"),
            reporter,
            db,
        )
    assert exc.value.status_code == 404


@pytest.mark.parametrize("post_type", [PostType.HACKATHON, PostType.STARTUP])
def test_moderation_can_remove_any_post_type(db, post_type):
    owner = make_user(db, "owner@example.com")
    reporter = make_user(db, "reporter@example.com")
    admin = make_user(db, "admin@example.com", admin=True)
    post = make_post(db, owner, post_type, title="Bad post")

    report = create_report(
        ReportIn(target_type="project", target_id=post.id, reason="Abusive content"),
        reporter,
        db,
    )
    result = act_on_report(report.id, {"action": "remove_content"}, admin, db)

    assert result == {"status": "actioned", "action": "remove_content"}
    db.refresh(post)
    assert post.status == "closed"
    assert post.title == "[removed]"
    assert post.description == "[removed by moderation]"


# --------------------------------------------------------------------------- #
# Startup compensation flag
# --------------------------------------------------------------------------- #
def test_startup_without_compensation_can_be_posted_and_is_flagged(db):
    owner = make_user(db, "founder@example.com")
    out = create_project(
        ProjectIn(
            title="Stealth startup",
            post_type="startup",
            stage="idea",
            mode="remote",
        ),
        owner,
        db,
    )

    assert out["post_type"] == PostType.STARTUP
    assert out["compensation"] == ""
    assert out["safety_flags"] == ["missing_compensation"]


def test_invalid_compensation_is_still_rejected(db):
    owner = make_user(db, "founder@example.com")
    with pytest.raises(ValidationError):
        ProjectIn(
            title="Crypto startup",
            post_type="startup",
            stage="idea",
            mode="remote",
            compensation="crypto",
        )


def test_startup_with_compensation_has_no_flag(db):
    owner = make_user(db, "founder@example.com")
    post = make_post(
        db, owner, PostType.STARTUP, title="Paid startup", compensation="paid"
    )

    out = project_out(post, db, owner)
    assert out["safety_flags"] == []


# --------------------------------------------------------------------------- #
# NFR-10: no contact details before a match
# --------------------------------------------------------------------------- #
def test_public_user_and_project_payloads_hide_email(db):
    owner = make_user(db, "owner@example.com")
    viewer = make_user(db, "viewer@example.com")
    post = make_post(db, owner, PostType.PROJECT, title="Public post")

    assert "email" not in user_out(owner, viewer)
    assert "email" not in PublicUserOut.model_fields

    out = project_out(post, db, viewer)
    assert "email" not in out
    assert "owner_email" not in out


def test_match_contact_details_are_gated(db):
    owner = make_user(db, "owner@example.com")
    candidate = make_user(db, "candidate@example.com")
    post = make_post(db, owner, PostType.PROJECT, title="Matched post")
    match = Match(
        project_id=post.id,
        candidate_id=candidate.id,
        status=MatchStatus.ACTIVE,
    )
    db.add(match)
    db.commit()
    db.refresh(match)

    pre_match_view = match_out(match, db, include_contact=False)
    assert "candidate_email" not in pre_match_view
    assert "owner_email" not in pre_match_view

    participant_view = match_out(match, db, include_contact=True)
    assert participant_view["candidate_email"] == candidate.email
    assert participant_view["owner_email"] == owner.email


def test_chat_titles_never_fall_back_to_email(db):
    viewer = make_user(db, "viewer@example.com")
    other = make_user(db, "hidden@example.com", name="")
    chat = Chat(type="direct")
    db.add(chat)
    db.flush()
    db.add_all(
        [
            ChatMember(chat_id=chat.id, user_id=viewer.id),
            ChatMember(chat_id=chat.id, user_id=other.id),
        ]
    )
    db.commit()
    db.refresh(chat)

    out = chat_out(chat, db, viewer)
    assert out["title"] == "Teammate"
    assert "hidden@example.com" not in out["title"]

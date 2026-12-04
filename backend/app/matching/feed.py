"""Read-side helpers that serve stored scores to the existing routers.

The feed prefers fresh rows from ``match_scores``. When a user has no fresh
rows (first visit, edited profile, brand-new project) it computes the top
candidates once, stores them, and returns that list. The background worker
fills the table ahead of time so normal swiping never scores anything.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Project, ProjectRole, ProjectRoleSkill, ProjectSkill, User
from .config import retrieval_pool
from .adapter import candidate_profile, project_profile, skill_name_map
from .reasons import breakdown_payload
from .retrieval import (
    eligible_project_ids,
    eligible_user_ids,
    rank_projects,
    rank_users,
    score_ids,
)
from .store import (
    fresh_rows_for_project,
    fresh_rows_for_user,
    get_score,
    is_fresh,
    item_from_row,
    save_payload,
)


def _project_loader():
    return (
        selectinload(Project.skills).selectinload(ProjectSkill.skill),
        selectinload(Project.roles)
        .selectinload(ProjectRole.skills)
        .selectinload(ProjectRoleSkill.skill),
    )


def _skill_ids(project: Project) -> dict[str, int]:
    return {
        requirement.skill.name: requirement.skill_id
        for requirement in project.skills
        if requirement.skill is not None
    }


def is_expired_hackathon(project) -> bool:
    """Read-time expiry: past hackathons never appear in Discover."""
    return (
        (getattr(project, "post_type", None) or "project") == "hackathon"
        and getattr(project, "end_date", None) is not None
        and project.end_date < dt.date.today()
    )


def _matches_filters(
    project: Project,
    domain: str | None = None,
    max_hours: int | None = None,
    mode: str | None = None,
    post_type: str | None = None,
) -> bool:
    if is_expired_hackathon(project):
        return False
    if post_type and (project.post_type or "project") != post_type:
        return False
    if domain and (project.domain or "").strip().lower() != domain.strip().lower():
        return False
    if max_hours is not None and (project.hours_per_week or 0) > max_hours:
        return False
    if mode and project.mode not in (mode, "either"):
        return False
    return True


def _load_projects(db: Session, project_ids: Sequence[int]) -> dict[int, Project]:
    if not project_ids:
        return {}
    projects = (
        db.execute(
            select(Project)
            .where(Project.id.in_(list(project_ids)))
            .options(*_project_loader())
        )
        .scalars()
        .all()
    )
    return {project.id: project for project in projects}


def _live_project_item(
    db: Session,
    user: User,
    project: Project,
    result,
    names: dict[int, str],
) -> dict:
    candidate = candidate_profile(user, db, names)
    target = project_profile(project, db, names)
    payload = breakdown_payload(result, _skill_ids(project), candidate, target)
    save_payload(db, user.id, project.id, payload)
    item = item_from_row(_row_stub(payload))
    item["project"] = project
    return item


def _row_stub(payload: dict):
    """A tiny object so both stored and live results use ``item_from_row``."""
    return SimpleNamespace(score=float(payload.get("score", 0.0)), breakdown_json=payload)


# --------------------------------------------------------------------------- #
# Candidate feed
# --------------------------------------------------------------------------- #
def project_feed(
    db: Session,
    user: User,
    offset: int = 0,
    limit: int = 10,
    domain: str | None = None,
    max_hours: int | None = None,
    mode: str | None = None,
    post_type: str | None = None,
) -> list[dict]:
    """Ranked projects for a candidate, read from stored scores when possible."""
    allowed = set(eligible_project_ids(db, user.id))
    rows = fresh_rows_for_user(db, user.id)
    projects = _load_projects(db, [row.project_id for row in rows])

    items: list[dict] = []
    covered: set[int] = set()
    for row in rows:
        project = projects.get(row.project_id)
        if project is None or project.id not in allowed:
            continue
        covered.add(row.project_id)
        if not _matches_filters(project, domain, max_hours, mode, post_type):
            continue
        item = item_from_row(row)
        item["project"] = project
        items.append(item)

    # Refresh only when the stored pool does not cover the eligible set. A user
    # with three eligible projects does not trigger a recompute just because
    # the page size is ten.
    needs_refresh = len(covered) < min(retrieval_pool(), len(allowed))
    if needs_refresh:
        ranked = rank_projects(db, user, limit=max(offset + limit, 50))
        names = skill_name_map(db)
        items = [
            _live_project_item(db, user, match.project, match.score, names)
            for match in ranked
            if _matches_filters(match.project, domain, max_hours, mode, post_type)
        ]
        db.commit()

    items.sort(key=lambda item: (-item["score"], item["project"].id))
    return items[offset : offset + limit]


def project_feed_count(
    db: Session, user: User, post_type: str | None = None
) -> int:
    """Number of projects the candidate would see (bounded by the pool)."""
    return len(project_feed(db, user, offset=0, limit=1000, post_type=post_type))


# --------------------------------------------------------------------------- #
# Owner side
# --------------------------------------------------------------------------- #
def _live_candidate_item(
    db: Session,
    project: Project,
    user: User,
    result,
    names: dict[int, str],
) -> dict:
    candidate = candidate_profile(user, db, names)
    target = project_profile(project, db, names)
    payload = breakdown_payload(result, _skill_ids(project), candidate, target)
    save_payload(db, user.id, project.id, payload)
    item = item_from_row(_row_stub(payload))
    item["user"] = user
    return item


def candidate_items(
    db: Session,
    project: Project,
    user_ids: Iterable[int],
) -> list[dict]:
    """Scores for an explicit set of users (the interested queue)."""
    ids = list(dict.fromkeys(user_ids))
    if not ids:
        return []
    allowed = set(eligible_user_ids(db, project.id))
    users = db.execute(select(User).where(User.id.in_(ids))).scalars().all()
    names = skill_name_map(db)

    items: list[dict] = []
    for user in users:
        if user.id not in allowed:
            continue
        row = get_score(db, user.id, project.id)
        if row is not None and is_fresh(row):
            item = item_from_row(row)
        else:
            result = score_ids(db, user.id, project.id)
            if result is None:
                continue
            item = _live_candidate_item(db, project, user, result, names)
        item["user"] = user
        items.append(item)
    db.commit()
    items.sort(key=lambda item: (-item["score"], item["user"].id))
    return items


def candidate_suggestions(
    db: Session,
    project: Project,
    limit: int = 20,
) -> list[dict]:
    """Top candidates for a project, retrieving only the pool."""
    allowed = set(eligible_user_ids(db, project.id))
    rows = fresh_rows_for_project(db, project.id)
    user_ids = [row.user_id for row in rows if row.user_id in allowed]
    users = {
        user.id: user
        for user in db.execute(select(User).where(User.id.in_(user_ids))).scalars()
    } if user_ids else {}

    items: list[dict] = []
    for row in rows:
        user = users.get(row.user_id)
        if user is None:
            continue
        item = item_from_row(row)
        item["user"] = user
        items.append(item)

    if len(user_ids) < min(retrieval_pool(), len(allowed)):
        ranked = rank_users(db, project, limit=limit)
        names = skill_name_map(db)
        items = [
            _live_candidate_item(db, project, match.user, match.score, names)
            for match in ranked
        ]
        db.commit()

    items.sort(key=lambda item: (-item["score"], item["user"].id))
    return items[:limit]


# --------------------------------------------------------------------------- #
# One pair
# --------------------------------------------------------------------------- #
def pair_item(db: Session, user_id: int, project_id: int) -> dict | None:
    """Stored or freshly computed score for one pair (used by recent swipes)."""
    row = get_score(db, user_id, project_id)
    if row is not None and is_fresh(row):
        return item_from_row(row)

    result = score_ids(db, user_id, project_id)
    if result is None:
        return None

    project = db.execute(
        select(Project).where(Project.id == project_id).options(*_project_loader())
    ).scalar_one_or_none()
    user = db.get(User, user_id)
    if project is None or user is None:
        return None

    names = skill_name_map(db)
    payload = breakdown_payload(
        result,
        _skill_ids(project),
        candidate_profile(user, db, names),
        project_profile(project, db, names),
    )
    save_payload(db, user_id, project_id, payload)
    db.commit()
    return item_from_row(_row_stub(payload))

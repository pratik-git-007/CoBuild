"""Embedding-based retrieval and ranking for the AI engine.

Retrieval is deliberately two-stage so the expensive step never runs on the
whole database:

1. embed the candidate once and ask :mod:`vector_store` for the top ``pool``
   projects by cosine similarity (50 by default; HNSW on Postgres);
2. score only those pairs with the deterministic scorer from step 2, passing
   the cosine similarity in as the semantic signal.

``rank_users_for_project`` mirrors the same flow for the owner's candidate list.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..models import (
    Match,
    MatchStatus,
    Project,
    ProjectRole,
    ProjectRoleSkill,
    ProjectSkill,
    Swipe,
    User,
    UserStatus,
)
from . import vector_store
from .adapter import (
    candidate_profile,
    project_profile,
    project_text,
    skill_name_map,
    user_text,
)
from .config import DEFAULT_WEIGHTS, ScoringWeights, result_limit, retrieval_pool
from .embedder import get_embedder
from .hard_rules import is_project_suggestable
from .scoring import MatchScore
from .type_config import score_typed_pair

DEFAULT_POOL = 50
DEFAULT_LIMIT = 10


@dataclass(frozen=True)
class ProjectMatch:
    project: Project
    score: MatchScore

    @property
    def project_id(self) -> int:
        return self.project.id


@dataclass(frozen=True)
class CandidateMatch:
    user: User
    score: MatchScore

    @property
    def user_id(self) -> int:
        return self.user.id


# --------------------------------------------------------------------------- #
# Embedding sync
# --------------------------------------------------------------------------- #
def _project_loader():
    return (
        selectinload(Project.skills).selectinload(ProjectSkill.skill),
        selectinload(Project.roles)
        .selectinload(ProjectRole.skills)
        .selectinload(ProjectRoleSkill.skill),
    )


def sync_user_embeddings(
    db: Session,
    user_ids: Iterable[int] | None = None,
    force: bool = False,
) -> int:
    """Embed every (or the given) user whose text changed."""
    stmt = select(User)
    if user_ids is not None:
        ids = list(user_ids)
        if not ids:
            return 0
        stmt = stmt.where(User.id.in_(ids))
    users = db.execute(stmt).scalars().all()
    items = [(user.id, user) for user in users]
    if not items:
        return 0
    texts = [user_text(user) for _, user in items]
    return vector_store.sync_embeddings(
        db,
        [("user", user_id, text) for (user_id, _), text in zip(items, texts)],
        force=force,
    )


def sync_project_embeddings(
    db: Session,
    project_ids: Iterable[int] | None = None,
    force: bool = False,
) -> int:
    """Embed every (or the given) project whose text changed."""
    stmt = select(Project).options(*_project_loader())
    if project_ids is not None:
        ids = list(project_ids)
        if not ids:
            return 0
        stmt = stmt.where(Project.id.in_(ids))
    projects = db.execute(stmt).scalars().all()
    return vector_store.sync_embeddings(
        db,
        [("project", project.id, project_text(project)) for project in projects],
        force=force,
    )


def sync_all_embeddings(db: Session, force: bool = False) -> dict[str, int]:
    """Refresh both sides; used by the step-4 background task and startup."""
    users = sync_user_embeddings(db, force=force)
    projects = sync_project_embeddings(db, force=force)
    db.commit()
    return {"users": users, "projects": projects}


# --------------------------------------------------------------------------- #
# Eligibility (database-level hard filters)
# --------------------------------------------------------------------------- #
def _team_filled_counts(db: Session) -> dict[int, int]:
    rows = db.execute(
        select(Match.project_id, func.count(Match.id))
        .where(Match.status == MatchStatus.TEAMMATE)
        .group_by(Match.project_id)
    ).all()
    return {project_id: int(count) for project_id, count in rows}


def eligible_project_ids(
    db: Session,
    user_id: int,
    include_swiped: bool = False,
) -> list[int]:
    """Open, non-full projects the user owns or already swiped on excluded."""
    filled = _team_filled_counts(db)
    rows = db.execute(
        select(Project.id, Project.owner_id, Project.status, Project.team_size)
    ).all()
    swiped: set[int] = set()
    if not include_swiped:
        swiped = set(
            db.execute(
                select(Swipe.project_id).where(Swipe.user_id == user_id)
            ).scalars()
        )
    return [
        project_id
        for project_id, owner_id, status, team_size in rows
        if owner_id != user_id
        and project_id not in swiped
        and is_project_suggestable(status, filled.get(project_id, 0), team_size or 1)
    ]


def eligible_user_ids(
    db: Session,
    project_id: int,
    exclude_user_ids: Iterable[int] = (),
) -> list[int]:
    """Active users other than the owner and explicitly excluded candidates."""
    project = db.get(Project, project_id)
    if project is None:
        return []
    excluded = {project.owner_id, *exclude_user_ids}
    return [
        user_id
        for user_id in db.execute(
            select(User.id).where(User.status == UserStatus.ACTIVE)
        ).scalars()
        if user_id not in excluded
    ]


# --------------------------------------------------------------------------- #
# Retrieval
# --------------------------------------------------------------------------- #
def retrieve_project_ids(
    db: Session,
    user: User,
    pool: int | None = None,
    include_swiped: bool = False,
) -> list[int]:
    """Top-``pool`` project ids for a user, by embedding cosine similarity."""
    pool = pool or retrieval_pool(DEFAULT_POOL)
    allowed = eligible_project_ids(db, user.id, include_swiped=include_swiped)
    if not allowed:
        return []
    sync_project_embeddings(db, allowed)
    sync_user_embeddings(db, [user.id])
    vector = vector_store.embedding_for(db, "user", user.id)
    if vector is None:
        return []
    return [
        entity_id
        for entity_id, _ in vector_store.search(
            db, "project", vector, k=pool, allow_ids=allowed
        )
    ]


def retrieve_user_ids(
    db: Session,
    project: Project,
    pool: int | None = None,
    exclude_user_ids: Iterable[int] = (),
) -> list[int]:
    """Top-``pool`` candidate ids for a project, by embedding similarity."""
    pool = pool or retrieval_pool(DEFAULT_POOL)
    allowed = eligible_user_ids(db, project.id, exclude_user_ids)
    if not allowed:
        return []
    sync_user_embeddings(db, allowed)
    sync_project_embeddings(db, [project.id])
    vector = vector_store.embedding_for(db, "project", project.id)
    if vector is None:
        return []
    return [
        entity_id
        for entity_id, _ in vector_store.search(
            db, "user", vector, k=pool, allow_ids=allowed
        )
    ]


def _similarities(db: Session, query: list[float], ids: Sequence[int], entity: str) -> dict[int, float]:
    if not ids:
        return {}
    return {
        entity_id: similarity
        for entity_id, similarity in vector_store.search(
            db, entity, query, k=len(ids), allow_ids=ids
        )
    }


def _skill_similarity():
    """Name similarity backed by the same embedder, memoised in ``embedder``."""
    from .embedder import embedding_skill_similarity

    return embedding_skill_similarity


# --------------------------------------------------------------------------- #
# Ranking
# --------------------------------------------------------------------------- #
def rank_projects(
    db: Session,
    user: User,
    limit: int | None = None,
    pool: int | None = None,
    weights: ScoringWeights | None = None,
    include_swiped: bool = False,
) -> list[ProjectMatch]:
    """Retrieve then score projects for one candidate."""
    limit = limit or result_limit(DEFAULT_LIMIT)
    project_ids = retrieve_project_ids(db, user, pool=pool, include_swiped=include_swiped)
    if not project_ids:
        return []

    vector = vector_store.embedding_for(db, "user", user.id)
    similarities = _similarities(db, vector or [], project_ids, "project")

    projects = (
        db.execute(
            select(Project)
            .where(Project.id.in_(project_ids))
            .options(*_project_loader())
        )
        .scalars()
        .all()
    )
    names = skill_name_map(db)
    candidate = candidate_profile(user, db, names)
    similarity_fn = _skill_similarity()
    matches = [
        ProjectMatch(
            project=project,
            score=score_typed_pair(
                candidate,
                project_profile(project, db, names),
                weights=weights or DEFAULT_WEIGHTS,
                semantic_similarity=similarities.get(project.id),
                skill_similarity=similarity_fn,
            ),
        )
        for project in projects
    ]
    matches.sort(key=lambda item: (-item.score.score, item.project.id))
    return matches[:limit]


def rank_users(
    db: Session,
    project: Project,
    limit: int | None = None,
    pool: int | None = None,
    weights: ScoringWeights | None = None,
    exclude_user_ids: Iterable[int] = (),
) -> list[CandidateMatch]:
    """Retrieve then score candidates for one project (owner queue)."""
    limit = limit or result_limit(DEFAULT_LIMIT)
    user_ids = retrieve_user_ids(db, project, pool=pool, exclude_user_ids=exclude_user_ids)
    if not user_ids:
        return []

    vector = vector_store.embedding_for(db, "project", project.id)
    similarities = _similarities(db, vector or [], user_ids, "user")

    users = db.execute(select(User).where(User.id.in_(user_ids))).scalars().all()
    names = skill_name_map(db)
    target = project_profile(project, db, names)
    similarity_fn = _skill_similarity()
    matches = [
        CandidateMatch(
            user=user,
            score=score_typed_pair(
                candidate_profile(user, db, names),
                target,
                weights=weights or DEFAULT_WEIGHTS,
                semantic_similarity=similarities.get(user.id),
                skill_similarity=similarity_fn,
            ),
        )
        for user in users
    ]
    matches.sort(key=lambda item: (-item.score.score, item.user.id))
    return matches[:limit]


# --------------------------------------------------------------------------- #
# One pair (breakdown endpoint)
# --------------------------------------------------------------------------- #
def score_ids(
    db: Session,
    user_id: int,
    project_id: int,
    weights: ScoringWeights | None = None,
) -> MatchScore | None:
    """Score a known pair, refreshing both embeddings if needed."""
    user = db.get(User, user_id)
    project = db.execute(
        select(Project).where(Project.id == project_id).options(*_project_loader())
    ).scalar_one_or_none()
    if user is None or project is None:
        return None

    sync_user_embeddings(db, [user.id])
    sync_project_embeddings(db, [project.id])
    candidate_vector = vector_store.embedding_for(db, "user", user.id)
    project_vector = vector_store.embedding_for(db, "project", project.id)
    similarity = (
        vector_store.cosine(candidate_vector, project_vector)
        if candidate_vector is not None and project_vector is not None
        else None
    )
    names = skill_name_map(db)
    return score_typed_pair(
        candidate_profile(user, db, names),
        project_profile(project, db, names),
        weights=weights or DEFAULT_WEIGHTS,
        semantic_similarity=similarity,
        skill_similarity=_skill_similarity(),
    )


# --------------------------------------------------------------------------- #
# Diagnostics
# --------------------------------------------------------------------------- #
def embedding_status(db: Session) -> dict[str, dict[str, int | str | None]]:
    """Counts used by tests and the startup log."""
    status: dict[str, dict[str, int | str | None]] = {}
    for entity in ("user", "project"):
        total = int(
            db.execute(
                select(func.count())
                .select_from(User if entity == "user" else Project)
            ).scalar_one()
        )
        stored = int(
            db.execute(
                select(func.count())
                .select_from(vector_store.MatchEmbedding)
                .where(vector_store.MatchEmbedding.entity_type == entity)
            ).scalar_one()
        )
        status[entity] = {
            "total": total,
            "stored": stored,
            "model": vector_store.stored_model(db, entity),
            "backend": get_embedder().backend,
        }
    return status

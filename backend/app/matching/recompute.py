"""Background score recomputation — a queue + one worker thread.

No Celery/Redis: one in-process worker, one job at a time, plus a periodic sweep
that re-queues users/projects whose stored scores are missing or stale. Every
job opens its own session and commits before moving on, so SQLite locks stay
short and a failed job never poisons the queue.

Jobs are coalesced by ``(kind, id)``: ten swipes on the same project produce one
recompute. The API only enqueues; scoring happens here (or in the bounded
fallback in ``feed.py``), never on the swipe request itself.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
import datetime as dt
from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import MatchScoreRow, Project, User, UserStatus
from .adapter import candidate_profile, project_profile, skill_name_map
from .config import engine_name, recompute_interval_minutes, retrieval_pool, score_ttl_minutes, sweep_limit
from .reasons import breakdown_payload
from .retrieval import rank_projects, rank_users
from .store import is_fresh, save_payload

logger = logging.getLogger(__name__)

JobKind = str  # "user" | "project" | "sweep"


def _skill_ids(project) -> dict[str, int]:
    return {
        requirement.skill.name: requirement.skill_id
        for requirement in project.skills
        if requirement.skill is not None
    }


# --------------------------------------------------------------------------- #
# Recompute functions (sync, used by jobs and tests)
# --------------------------------------------------------------------------- #
def recompute_user(db: Session, user_id: int, limit: int | None = None) -> int:
    """Store the top-pool project scores for one candidate."""
    user = db.get(User, user_id)
    if user is None:
        return 0
    limit = limit or retrieval_pool()
    ranked = rank_projects(db, user, limit=limit)
    names = skill_name_map(db)
    candidate = candidate_profile(user, db, names)
    stored = 0
    for match in ranked:
        target = project_profile(match.project, db, names)
        payload = breakdown_payload(
            match.score, _skill_ids(match.project), candidate, target
        )
        save_payload(db, user.id, match.project.id, payload)
        stored += 1
    db.commit()
    return stored


def recompute_project(db: Session, project_id: int, limit: int | None = None) -> int:
    """Store the top-pool candidate scores for one project."""
    project = db.get(Project, project_id)
    if project is None:
        return 0
    limit = limit or retrieval_pool()
    ranked = rank_users(db, project, limit=limit)
    names = skill_name_map(db)
    target = project_profile(project, db, names)
    stored = 0
    for match in ranked:
        candidate = candidate_profile(match.user, db, names)
        payload = breakdown_payload(
            match.score, _skill_ids(project), candidate, target
        )
        save_payload(db, match.user.id, project.id, payload)
        stored += 1
    db.commit()
    return stored


def _stale_ids(
    db: Session,
    entity: str,
    older_than_minutes: int,
    limit: int,
) -> list[int]:
    """Entity ids with no stored score or nothing newer than the cutoff."""
    if entity == "user":
        fk = MatchScoreRow.user_id
        parent_ids = select(User.id).where(User.status == UserStatus.ACTIVE)
    else:
        fk = MatchScoreRow.project_id
        parent_ids = select(Project.id)

    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=older_than_minutes)
    latest = {
        entity_id: computed
        for entity_id, computed in db.execute(
            select(fk, func.max(MatchScoreRow.computed_at)).group_by(fk)
        ).all()
    }
    stale: list[int] = []
    for (entity_id,) in db.execute(parent_ids).all():
        computed = latest.get(entity_id)
        if computed is not None:
            aware = computed if computed.tzinfo else computed.replace(tzinfo=dt.timezone.utc)
            if aware > cutoff:
                continue
        stale.append(entity_id)
        if len(stale) >= limit:
            break
    return stale


def run_sweep(db: Session) -> dict[str, int]:
    """Queue every user/project whose scores are missing or older than the TTL."""
    limit = sweep_limit()
    users = _stale_ids(db, "user", score_ttl_minutes(), limit)
    projects = _stale_ids(db, "project", score_ttl_minutes(), limit)
    for user_id in users:
        enqueue_user(user_id)
    for project_id in projects:
        enqueue_project(project_id)
    return {"users": len(users), "projects": len(projects)}


def recompute_all(db: Session, limit: int | None = None) -> dict[str, int]:
    """Synchronously refresh up to ``limit`` users and projects (scripts/tests)."""
    limit = limit or sweep_limit()
    users = db.execute(
        select(User.id).where(User.status == UserStatus.ACTIVE).limit(limit)
    ).scalars().all()
    projects = db.execute(select(Project.id).limit(limit)).scalars().all()
    stored_users = sum(recompute_user(db, user_id) for user_id in users)
    stored_projects = sum(recompute_project(db, project_id) for project_id in projects)
    return {"users": len(users), "projects": len(projects), "scores": stored_users + stored_projects}


# --------------------------------------------------------------------------- #
# Queue + worker
# --------------------------------------------------------------------------- #
class RecomputeWorker:
    def __init__(self, session_factory: Callable[[], Session] | None = None) -> None:
        self._queue: queue.Queue[tuple[JobKind, int | None]] = queue.Queue()
        self._pending: set[tuple[JobKind, int | None]] = set()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.session_factory = session_factory or SessionLocal

    @property
    def pending(self) -> set[tuple[JobKind, int | None]]:
        with self._lock:
            return set(self._pending)

    def enqueue(self, kind: JobKind, entity_id: int | None = None) -> bool:
        key = (kind, entity_id)
        with self._lock:
            if key in self._pending:
                return False
            self._pending.add(key)
        self._queue.put(key)
        return True

    def handle_once(self, timeout: float = 0.2) -> bool:
        """Process at most one job. Returns False when the queue is empty."""
        try:
            kind, entity_id = self._queue.get(timeout=timeout)
        except queue.Empty:
            return False

        db = self.session_factory()
        try:
            if kind == "user" and entity_id is not None:
                recompute_user(db, entity_id)
            elif kind == "project" and entity_id is not None:
                recompute_project(db, entity_id)
            elif kind == "extract_user" and entity_id is not None:
                from .extract import extract_user

                extract_user(db, entity_id)
            elif kind == "extract_project" and entity_id is not None:
                from .extract import extract_project

                extract_project(db, entity_id)
            elif kind == "sweep":
                result = run_sweep(db)
                logger.info("matching sweep queued %s", result)
        except Exception:  # keep the worker alive; the next sweep retries
            db.rollback()
            logger.exception("recompute job %s/%s failed", kind, entity_id)
        finally:
            db.close()
            with self._lock:
                self._pending.discard((kind, entity_id))
            self._queue.task_done()
        return True

    def run(self) -> None:
        next_sweep = 0.0
        interval = recompute_interval_minutes() * 60
        while not self._stop.is_set():
            now = time.monotonic()
            if now >= next_sweep:
                self.enqueue("sweep")
                next_sweep = now + interval
            self.handle_once(timeout=0.5)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self.run, name="match-recompute", daemon=True
        )
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)


_WORKER = RecomputeWorker()


def worker() -> RecomputeWorker:
    return _WORKER


def _enabled() -> bool:
    return engine_name() == "ai"


def enqueue_user(user_id: int) -> bool:
    return _WORKER.enqueue("user", user_id) if _enabled() else False


def enqueue_project(project_id: int) -> bool:
    return _WORKER.enqueue("project", project_id) if _enabled() else False


def enqueue_sweep() -> bool:
    return _WORKER.enqueue("sweep") if _enabled() else False


def enqueue_extract_user(user_id: int) -> bool:
    """Ask the worker to refresh AI skill suggestions after a profile edit."""
    return _WORKER.enqueue("extract_user", user_id) if _enabled() else False


def enqueue_extract_project(project_id: int) -> bool:
    """Ask the worker to refresh AI skill suggestions after a project edit."""
    return _WORKER.enqueue("extract_project", project_id) if _enabled() else False


def start_worker() -> RecomputeWorker:
    """Start the daemon thread (no-op unless MATCHING_ENGINE=ai)."""
    if not _enabled():
        return _WORKER
    _WORKER.start()
    return _WORKER


def stop_worker() -> None:
    _WORKER.stop()


# Re-exported for callers that only need freshness checks.
__all__ = [
    "RecomputeWorker",
    "enqueue_extract_project",
    "enqueue_extract_user",
    "enqueue_project",
    "enqueue_sweep",
    "enqueue_user",
    "is_fresh",
    "recompute_all",
    "recompute_project",
    "recompute_user",
    "run_sweep",
    "start_worker",
    "stop_worker",
    "worker",
]

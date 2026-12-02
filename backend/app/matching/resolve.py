"""Resolve free-text skill names against the database."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Skill
from .normalize import index_for_skills, normalize_skill


def skill_index(db: Session) -> dict[str, str]:
    """Alias index built from live rows (canonical names + stored aliases)."""
    return index_for_skills(db.execute(select(Skill)).scalars())


def resolve_skill(db: Session, text: str | None) -> Skill | None:
    """Return the canonical ``Skill`` row for ``text``, or ``None``.

    Handles variants (``"ReactJS"`` -> React), case and punctuation. Never
    creates rows: unknown text is the caller's decision (e.g. pending review).
    """
    canonical = normalize_skill(text, skill_index(db))
    if canonical is None:
        return None
    return db.execute(
        select(Skill).where(Skill.name == canonical)
    ).scalar_one_or_none()

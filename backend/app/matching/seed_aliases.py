"""Keep ``skills.aliases`` in sync with :data:`app.matching.aliases.ALIASES`.

Called once at startup (cheap: ~60 rows). Safe to call repeatedly — only rows
whose alias list actually differs are written.

    python -m app.matching.seed_aliases
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Skill
from .aliases import ALIASES
from .normalize import normalize_skill


def sync_aliases(db: Session) -> int:
    """Write the static alias lists onto matching skill rows. Returns the count."""
    changed = 0
    for skill in db.execute(select(Skill)).scalars():
        variants = ALIASES.get(skill.name)
        if variants is None:
            canonical = normalize_skill(skill.name)
            variants = ALIASES.get(canonical) if canonical else None
        if not variants:
            continue
        if sorted(skill.aliases or []) != sorted(variants):
            skill.aliases = list(variants)
            changed += 1
    return changed


def ensure_skill_aliases() -> int:
    """Open a session, sync, commit. Used by the FastAPI startup hook."""
    from ..database import SessionLocal

    with SessionLocal() as db:
        count = sync_aliases(db)
        db.commit()
    return count


if __name__ == "__main__":  # pragma: no cover - manual runner
    print("updated:", ensure_skill_aliases())

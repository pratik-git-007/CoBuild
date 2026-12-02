"""Hard rules from the spec (never suggest closed/full; bury missing must-haves).

These are pure functions so they can be unit-tested without a database. The
"already swiped" and "own project" checks stay where they are today — the
suggestion/queue queries — because they need the session.
"""
from __future__ import annotations

from .config import MUST_SHORTFALL_CAP, MUST_SHORTFALL_RATIO

OPEN = "open"
FULL = "full"
CLOSED = "closed"
COMPLETED = "completed"
PAUSED = "paused"


def is_project_suggestable(status: str, team_filled: int = 0, team_size: int = 1) -> bool:
    """Closed, completed and full projects are never suggested."""
    if status in (CLOSED, COMPLETED):
        return False
    if status == FULL:
        return False
    if team_size > 0 and team_filled >= team_size:
        return False
    return True


def apply_must_have_shortfall(score: float, must_have_coverage: float) -> tuple[float, bool]:
    """Cap the score when most must-have skills are missing.

    Returns ``(score, capped)``. Such pairs stay visible in the owner's
    "suggested candidates" list but cannot outrank a real match.
    """
    if must_have_coverage < MUST_SHORTFALL_RATIO:
        return min(score, MUST_SHORTFALL_CAP), True
    return score, False

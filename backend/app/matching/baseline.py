"""Fairness guard: pull thin profiles toward a neutral 50.

A candidate with one skill and no proof links should not be ranked below
everyone just because there is no evidence yet. The shrink is proportional to
evidence, so it disappears as soon as the profile has substance.
"""
from __future__ import annotations

from .config import BASELINE_MIN_EVIDENCE, BASELINE_MIN_SHRINK

MAX_SCORE = 100.0
NEUTRAL = 50.0


def evidence_points(
    skill_count: int = 0,
    proof_count: int = 0,
    bio_chars: int = 0,
) -> int:
    """Rough evidence count: skills and proof links weigh most, a bio a little."""
    return skill_count + proof_count + (1 if bio_chars >= 120 else 0)


def shrink_factor(evidence: int) -> float:
    """1.0 once the profile has enough evidence, down to BASELINE_MIN_SHRINK."""
    if evidence >= BASELINE_MIN_EVIDENCE:
        return 1.0
    if evidence <= 0:
        return BASELINE_MIN_SHRINK
    step = (1.0 - BASELINE_MIN_SHRINK) / BASELINE_MIN_EVIDENCE
    return BASELINE_MIN_SHRINK + step * evidence


def apply_new_user_baseline(score: float, evidence: int) -> tuple[float, float]:
    """Blend ``score`` toward 50 for thin profiles. Returns (score, factor)."""
    factor = shrink_factor(evidence)
    if factor >= 1.0:
        return min(MAX_SCORE, max(0.0, score)), 1.0
    blended = NEUTRAL + (score - NEUTRAL) * factor
    return min(MAX_SCORE, max(0.0, blended)), round(factor, 3)

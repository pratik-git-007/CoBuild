"""Scoring configuration — one place for every weight and threshold.

Override any value with an environment variable (see ``.env.example``):

    MATCHING_ENGINE=ai          # legacy | ai  (step 4 flips the deck over)
    W_MUST_HAVE=0.40
    W_SEMANTIC=0.20
    W_NICE_TO_HAVE=0.15
    W_AVAILABILITY=0.15
    W_INTEREST=0.10

Weights are renormalised at load time, so they do not have to sum to exactly
1.0 while you experiment.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, replace

SCORE_VERSION = "2.1"

# --- partial credit / hard rules ------------------------------------------ #
RELATED_PARTIAL = 0.6          # a related skill covers this much of a requirement
RELATED_SIMILARITY_MIN = 0.75  # embedding similarity needed to call two skills related
MIN_PROFICIENCY_FACTOR = 0.25  # floor for "beginner vs advanced" style gaps
MUST_SHORTFALL_RATIO = 0.5     # below this must-have coverage -> capped score
MUST_SHORTFALL_CAP = 35.0      # "rank at the bottom" (hard rule)
NEUTRAL_UNKNOWN = 0.6          # unknown availability / no declared requirements

# --- availability sub-weights --------------------------------------------- #
HOURS_WEIGHT = 0.7
TIMELINE_WEIGHT = 0.3

# --- new-user baseline ---------------------------------------------------- #
BASELINE_MIN_EVIDENCE = 4      # skills + proof links + bio at which shrink stops
BASELINE_MIN_SHRINK = 0.75     # strongest pull toward 50 for a brand-new profile


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def retrieval_pool(default: int = 50) -> int:
    """How many embedding candidates are scored per query (MATCHING_POOL_SIZE)."""
    return _env_int("MATCHING_POOL_SIZE", default)


def result_limit(default: int = 10) -> int:
    """Default page size for ranked results (MATCHING_LIMIT)."""
    return _env_int("MATCHING_LIMIT", default)


@dataclass(frozen=True)
class ScoringWeights:
    must_have: float = 0.40
    semantic: float = 0.20
    nice_to_have: float = 0.15
    availability: float = 0.15
    interest: float = 0.10

    @property
    def total(self) -> float:
        return (
            self.must_have
            + self.semantic
            + self.nice_to_have
            + self.availability
            + self.interest
        )

    def normalized(self) -> "ScoringWeights":
        total = self.total
        if total <= 0:
            return DEFAULT_WEIGHTS
        if abs(total - 1.0) < 1e-9:
            return self
        return replace(
            self,
            must_have=self.must_have / total,
            semantic=self.semantic / total,
            nice_to_have=self.nice_to_have / total,
            availability=self.availability / total,
            interest=self.interest / total,
        )

    def as_dict(self) -> dict[str, float]:
        return {
            "must_have": round(self.must_have, 4),
            "semantic": round(self.semantic, 4),
            "nice_to_have": round(self.nice_to_have, 4),
            "availability": round(self.availability, 4),
            "interest": round(self.interest, 4),
        }

    @classmethod
    def from_env(cls) -> "ScoringWeights":
        return cls(
            must_have=_env_float("W_MUST_HAVE", 0.40),
            semantic=_env_float("W_SEMANTIC", 0.20),
            nice_to_have=_env_float("W_NICE_TO_HAVE", 0.15),
            availability=_env_float("W_AVAILABILITY", 0.15),
            interest=_env_float("W_INTEREST", 0.10),
        ).normalized()


DEFAULT_WEIGHTS = ScoringWeights()


def engine_name() -> str:
    """``ai`` (default since step 4) or ``legacy`` (original formula)."""
    value = os.environ.get("MATCHING_ENGINE", "ai").strip().lower()
    return value if value in ("ai", "legacy") else "ai"


def score_ttl_minutes(default: int = 1440) -> int:
    """How long a stored score stays fresh before the feed recomputes it."""
    return _env_int("MATCHING_SCORE_TTL_MINUTES", default)


def recompute_interval_minutes(default: int = 30) -> int:
    """Background sweep cadence (stale users/projects are re-queued)."""
    return _env_int("MATCHING_RECOMPUTE_INTERVAL_MINUTES", default)


def sweep_limit(default: int = 200) -> int:
    """Upper bound on entities processed per sweep (no unbounded nightly job)."""
    return _env_int("MATCHING_SWEEP_LIMIT", default)

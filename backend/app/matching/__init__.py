"""Matching engine package.

The original deterministic engine lives in :mod:`app.matching.legacy` and is
re-exported here so existing imports (``from ..matching import score_match``)
keep working unchanged while the AI-assisted engine is built alongside it.

Layout
------
legacy.py      the original section-7 scorer (kept as the fallback engine)
aliases.py     canonical skill names + known variants
normalize.py   normalize_skill() / normalize_skills_in_text()
"""
from __future__ import annotations

from .legacy import (  # noqa: F401  (public re-exports)
    DOMAIN_ALIASES,
    MUST_WEIGHT,
    NEUTRAL_REPUTATION,
    NICE_WEIGHT,
    RELATED_PARTIAL,
    TIMELINE_WEEKS,
    availability_component,
    interest_component,
    is_project_open,
    learning_component,
    passes_hard_filters,
    rank_candidates_for_project,
    rank_projects_for_candidate,
    reputation_component,
    score_match,
    skill_component,
)
from .normalize import normalize_skill, normalize_skills_in_text  # noqa: F401
from .config import engine_name  # noqa: F401
from .scoring import (  # noqa: F401
    CandidateProfile,
    CandidateSkill,
    MatchScore,
    ProjectProfile,
    RequiredSkill,
    RoleProfile,
    RoleScore,
    SkillMatch,
    match_skills,
    score_pair,
)
from .type_config import score_typed_pair, type_config  # noqa: F401

__all__ = [
    "DOMAIN_ALIASES",
    "MUST_WEIGHT",
    "NEUTRAL_REPUTATION",
    "NICE_WEIGHT",
    "RELATED_PARTIAL",
    "TIMELINE_WEEKS",
    "CandidateProfile",
    "CandidateSkill",
    "MatchScore",
    "ProjectProfile",
    "RequiredSkill",
    "RoleProfile",
    "RoleScore",
    "SkillMatch",
    "availability_component",
    "engine_name",
    "interest_component",
    "is_project_open",
    "learning_component",
    "match_skills",
    "normalize_skill",
    "normalize_skills_in_text",
    "passes_hard_filters",
    "rank_candidates_for_project",
    "rank_projects_for_candidate",
    "reputation_component",
    "score_pair",
    "score_typed_pair",
    "score_match",
    "skill_component",
    "type_config",
]

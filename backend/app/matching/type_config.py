"""Post-type-aware scoring components and per-role scoring (step 5).

Project matching keeps the original five-component formula. Hackathons and
startups reuse those components with type-specific weights and add a small set
of extra, explainable components:

* hackathon — timeline fit, open-team fit, prior hackathon experience;
* startup  — commitment fit, compensation fit, industry fit.

Every threshold and weight lives here so experiments never hide inside the
scoring loop. The only public entry point used by retrieval is
:func:`score_typed_pair`.
"""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import replace

from ..models import Compensation, PostType, StartupCommitment
from .config import DEFAULT_WEIGHTS, NEUTRAL_UNKNOWN, ScoringWeights
from .hard_rules import apply_must_have_shortfall
from .legacy import DOMAIN_ALIASES, TIMELINE_WEEKS
from .scoring import (
    CandidateProfile,
    MatchScore,
    ProjectProfile,
    RoleProfile,
    RoleScore,
    SkillSimilarity,
    score_pair,
)


# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #
COMPENSATION_FIT = {
    Compensation.PAID: 1.0,
    Compensation.EQUITY: 0.9,
    Compensation.NEGOTIABLE: 0.85,
    Compensation.UNPAID: 0.45,
}

COMPENSATION_LABELS = {
    Compensation.PAID: "paid",
    Compensation.EQUITY: "equity",
    Compensation.NEGOTIABLE: "negotiable",
    Compensation.UNPAID: "unpaid",
}


class TypeConfig:
    """Weights and labels for one post type."""

    __slots__ = ("post_type", "base_weights", "extra_weights", "labels")

    def __init__(
        self,
        post_type: str,
        base_weights: ScoringWeights,
        extra_weights: dict[str, float] | None = None,
        labels: dict[str, str] | None = None,
    ) -> None:
        self.post_type = post_type
        self.base_weights = base_weights.normalized()
        self.extra_weights = dict(extra_weights or {})
        self.labels = dict(labels or {})

    @property
    def total_weight(self) -> float:
        return sum(
            [1.0 - sum(self.extra_weights.values()), *self.extra_weights.values()]
        )


PROJECT_CONFIG = TypeConfig(
    PostType.PROJECT,
    DEFAULT_WEIGHTS,
)

HACKATHON_CONFIG = TypeConfig(
    PostType.HACKATHON,
    ScoringWeights(
        must_have=0.40,
        semantic=0.18,
        nice_to_have=0.12,
        availability=0.18,
        interest=0.12,
    ),
    extra_weights={
        "timeline_fit": 0.10,
        "team_fit": 0.05,
        "experience_fit": 0.05,
    },
    labels={
        "timeline_fit": "Dates fit",
        "team_fit": "Open team",
        "experience_fit": "Hackathon experience",
    },
)

STARTUP_CONFIG = TypeConfig(
    PostType.STARTUP,
    ScoringWeights(
        must_have=0.38,
        semantic=0.17,
        nice_to_have=0.10,
        availability=0.15,
        interest=0.20,
    ),
    extra_weights={
        "commitment_fit": 0.12,
        "compensation_fit": 0.05,
        "industry_fit": 0.05,
    },
    labels={
        "commitment_fit": "Commitment fit",
        "compensation_fit": "Compensation clarity",
        "industry_fit": "Industry fit",
    },
)

TYPE_CONFIGS = {
    PostType.PROJECT: PROJECT_CONFIG,
    PostType.HACKATHON: HACKATHON_CONFIG,
    PostType.STARTUP: STARTUP_CONFIG,
}

GENERIC_ROLE_TITLES = {"", "teammate", "team member", "team-member"}


def type_config(post_type: str | None) -> TypeConfig:
    """Config for a post type; unknown/legacy values fall back to project."""
    return TYPE_CONFIGS.get(post_type or PostType.PROJECT, PROJECT_CONFIG)


def weights_for(post_type: str | None) -> ScoringWeights:
    return type_config(post_type).base_weights


def component_labels(post_type: str | None) -> dict[str, str]:
    return dict(type_config(post_type).labels)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _choice(value: str | None) -> str:
    return (value or "").strip().lower().replace("-", "_").replace(" ", "_")


def _timeline(value: str | None) -> str:
    return (value or "").strip().lower()


def _today() -> dt.date:
    return dt.date.today()


# --------------------------------------------------------------------------- #
# Component functions
# --------------------------------------------------------------------------- #
def hackathon_timeline_fit(
    candidate: CandidateProfile,
    project: ProjectProfile,
    today: dt.date | None = None,
) -> float:
    """How well the candidate's availability window covers the event."""
    today = today or _today()
    if project.end_date is not None and project.end_date < today:
        return 0.0
    if project.registration_deadline is not None and project.registration_deadline < today:
        return 0.0
    if project.start_date is None or project.end_date is None:
        return NEUTRAL_UNKNOWN

    days = max(1, (project.end_date - project.start_date).days + 1)
    if days <= 3:
        # Weekend/short hackathons fit almost everyone.
        return 1.0

    event_weeks = max(1, math.ceil(days / 7))
    available_weeks = TIMELINE_WEEKS.get(
        _timeline(candidate.availability_timeline), 99
    )
    if available_weeks >= event_weeks:
        return 1.0
    return max(0.3, round(available_weeks / event_weeks, 3))


def team_openness_fit(project: ProjectProfile, role: RoleProfile | None = None) -> float:
    """Prefer posts that still have slots for the candidate."""
    if role is not None and role.slots > 0:
        slots = role.slots
    elif project.roles:
        slots = sum(max(0, item.slots) for item in project.roles)
    else:
        slots = max(0, project.team_size - project.team_filled)

    if slots <= 0:
        return 0.3
    needed = max(1, project.team_size)
    return round(min(1.0, 0.6 + 0.4 * min(1.0, slots / needed)), 3)


def hackathon_experience_fit(candidate: CandidateProfile) -> float:
    return 1.0 if candidate.hackathon_experience else NEUTRAL_UNKNOWN


def startup_commitment_fit(
    candidate: CandidateProfile,
    project: ProjectProfile,
    role: RoleProfile | None = None,
) -> float:
    expected = _choice(role.commitment if role and role.commitment else project.commitment)
    actual = _choice(candidate.startup_commitment)

    if not expected and not actual:
        return NEUTRAL_UNKNOWN
    if not expected or expected == StartupCommitment.FLEXIBLE:
        return 0.85 if actual else 0.7
    if not actual:
        return 0.6
    if actual == expected:
        return 1.0
    if actual == StartupCommitment.FLEXIBLE or expected == StartupCommitment.FLEXIBLE:
        return 0.75
    return 0.35


def startup_compensation_fit(project: ProjectProfile) -> float:
    """Missing compensation is a safety signal, not a neutral value."""
    compensation = _choice(project.compensation)
    if not compensation:
        return 0.0
    return COMPENSATION_FIT.get(compensation, 0.6)


def startup_industry_fit(
    candidate: CandidateProfile, project: ProjectProfile
) -> float:
    industry = (project.industry or "").strip().lower()
    if not industry:
        return NEUTRAL_UNKNOWN

    interests = {_choice(item) for item in candidate.interests}
    if industry in interests:
        return 1.0

    aliases = DOMAIN_ALIASES.get(industry, {industry})
    if any(aliases & DOMAIN_ALIASES.get(item, {item}) for item in interests):
        return 0.7
    if any((skill.category or "").strip().lower() in aliases for skill in candidate.skills):
        return 0.4
    return 0.2


def extra_components(
    candidate: CandidateProfile,
    project: ProjectProfile,
    role: RoleProfile | None = None,
) -> dict[str, float]:
    """Type-specific component values (empty for ordinary projects)."""
    post_type = project.post_type or PostType.PROJECT
    if post_type == PostType.HACKATHON:
        return {
            "timeline_fit": hackathon_timeline_fit(candidate, project),
            "team_fit": team_openness_fit(project, role),
            "experience_fit": hackathon_experience_fit(candidate),
        }
    if post_type == PostType.STARTUP:
        return {
            "commitment_fit": startup_commitment_fit(candidate, project, role),
            "compensation_fit": startup_compensation_fit(project),
            "industry_fit": startup_industry_fit(candidate, project),
        }
    return {}


# --------------------------------------------------------------------------- #
# Score blending
# --------------------------------------------------------------------------- #
def _type_flags(
    extras: dict[str, float],
    project: ProjectProfile,
) -> list[str]:
    flags: list[str] = []
    if project.post_type == PostType.STARTUP:
        if not _choice(project.compensation):
            flags.append("missing_compensation")
        elif _choice(project.compensation) == Compensation.UNPAID:
            flags.append("unpaid_startup")
        if extras.get("commitment_fit", 1.0) < 0.5:
            flags.append("commitment_mismatch")
    if project.post_type == PostType.HACKATHON:
        if project.end_date is not None and project.end_date < _today():
            flags.append("hackathon_expired")
    return flags


def _blend(
    base: MatchScore,
    extras: dict[str, float],
    config: TypeConfig,
    project: ProjectProfile,
) -> MatchScore:
    extra_total = min(0.5, sum(config.extra_weights.get(key, 0.0) for key in extras))
    extra_score = sum(
        extras[key] * config.extra_weights.get(key, 0.0) for key in extras
    )
    blended = base.score * (1.0 - extra_total) + 100.0 * extra_score
    blended, capped = apply_must_have_shortfall(blended, base.must_have_coverage)

    flags = list(base.flags)
    if capped and "must_have_shortfall" not in flags:
        flags.append("must_have_shortfall")
    flags.extend(_type_flags(extras, project))

    components = dict(base.components)
    components.update({key: round(value, 3) for key, value in extras.items()})

    weights = {key: round(value * (1.0 - extra_total), 4) for key, value in base.weights.items()}
    for key in extras:
        weights[key] = round(config.extra_weights.get(key, 0.0), 4)

    return replace(
        base,
        score=round(blended, 1),
        components=components,
        weights=weights,
        flags=tuple(dict.fromkeys(flags)),
    )


def _fallback_role(project: ProjectProfile) -> RoleProfile:
    return RoleProfile(
        title="Team member",
        skills=project.skills,
        commitment=project.commitment,
        slots=max(1, project.team_size - project.team_filled),
    )


def _best(scored: list[tuple[MatchScore, RoleScore]]) -> tuple[MatchScore, RoleScore]:
    best = scored[0]
    for item in scored[1:]:
        if item[1].score > best[1].score:
            best = item
    return best


def _display_best_role(
    best_role: RoleScore, scored: list[tuple[MatchScore, RoleScore]]
) -> RoleScore | None:
    """Hide the synthetic single "Teammate" role from cards and reasons."""
    if len(scored) <= 1 and (best_role.title or "").strip().lower() in GENERIC_ROLE_TITLES:
        return None
    return best_role


def _score_role(
    candidate: CandidateProfile,
    project: ProjectProfile,
    role: RoleProfile,
    config: TypeConfig,
    weights: ScoringWeights | None,
    semantic_similarity: float | None,
    skill_similarity: SkillSimilarity | None,
) -> tuple[MatchScore, RoleScore]:
    role_project = replace(project, skills=role.skills)
    base = score_pair(
        candidate,
        role_project,
        weights=weights or config.base_weights,
        semantic_similarity=semantic_similarity,
        skill_similarity=skill_similarity,
    )
    blended = _blend(base, extra_components(candidate, project, role), config, project)
    role_score = RoleScore(
        id=role.id,
        title=role.title,
        score=blended.score,
        slots=role.slots,
        commitment=role.commitment,
    )
    return blended, role_score


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def score_typed_pair(
    candidate: CandidateProfile,
    project: ProjectProfile,
    weights: ScoringWeights | None = None,
    semantic_similarity: float | None = None,
    skill_similarity: SkillSimilarity | None = None,
) -> MatchScore:
    """Score a pair with type-aware components and the best-fitting role.

    Ordinary projects keep the exact original formula. Their headline score is
    still the whole-project score; role scores are attached for display only so
    existing ranking behaviour and tests do not move.
    """
    post_type = project.post_type or PostType.PROJECT
    if post_type not in TYPE_CONFIGS:
        post_type = PostType.PROJECT
    config = TYPE_CONFIGS[post_type]
    roles = tuple(project.roles)

    if post_type == PostType.PROJECT:
        base = score_pair(
            candidate,
            project,
            weights=weights or config.base_weights,
            semantic_similarity=semantic_similarity,
            skill_similarity=skill_similarity,
        )
        if not roles:
            return replace(base, post_type=post_type)

        scored = [
            _score_role(
                candidate,
                project,
                role,
                config,
                weights,
                semantic_similarity,
                skill_similarity,
            )
            for role in roles
        ]
        _, best_role = _best(scored)
        return replace(
            base,
            post_type=post_type,
            best_role=_display_best_role(best_role, scored),
            role_scores=tuple(score for _, score in scored),
        )

    if not roles:
        roles = (_fallback_role(project),)

    scored = [
        _score_role(
            candidate,
            project,
            role,
            config,
            weights,
            semantic_similarity,
            skill_similarity,
        )
        for role in roles
    ]
    best_result, best_role = _best(scored)
    return replace(
        best_result,
        post_type=post_type,
        best_role=_display_best_role(best_role, scored),
        role_scores=tuple(score for _, score in scored),
    )


# --------------------------------------------------------------------------- #
# Human-readable type-specific reasons
# --------------------------------------------------------------------------- #
def type_reasons(
    result: MatchScore,
    project: ProjectProfile | None = None,
    candidate: CandidateProfile | None = None,
) -> list[str]:
    """Short reasons that only make sense for the post's type."""
    if project is None:
        return []

    reasons: list[str] = []
    if project.post_type == PostType.HACKATHON:
        if "hackathon_expired" in result.flags:
            reasons.append("This hackathon has ended")
        else:
            deadline = project.registration_deadline
            if deadline is not None:
                days = (deadline - _today()).days
                if 0 <= days <= 3:
                    unit = "day" if days == 1 else "days"
                    reasons.append(f"Registration closes in {days} {unit}")
            if result.components.get("timeline_fit", 0.0) >= 0.8:
                reasons.append("The hackathon dates fit your availability")
        if candidate is not None and candidate.hackathon_experience:
            reasons.append("You have hackathon experience")
        if result.components.get("team_fit", 1.0) < 0.5:
            reasons.append("This team has few open slots")

    elif project.post_type == PostType.STARTUP:
        if "missing_compensation" in result.flags:
            reasons.append("Compensation is not specified — ask before committing")
        else:
            label = COMPENSATION_LABELS.get(_choice(project.compensation))
            if label:
                reasons.append(f"Compensation: {label}")
        commitment = result.components.get("commitment_fit", 1.0)
        if commitment >= 0.8:
            reasons.append("Your startup commitment matches this team")
        elif commitment < 0.5:
            reasons.append("This team expects a different commitment")
        if result.components.get("industry_fit", 0.0) >= 0.7:
            reasons.append("Your interests align with this startup's industry")

    return reasons

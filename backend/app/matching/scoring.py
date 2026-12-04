"""Deterministic, explainable match scoring (step 2).

    score = 100 * (
        0.40 * must_have_coverage
      + 0.20 * semantic_similarity
      + 0.15 * nice_to_have_coverage
      + 0.15 * availability_fit
      + 0.10 * interest_fit
    )

Every input is a plain dataclass: no ORM, no network, no LLM. That keeps the
function unit-testable, lets step 4 adapt database rows into profiles, and
leaves the door open for a learned re-ranker later.

Fairness: the profiles deliberately contain no name, email, gender, college,
photo or writing-style signal. Only skills, availability, interests and the
text of descriptions (used solely for semantic similarity) are scored.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from ..models import Priority, Proficiency
from .baseline import apply_new_user_baseline, evidence_points
from .config import (
    DEFAULT_WEIGHTS,
    HOURS_WEIGHT,
    MIN_PROFICIENCY_FACTOR,
    NEUTRAL_UNKNOWN,
    RELATED_PARTIAL,
    RELATED_SIMILARITY_MIN,
    SCORE_VERSION,
    TIMELINE_WEIGHT,
    ScoringWeights,
)
from .hard_rules import apply_must_have_shortfall
from .legacy import DOMAIN_ALIASES, TIMELINE_WEEKS
from .similarity import lexical_similarity

SkillStatus = Literal["matched", "partial", "related", "missing"]

# A function that returns similarity in [0, 1] for two skill names.
SkillSimilarity = Callable[[str, str], float]


# --------------------------------------------------------------------------- #
# Inputs
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class CandidateSkill:
    name: str
    category: str = ""
    proficiency: str = Proficiency.INTERMEDIATE
    wants_to_learn: bool = False
    related: tuple[str, ...] = ()
    source: str = "user"        # "user" edits override "ai" extraction
    confidence: float = 1.0     # used by step 5 to drop low-confidence rows


@dataclass(frozen=True)
class RequiredSkill:
    name: str
    category: str = ""
    priority: str = Priority.MUST
    min_proficiency: str = Proficiency.INTERMEDIATE
    related: tuple[str, ...] = ()


@dataclass(frozen=True)
class CandidateProfile:
    skills: tuple[CandidateSkill, ...] = ()
    availability_hours: int = 0          # 0 = not stated -> neutral
    availability_timeline: str = "flexible"
    interests: tuple[str, ...] = ()
    text: str = ""                       # bio + past-project text (contact-scrubbed)
    evidence: int | None = None          # override for the new-user baseline
    # Type-aware preferences (step 5); empty defaults keep old callers intact.
    open_to: tuple[str, ...] = ()
    startup_commitment: str = ""
    hackathon_experience: bool = False


@dataclass(frozen=True)
class RoleProfile:
    """One open role on a post, with its own requirements."""

    title: str
    skills: tuple["RequiredSkill", ...] = ()
    commitment: str = ""
    slots: int = 1
    id: int | None = None


@dataclass(frozen=True)
class ProjectProfile:
    skills: tuple[RequiredSkill, ...] = ()
    hours_per_week: int = 5
    domain: str = ""
    deadline_days: int | None = None      # days until the deadline
    text: str = ""                        # description + required skill names
    status: str = "open"
    team_size: int = 1
    team_filled: int = 0
    # Type-aware fields (step 5); defaults preserve project scoring.
    post_type: str = "project"
    roles: tuple[RoleProfile, ...] = ()
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    registration_deadline: dt.date | None = None
    commitment: str = ""
    compensation: str = ""
    industry: str = ""
    max_team_size: int | None = None
    mode: str = "either"
    stage: str = ""


# --------------------------------------------------------------------------- #
# Outputs
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class SkillMatch:
    name: str
    priority: str
    status: SkillStatus
    coverage: float
    have: str | None
    need: str
    via: str | None = None

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "priority": self.priority,
            "status": self.status,
            "coverage": round(self.coverage, 3),
            "have": self.have,
            "need": self.need,
            "via": self.via,
        }


@dataclass(frozen=True)
class RoleScore:
    """Score for one role, used to show the best-fitting role on a post."""

    title: str
    score: float
    slots: int = 1
    commitment: str = ""
    id: int | None = None

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "score": round(self.score, 1),
            "slots": self.slots,
            "commitment": self.commitment,
        }


@dataclass(frozen=True)
class MatchScore:
    score: float
    components: dict[str, float]
    weights: dict[str, float]
    matched: tuple[SkillMatch, ...]
    partial: tuple[SkillMatch, ...]
    related: tuple[SkillMatch, ...]
    missing: tuple[SkillMatch, ...]
    must_have_coverage: float
    nice_to_have_coverage: float
    semantic_similarity: float
    availability_fit: float
    interest_fit: float
    flags: tuple[str, ...] = ()
    version: str = SCORE_VERSION
    post_type: str = "project"
    best_role: RoleScore | None = None
    role_scores: tuple[RoleScore, ...] = ()

    @property
    def matched_skills(self) -> list[str]:
        return [m.name for m in self.matched]

    @property
    def missing_skills(self) -> list[str]:
        return [m.name for m in self.missing]

    def as_dict(self) -> dict:
        return {
            "score": self.score,
            "components": self.components,
            "weights": self.weights,
            "must_have_coverage": self.must_have_coverage,
            "nice_to_have_coverage": self.nice_to_have_coverage,
            "semantic_similarity": self.semantic_similarity,
            "availability_fit": self.availability_fit,
            "interest_fit": self.interest_fit,
            "matched": [m.as_dict() for m in self.matched],
            "partial": [m.as_dict() for m in self.partial],
            "related": [m.as_dict() for m in self.related],
            "missing": [m.as_dict() for m in self.missing],
            "matched_skills": self.matched_skills,
            "missing_skills": self.missing_skills,
            "flags": list(self.flags),
            "version": self.version,
            "post_type": self.post_type,
            "best_role": self.best_role.as_dict() if self.best_role else None,
            "role_scores": [role.as_dict() for role in self.role_scores],
        }


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _prof_value(level: str | None) -> int:
    return Proficiency.VALUE.get(level or "", 1)


def proficiency_coverage(have: str | None, need: str | None) -> float:
    """1.0 at or above the bar, proportional below it (never 0 for a real skill)."""
    have_v = _prof_value(have)
    need_v = max(1, _prof_value(need))
    if have_v >= need_v:
        return 1.0
    return max(MIN_PROFICIENCY_FACTOR, have_v / need_v)


def _name_key(name: str) -> str:
    return " ".join((name or "").strip().lower().split())


def _candidate_index(candidate: CandidateProfile) -> dict[str, CandidateSkill]:
    """Canonical name -> best row. User edits beat AI rows; higher level wins."""
    chosen: dict[str, CandidateSkill] = {}
    for skill in candidate.skills:
        if not skill.name:
            continue
        key = _name_key(skill.name)
        current = chosen.get(key)
        if current is None:
            chosen[key] = skill
            continue
        user_beats_ai = current.source == "ai" and skill.source == "user"
        stronger = _prof_value(skill.proficiency) > _prof_value(current.proficiency)
        if user_beats_ai or (current.source != "user" and stronger) or (
            (skill.source == current.source) and stronger
        ):
            chosen[key] = skill
    return chosen


def _best_related(
    requirement: RequiredSkill,
    candidates: Iterable[CandidateSkill],
    skill_similarity: SkillSimilarity | None,
) -> tuple[CandidateSkill, float] | None:
    """Best related-skill credit for a requirement, or ``None``.

    Order of preference: explicitly linked skills, shared category, then name
    similarity from the injected function (embeddings in step 3).
    """
    req_key = _name_key(requirement.name)
    req_related = {_name_key(n) for n in requirement.related}
    best: tuple[CandidateSkill, float] | None = None

    for other in candidates:
        other_key = _name_key(other.name)
        if other_key == req_key:
            continue
        scale = 0.0
        if other_key in req_related or req_key in {_name_key(n) for n in other.related}:
            scale = 1.0
        elif (
            requirement.category
            and other.category
            and requirement.category.strip().lower() == other.category.strip().lower()
        ):
            scale = 1.0
        elif skill_similarity is not None:
            similarity = skill_similarity(requirement.name, other.name)
            if similarity >= RELATED_SIMILARITY_MIN:
                scale = similarity
        if scale <= 0:
            continue
        coverage = RELATED_PARTIAL * scale * proficiency_coverage(
            other.proficiency, requirement.min_proficiency
        )
        if best is None or coverage > best[1]:
            best = (other, scale)
    return best


def _coverage_of(
    requirement: RequiredSkill,
    index: dict[str, CandidateSkill],
    skill_similarity: SkillSimilarity | None,
) -> SkillMatch:
    direct = index.get(_name_key(requirement.name))
    if direct is not None:
        coverage = proficiency_coverage(direct.proficiency, requirement.min_proficiency)
        status: SkillStatus = "matched" if coverage >= 0.999 else "partial"
        return SkillMatch(
            name=requirement.name,
            priority=requirement.priority,
            status=status,
            coverage=coverage,
            have=direct.proficiency,
            need=requirement.min_proficiency,
        )

    related = _best_related(requirement, index.values(), skill_similarity)
    if related is not None:
        other, scale = related
        coverage = RELATED_PARTIAL * scale * proficiency_coverage(
            other.proficiency, requirement.min_proficiency
        )
        return SkillMatch(
            name=requirement.name,
            priority=requirement.priority,
            status="related",
            coverage=coverage,
            have=other.proficiency,
            need=requirement.min_proficiency,
            via=other.name,
        )

    return SkillMatch(
        name=requirement.name,
        priority=requirement.priority,
        status="missing",
        coverage=0.0,
        have=None,
        need=requirement.min_proficiency,
    )


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 1.0


def match_skills(
    candidate: CandidateProfile,
    project: ProjectProfile,
    skill_similarity: SkillSimilarity | None = None,
) -> tuple[SkillMatch, ...]:
    """Coverage for every requirement, in project order."""
    index = _candidate_index(candidate)
    return tuple(
        _coverage_of(requirement, index, skill_similarity)
        for requirement in project.skills
    )


def availability_fit(candidate: CandidateProfile, project: ProjectProfile) -> float:
    """Weekly-hours overlap + timeline fit (0..1)."""
    if project.hours_per_week <= 0:
        hours = 1.0
    elif candidate.availability_hours <= 0:
        hours = NEUTRAL_UNKNOWN  # "not stated" is neutral, not zero
    else:
        hours = min(1.0, candidate.availability_hours / project.hours_per_week)

    timeline = 1.0
    if project.deadline_days is not None and project.deadline_days > 0:
        user_weeks = TIMELINE_WEEKS.get(
            (candidate.availability_timeline or "flexible").strip().lower(), 99
        )
        project_weeks = max(1, project.deadline_days // 7)
        if user_weeks < project_weeks:
            timeline = max(0.4, user_weeks / project_weeks)

    return HOURS_WEIGHT * hours + TIMELINE_WEIGHT * timeline


def _norm_domain(value: str) -> str:
    return (value or "").strip().lower()


def interest_fit(candidate: CandidateProfile, project: ProjectProfile) -> float:
    """Domain overlap between the candidate's stated interests and the project."""
    project_domain = _norm_domain(project.domain)
    if not project_domain:
        return NEUTRAL_UNKNOWN

    interests = {_norm_domain(i) for i in candidate.interests}
    if project_domain in interests:
        return 1.0

    project_aliases = DOMAIN_ALIASES.get(project_domain, {project_domain})
    for interest in interests:
        if project_aliases & DOMAIN_ALIASES.get(interest, {interest}):
            return 0.7

    for skill in candidate.skills:
        if _norm_domain(skill.category) in project_aliases:
            return 0.4
    return 0.0


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def score_pair(
    candidate: CandidateProfile,
    project: ProjectProfile,
    weights: ScoringWeights | None = None,
    semantic_similarity: float | None = None,
    skill_similarity: SkillSimilarity | None = None,
) -> MatchScore:
    """Score one candidate/project pair and return the full breakdown.

    ``semantic_similarity`` is supplied by the embedding step; when omitted a
    deterministic lexical fallback is used so the engine never depends on the
    model being downloaded.
    """
    w = (weights or DEFAULT_WEIGHTS).normalized()
    flags: list[str] = []

    matches = match_skills(candidate, project, skill_similarity)
    must = [m for m in matches if m.priority == Priority.MUST]
    nice = [m for m in matches if m.priority != Priority.MUST]

    if not must:
        flags.append("no_must_skills")
    if not nice:
        flags.append("no_nice_skills")

    must_coverage = _mean([m.coverage for m in must])
    nice_coverage = _mean([m.coverage for m in nice])

    semantic = (
        max(0.0, min(1.0, semantic_similarity))
        if semantic_similarity is not None
        else lexical_similarity(candidate.text, project.text)
    )
    availability = availability_fit(candidate, project)
    interest = interest_fit(candidate, project)

    raw = (
        w.must_have * must_coverage
        + w.semantic * semantic
        + w.nice_to_have * nice_coverage
        + w.availability * availability
        + w.interest * interest
    )
    score = 100.0 * raw

    # Fairness first: a thin profile is pulled toward 50 ...
    if candidate.evidence is None:
        evidence = evidence_points(
            skill_count=len(candidate.skills),
            proof_count=0,
            bio_chars=len(candidate.text or ""),
        )
    else:
        evidence = candidate.evidence
    score, shrink = apply_new_user_baseline(score, evidence)
    if shrink < 1.0:
        flags.append("new_user_baseline")

    # ... but the hard rule still wins: missing most must-haves is capped.
    score, capped = apply_must_have_shortfall(score, must_coverage)
    if capped:
        flags.append("must_have_shortfall")

    combined_skill = (
        (w.must_have * must_coverage + w.nice_to_have * nice_coverage)
        / (w.must_have + w.nice_to_have)
        if (w.must_have + w.nice_to_have) > 0
        else 0.0
    )

    return MatchScore(
        score=round(score, 1),
        components={
            "must_have": round(must_coverage, 3),
            "semantic": round(semantic, 3),
            "nice_to_have": round(nice_coverage, 3),
            "availability": round(availability, 3),
            "interest": round(interest, 3),
            "skill": round(combined_skill, 3),
        },
        weights=w.as_dict(),
        matched=tuple(m for m in matches if m.status == "matched"),
        partial=tuple(m for m in matches if m.status == "partial"),
        related=tuple(m for m in matches if m.status == "related"),
        missing=tuple(m for m in matches if m.status == "missing"),
        must_have_coverage=round(must_coverage, 3),
        nice_to_have_coverage=round(nice_coverage, 3),
        semantic_similarity=round(semantic, 3),
        availability_fit=round(availability, 3),
        interest_fit=round(interest, 3),
        flags=tuple(flags),
        version=SCORE_VERSION,
        post_type=project.post_type or "project",
    )

"""Deterministic, breakdown-consistent reasons (step 4, extended by step 7).

Never invent a skill: every sentence is derived from the ``MatchScore`` that
was just computed. The LLM explanation step may rephrase these later, but the
stored breakdown and these reasons always agree.
"""
from __future__ import annotations

from .scoring import CandidateProfile, MatchScore, ProjectProfile

MAX_REASONS = 6
MAX_MISSING_REASONS = 2


def learning_coverage(
    candidate: CandidateProfile | None,
    project: ProjectProfile | None,
) -> float:
    """Share of requirements the candidate explicitly wants to learn."""
    if candidate is None or project is None or not project.skills:
        return 0.0
    wanted = {
        skill.name.strip().lower()
        for skill in candidate.skills
        if skill.wants_to_learn and skill.name
    }
    if not wanted:
        return 0.0
    hits = sum(
        1 for requirement in project.skills if requirement.name.strip().lower() in wanted
    )
    return round(hits / len(project.skills), 3)


def build_reasons(
    result: MatchScore,
    candidate: CandidateProfile | None = None,
    project: ProjectProfile | None = None,
) -> list[str]:
    """2-6 short sentences that explain the number, derived only from it."""
    reasons: list[str] = []

    if result.best_role is not None and result.best_role.title:
        reasons.append(f"Best fit: {result.best_role.title}")

    # Type-specific context comes before skill detail so safety information is
    # never pushed out by a long skill list.
    from .type_config import type_reasons

    reasons.extend(type_reasons(result, project, candidate))

    for match in result.matched:
        reasons.append(f"Matches {match.priority}-have skill {match.name}")
    for match in result.related:
        reasons.append(f"Related skill {match.via} covers part of {match.name}")
    for match in result.partial:
        reasons.append(
            f"Knows {match.name} at {match.have} level ({match.need} preferred)"
        )

    if result.availability_fit >= 0.8:
        reasons.append("Your weekly availability fits this project")
    elif result.availability_fit < 0.5:
        reasons.append("Your weekly availability is tight for this project")

    if result.interest_fit >= 0.7:
        reasons.append("Your interests overlap with this project's domain")
    elif result.interest_fit == 0.0:
        reasons.append("This project is outside your stated interests")

    for match in result.missing[:MAX_MISSING_REASONS]:
        reasons.append(f"Still missing {match.name}")

    if "must_have_shortfall" in result.flags:
        reasons.append("Missing most must-have skills")

    # Preserve order, drop duplicates, keep the list short enough to read.
    unique = list(dict.fromkeys(reasons))
    return unique[:MAX_REASONS]


def matched_skill_ids(
    result: MatchScore, skill_ids: dict[str, int] | None = None
) -> list[int]:
    """Project skill ids covered by a direct, partial or related match."""
    if not skill_ids:
        return []
    names = [
        match.name
        for group in (result.matched, result.partial, result.related)
        for match in group
    ]
    return [skill_ids[name] for name in names if name in skill_ids]


def public_breakdown(payload: dict | None) -> dict:
    """The breakdown fields the API exposes next to each suggestion (step 6).

    Stored rows already carry the full ``MatchScore.as_dict()`` payload; the
    routers only need the human-facing parts, so this keeps the response shape
    stable when a legacy (non-AI) row has no breakdown at all.
    """
    data = payload or {}
    return {
        "weights": data.get("weights") or {},
        "matched": data.get("matched") or [],
        "partial": data.get("partial") or [],
        "related": data.get("related") or [],
        "missing": data.get("missing") or [],
        "flags": data.get("flags") or [],
        "matched_skills": data.get("matched_skills") or [],
        "missing_skills": data.get("missing_skills") or [],
        "post_type": data.get("post_type") or "project",
        "best_role": data.get("best_role"),
        "role_scores": data.get("role_scores") or [],
    }


def breakdown_payload(
    result: MatchScore,
    skill_ids: dict[str, int] | None = None,
    candidate: CandidateProfile | None = None,
    project: ProjectProfile | None = None,
) -> dict:
    """The JSON stored in ``match_scores.breakdown_json``.

    Includes the step-2 breakdown plus reasons and the legacy component keys the
    current UI reads. ``reputation`` is fixed at 0 because the AI engine does not
    use it; step 6 replaces the old labels with the new sub-scores.
    """
    payload = result.as_dict()
    components = dict(payload.get("components") or {})
    components["learning"] = learning_coverage(candidate, project)
    components["reputation"] = 0.0
    payload["components"] = components
    payload["reasons"] = build_reasons(result, candidate, project)
    payload["matched_skill_ids"] = matched_skill_ids(result, skill_ids)
    return payload

"""Compatibility scoring engine (SRS section 7).

score = 100 x (w1*skill + w2*availability + w3*interest + w4*learning + w5*reputation)

Design constraints:
  * Weights are configurable (FR-4.2 / NFR-18) via settings.
  * Must-have skills outweigh nice-to-have skills (FR-4.3).
  * Related skills earn partial credit (FR-4.4).
  * Hard filters per section 7.2: closed/full projects never suggested,
    candidates missing most must-haves rank at the bottom / are filtered,
    already-swiped projects excluded.
  * The module is deliberately free of FastAPI / web imports so the engine
    can be improved independently (NFR-17).
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (
    Priority,
    Proficiency,
    Project,
    ProjectSkill,
    ProjectStatus,
    Skill,
    Swipe,
    User,
    UserSkill,
)

settings = get_settings()

MUST_WEIGHT = 2.0        # FR-4.3: must-have carries more weight
NICE_WEIGHT = 1.0
RELATED_PARTIAL = 0.6    # FR-4.4: related skill earns partial credit
NEUTRAL_REPUTATION = 0.6 # section 7.1: neutral value for new users

TIMELINE_WEEKS = {       # user availability timeline -> weeks of commitment
    "asap": 1,
    "1-2 weeks": 2,
    "1 month": 4,
    "1-3 months": 12,
    "flexible": 99,
}

# Domain <-> interest vocabulary (interest component)
DOMAIN_ALIASES = {
    "ai": {"ai", "machine learning", "ml", "data science", "nlp", "computer vision"},
    "web": {"web", "frontend", "backend", "fullstack", "full stack"},
    "fintech": {"fintech", "finance", "blockchain"},
    "health": {"health", "healthcare", "medtech", "bio"},
    "mobile": {"mobile", "android", "ios", "app"},
    "design": {"design", "ux", "ui"},
}


def _norm_domain(value: str) -> str:
    return (value or "").strip().lower()


def _related_names(skill: Skill) -> set[str]:
    """Names of skills related to this one (same category + declared links)."""
    return {skill.category.strip().lower()} if skill.category else set()


def _prof_value(level: str) -> int:
    return Proficiency.VALUE.get(level, 1)


# --------------------------------------------------------------------------- #
# Component scores (each normalised 0..1)
# --------------------------------------------------------------------------- #
def skill_component(
    candidate: User,
    project: Project,
    db: Session,
) -> tuple[float, list[str], float]:
    """Weighted share of the project's required skills the candidate covers.

    Returns (score, reason strings, must_have_coverage) where must_have_coverage
    is the fraction of must-have skills covered (used by the hard filter).
    """
    if not project.skills:
        return 0.6, [], 1.0  # no requirements declared -> neutral

    user_skills: dict[int, UserSkill] = {
        us.skill_id: us for us in candidate.skills
    }
    # Index all skills for related/category lookups
    all_skills: dict[int, Skill] = {
        s.id: s for s in db.execute(select(Skill)).scalars()
    }

    total_weight = 0.0
    earned = 0.0
    must_total = 0
    must_covered = 0
    reasons: list[str] = []

    for ps in project.skills:
        skill = all_skills.get(ps.skill_id)
        if skill is None:
            continue
        weight = MUST_WEIGHT if ps.priority == Priority.MUST else NICE_WEIGHT
        total_weight += weight
        if ps.priority == Priority.MUST:
            must_total += 1

        user_skill = user_skills.get(ps.skill_id)
        coverage = 0.0

        if user_skill is not None:
            have = _prof_value(user_skill.proficiency)
            need = _prof_value(ps.min_proficiency)
            coverage = 1.0 if have >= need else max(0.3, have / need)
            if coverage >= 1.0:
                reasons.append(
                    f"Matches {ps.priority}-have skill {skill.name}"
                    + f" ({user_skill.proficiency})"
                )
            else:
                reasons.append(
                    f"Partial {ps.priority}-have skill {skill.name} "
                    f"(have {user_skill.proficiency}, need {ps.min_proficiency})"
                )
        else:
            # FR-4.4: related skills earn partial credit (React <-> frontend dev)
            for other in all_skills.values():
                if other.id == ps.skill_id:
                    continue
                linked = ps.skill_id in (other.related_skill_ids or [])
                same_category = (
                    other.category
                    and skill.category
                    and other.category.strip().lower() == skill.category.strip().lower()
                )
                related_user_skill = user_skills.get(other.id)
                if related_user_skill is not None and (linked or same_category):
                    have = _prof_value(related_user_skill.proficiency)
                    need = _prof_value(ps.min_proficiency)
                    proficiency_factor = 1.0 if have >= need else have / need
                    coverage = RELATED_PARTIAL * proficiency_factor
                    reasons.append(
                        f"Related skill {other.name} covers part of {skill.name}"
                    )
                    break

        if ps.priority == Priority.MUST and coverage >= 0.5:
            must_covered += 1

        earned += weight * coverage

    score = earned / total_weight if total_weight else 0.0
    must_ratio = (must_covered / must_total) if must_total else 1.0
    return score, reasons, must_ratio


def availability_component(candidate: User, project: Project) -> tuple[float, list[str]]:
    """How closely the candidate's weekly hours / timeline match the project."""
    reasons: list[str] = []
    if project.hours_per_week <= 0:
        return 1.0, reasons

    hours_score = min(1.0, candidate.availability_hours / project.hours_per_week)
    if candidate.availability_hours >= project.hours_per_week:
        reasons.append(
            f"Availability overlap: project needs {project.hours_per_week}h/week, "
            f"you have {candidate.availability_hours}h/week"
        )
    elif candidate.availability_hours > 0:
        reasons.append(
            f"Partial availability: {candidate.availability_hours}h of "
            f"{project.hours_per_week}h/week needed"
        )

    # Timeline fit: candidate's stated horizon vs time until deadline
    timeline_score = 1.0
    user_weeks = TIMELINE_WEEKS.get(
        (candidate.availability_timeline or "flexible").lower(), 99
    )
    if project.deadline:
        days_left = (project.deadline - dt.date.today()).days
        project_weeks = max(1, days_left // 7) if days_left > 0 else 1
        if user_weeks < project_weeks:
            timeline_score = max(0.4, user_weeks / project_weeks)
            reasons.append(
                f"Timeline tight: your horizon is shorter than the "
                f"{project_weeks} weeks until the deadline"
            )

    return 0.75 * hours_score + 0.25 * timeline_score, reasons


def interest_component(candidate: User, project: Project) -> tuple[float, list[str]]:
    """Overlap between the candidate's interest domains and the project domain."""
    reasons: list[str] = []
    project_domain = _norm_domain(project.domain)
    if not project_domain:
        return 0.5, reasons

    candidate_interests = {_norm_domain(i) for i in (candidate.interests or [])}
    if project_domain in candidate_interests:
        reasons.append(f"Same domain interest: {project.domain}")
        return 1.0, reasons

    project_aliases = DOMAIN_ALIASES.get(project_domain, {project_domain})
    for interest in candidate_interests:
        aliases = DOMAIN_ALIASES.get(interest, {interest})
        if project_aliases & aliases:
            reasons.append(f"Related domain interest: {project.domain}")
            return 0.7, reasons

    # Fallback: candidate skills in the same domain area
    for us in candidate.skills:
        if us.skill and _norm_domain(us.skill.category) in project_aliases:
            reasons.append(f"Skills align with {project.domain} domain")
            return 0.4, reasons

    return 0.0, reasons


def learning_component(candidate: User, project: Project) -> tuple[float, list[str]]:
    """Credit when the candidate wants to learn a missing nice-to-have skill."""
    reasons: list[str] = []
    nice_skills = [ps for ps in project.skills if ps.priority == Priority.NICE]
    if not nice_skills:
        return 0.0, reasons

    user_skill_ids = {us.skill_id for us in candidate.skills}
    missing = [ps for ps in nice_skills if ps.skill_id not in user_skill_ids]
    if not missing:
        return 0.0, reasons

    wanted_ids = {
        us.skill_id for us in candidate.skills if us.wants_to_learn
    }
    wanted_missing = [
        ps for ps in missing
        if ps.skill_id in wanted_ids
        or any(
            us.wants_to_learn
            and us.skill
            and ps.skill
            and (
                us.skill.category.strip().lower() == ps.skill.category.strip().lower()
                or ps.skill_id in (us.skill.related_skill_ids or [])
            )
            for us in candidate.skills
        )
    ]
    if wanted_missing:
        names = ", ".join(ps.skill.name for ps in wanted_missing if ps.skill)
        reasons.append(f"Wants to learn: {names}")
        return len(wanted_missing) / len(missing), reasons
    return 0.0, reasons


def reputation_component(candidate: User) -> tuple[float, list[str]]:
    """Aggregate ratings + response rate; neutral for new users (section 7.1)."""
    if candidate.reputation is None:
        return NEUTRAL_REPUTATION, []
    # reputation is stored on a 0..5 scale (0.6 neutral on 0..1 scale maps here)
    rep = candidate.reputation
    if rep <= 1.0:  # normalised 0..1 form (new users default 0.6)
        rep_score = rep
    else:
        rep_score = min(1.0, rep / 5.0)
    score = 0.7 * rep_score + 0.3 * candidate.response_rate
    return score, []


# --------------------------------------------------------------------------- #
# Hard filters (section 7.2)
# --------------------------------------------------------------------------- #
def is_project_open(project: Project) -> bool:
    return project.status == ProjectStatus.OPEN


def passes_hard_filters(
    candidate: User,
    project: Project,
    db: Session,
    must_ratio: float | None = None,
) -> bool:
    if not is_project_open(project):
        return False  # closed or full projects are never suggested
    if must_ratio is None:
        _, _, must_ratio = skill_component(candidate, project, db)
    if must_ratio < 0.5:
        return False  # missing most must-have skills -> filtered out
    already = db.execute(
        select(Swipe).where(
            Swipe.user_id == candidate.id, Swipe.project_id == project.id
        )
    ).first()
    return already is None  # users who swiped do not see the project again


# --------------------------------------------------------------------------- #
# Main entry point
# --------------------------------------------------------------------------- #
def score_match(
    candidate: User,
    project: Project,
    db: Session,
    weights: dict[str, float] | None = None,
) -> dict:
    """Return a full match score breakdown for one candidate/project pair."""
    w = weights or {
        "skill": settings.w_skill,
        "availability": settings.w_availability,
        "interest": settings.w_interest,
        "learning": settings.w_learning,
        "reputation": settings.w_reputation,
    }

    skill_score, skill_reasons, must_ratio = skill_component(candidate, project, db)
    avail_score, avail_reasons = availability_component(candidate, project)
    interest_score, interest_reasons = interest_component(candidate, project)
    learn_score, learn_reasons = learning_component(candidate, project)
    rep_score, rep_reasons = reputation_component(candidate)

    raw = (
        w["skill"] * skill_score
        + w["availability"] * avail_score
        + w["interest"] * interest_score
        + w["learning"] * learn_score
        + w["reputation"] * rep_score
    )
    score = round(100 * raw, 1)

    # Section 8: give new projects exposure so early activity does not dominate
    age_hours = 0.0
    if project.created_at:
        created = project.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=dt.timezone.utc)
        age_hours = (dt.datetime.now(dt.timezone.utc) - created).total_seconds() / 3600
    exposure_boost = 4.0 if age_hours <= 72 else 0.0
    final_score = min(100.0, score + exposure_boost)

    reasons = skill_reasons + avail_reasons + interest_reasons + learn_reasons + rep_reasons

    return {
        "score": final_score,
        "components": {
            "skill": round(skill_score, 3),
            "availability": round(avail_score, 3),
            "interest": round(interest_score, 3),
            "learning": round(learn_score, 3),
            "reputation": round(rep_score, 3),
        },
        "must_have_coverage": round(must_ratio, 3),
        "reasons": reasons[:6],
        "weights": w,
    }


def rank_projects_for_candidate(
    candidate: User,
    projects: list[Project],
    db: Session,
) -> list[dict]:
    """FR-4.6: ranked suggestions with hard filters applied."""
    results = []
    for project in projects:
        if not is_project_open(project):
            continue
        if project.owner_id == candidate.id:
            continue  # never show someone their own project (mirrors candidate ranking)
        result = score_match(candidate, project, db)
        if result["must_have_coverage"] < 0.5:
            continue  # hard filter (section 7.2)
        if db.execute(
            select(Swipe).where(
                Swipe.user_id == candidate.id, Swipe.project_id == project.id
            )
        ).first():
            continue
        results.append({"project": project, **result})
    results.sort(key=lambda r: r["score"], reverse=True)
    return results


def rank_candidates_for_project(
    project: Project,
    candidates: list[User],
    db: Session,
) -> list[dict]:
    """FR-4.7: ranked candidate list for an owner's project."""
    results = []
    for candidate in candidates:
        if candidate.id == project.owner_id:
            continue
        result = score_match(candidate, project, db)
        results.append({"user": candidate, **result})
    results.sort(key=lambda r: r["score"], reverse=True)
    return results

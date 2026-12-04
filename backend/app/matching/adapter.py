"""Adapt ORM rows into the pure scoring dataclasses, and build their text."""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Match, MatchStatus, Project, Skill, User
from .baseline import evidence_points
from .features import build_project_text, build_user_text
from .scoring import (
    CandidateProfile,
    CandidateSkill,
    ProjectProfile,
    RequiredSkill,
    RoleProfile,
)


def skill_name_map(db: Session) -> dict[int, str]:
    """id -> canonical name for related-skill lookups."""
    return {skill.id: skill.name for skill in db.execute(select(Skill)).scalars()}


def _related_names(
    related_ids: Iterable[int] | None, names: dict[int, str]
) -> tuple[str, ...]:
    return tuple(names[skill_id] for skill_id in (related_ids or ()) if skill_id in names)


def candidate_skills(
    user: User, names: dict[int, str] | None = None
) -> tuple[CandidateSkill, ...]:
    names = names or {}
    out: list[CandidateSkill] = []
    for user_skill in user.skills:
        skill = user_skill.skill
        if skill is None:
            continue
        out.append(
            CandidateSkill(
                name=skill.name,
                category=skill.category or "",
                proficiency=user_skill.proficiency,
                wants_to_learn=user_skill.wants_to_learn,
                related=_related_names(skill.related_skill_ids, names),
                source="user",
            )
        )
    return tuple(out)


def project_skills(
    project: Project, names: dict[int, str] | None = None
) -> tuple[RequiredSkill, ...]:
    names = names or {}
    out: list[RequiredSkill] = []
    for requirement in project.skills:
        skill = requirement.skill
        if skill is None:
            continue
        out.append(
            RequiredSkill(
                name=skill.name,
                category=skill.category or "",
                priority=requirement.priority,
                min_proficiency=requirement.min_proficiency,
                related=_related_names(skill.related_skill_ids, names),
            )
        )
    return tuple(out)


def _requirement(skill, priority: str, min_proficiency: str, names: dict[int, str]) -> RequiredSkill:
    return RequiredSkill(
        name=skill.name,
        category=skill.category or "",
        priority=priority,
        min_proficiency=min_proficiency,
        related=_related_names(skill.related_skill_ids, names),
    )


def project_roles(
    project: Project, names: dict[int, str] | None = None
) -> tuple[RoleProfile, ...]:
    """Role profiles ordered predictably so role ties break the same way."""
    names = names or {}
    roles = [
        role
        for role in (project.roles or [])
        if role is not None
    ]
    roles.sort(key=lambda role: (role.id is None, role.id or 0, role.title or ""))
    out: list[RoleProfile] = []
    for role in roles:
        skills: list[RequiredSkill] = []
        for requirement in role.skills:
            skill = requirement.skill
            if skill is None:
                continue
            skills.append(
                _requirement(
                    skill, requirement.priority, requirement.min_proficiency, names
                )
            )
        out.append(
            RoleProfile(
                id=role.id,
                title=role.title or "Team member",
                skills=tuple(skills),
                commitment=role.commitment or "",
                slots=max(0, role.slots or 0),
            )
        )
    return tuple(out)


def user_text(user: User) -> str:
    return build_user_text(
        [user_skill.skill.name for user_skill in user.skills if user_skill.skill],
        bio=user.bio or "",
        proof_titles=[proof.title for proof in user.proof_links if proof.title],
    )


def project_text(project: Project) -> str:
    return build_project_text(
        [requirement.skill.name for requirement in project.skills if requirement.skill],
        description=project.description or "",
        pitch=project.pitch or "",
    )


def team_filled(db: Session, project: Project) -> int:
    return int(
        db.execute(
            select(func.count(Match.id)).where(
                Match.project_id == project.id,
                Match.status == MatchStatus.TEAMMATE,
            )
        ).scalar_one()
    )


def candidate_profile(
    user: User,
    db: Session | None = None,
    names: dict[int, str] | None = None,
) -> CandidateProfile:
    skills = candidate_skills(user, names)
    bio = user.bio or ""
    proof_count = len([p for p in user.proof_links if p.title])
    return CandidateProfile(
        skills=skills,
        availability_hours=user.availability_hours or 0,
        availability_timeline=user.availability_timeline or "flexible",
        interests=tuple(user.interests or ()),
        text=user_text(user),
        evidence=evidence_points(len(skills), proof_count, len(bio)),
        open_to=tuple(user.open_to or ()),
        startup_commitment=user.startup_commitment or "",
        hackathon_experience=bool(user.hackathon_experience),
    )


def project_profile(
    project: Project,
    db: Session | None = None,
    names: dict[int, str] | None = None,
) -> ProjectProfile:
    filled = team_filled(db, project) if db is not None else 0
    days = None
    if project.deadline is not None:
        days = (project.deadline - dt.date.today()).days
    return ProjectProfile(
        skills=project_skills(project, names),
        hours_per_week=project.hours_per_week or 0,
        domain=project.domain or "",
        deadline_days=days,
        text=project_text(project),
        status=project.status,
        team_size=project.team_size or 1,
        team_filled=filled,
        post_type=project.post_type or "project",
        roles=project_roles(project, names),
        start_date=project.start_date,
        end_date=project.end_date,
        registration_deadline=project.registration_deadline,
        commitment=project.commitment or "",
        compensation=project.compensation or "",
        industry=project.industry or "",
        max_team_size=project.max_team_size,
        mode=project.mode or "either",
        stage=project.stage or "",
    )

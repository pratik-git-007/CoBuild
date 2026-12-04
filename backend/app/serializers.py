"""Serializers — central place where privacy rules are enforced.

NFR-9: users control which profile fields are visible.
NFR-10: contact details are never included until a match is formed
        (match serializers add email explicitly).
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import (
    Chat,
    ChatMember,
    Match,
    MatchStatus,
    Message,
    OwnerDecision,
    PostType,
    Project,
    ProjectSkill,
    Swipe,
    User,
    UserSkill,
)


def user_skills_out(user: User) -> list[dict]:
    return [
        {
            "id": us.id,
            "skill_id": us.skill_id,
            "name": us.skill.name if us.skill else "",
            "category": us.skill.category if us.skill else "",
            "proficiency": us.proficiency,
            "wants_to_learn": us.wants_to_learn,
        }
        for us in user.skills
    ]


def proof_links_out(user: User, visible: bool = True) -> list[dict]:
    if not visible:
        return []
    return [
        {"id": p.id, "type": p.type, "url": p.url, "title": p.title}
        for p in user.proof_links
    ]


def user_out(user: User, viewer: User | None = None) -> dict:
    """Public profile projection. Never includes email (NFR-10)."""
    is_self = viewer is not None and viewer.id == user.id
    vis = user.visibility or {}

    def shown(field: str, default: bool = True) -> bool:
        if is_self:
            return True
        return bool(vis.get(field, default))

    return {
        "id": user.id,
        "name": user.name,
        "bio": user.bio if shown("bio") else "",
        "college": user.college if shown("college") else "",
        "year": user.year if shown("year") else "",
        "availability_hours": user.availability_hours if shown("availability_hours", True) else 0,
        "availability_timeline": user.availability_timeline,
        "interests": user.interests or [],
        "reputation": round(user.reputation or 0.6, 3),
        "response_rate": round(user.response_rate or 0.0, 3),
        "completed_projects": user.completed_projects or 0,
        "created_at": user.created_at,
        "skills": user_skills_out(user),
        "proof_links": proof_links_out(user, shown("proof_links", True)),
    }


def self_out(user: User) -> dict:
    """Full projection of the requesting user's own profile."""
    data = user_out(user, viewer=user)
    data.update(
        {
            "email": user.email,
            "is_verified": user.is_verified,
            "is_admin": user.is_admin,
            "status": user.status,
            "visibility": user.visibility or {},
            "notification_prefs": user.notification_prefs or {},
            "open_to": list(user.open_to or []),
            "startup_commitment": user.startup_commitment or "",
            "hackathon_experience": bool(user.hackathon_experience),
        }
    )
    return data


def project_skills_out(project: Project) -> list[dict]:
    return [
        {
            "skill_id": ps.skill_id,
            "name": ps.skill.name if ps.skill else "",
            "category": ps.skill.category if ps.skill else "",
            "priority": ps.priority,
            "min_proficiency": ps.min_proficiency,
        }
        for ps in project.skills
    ]


def project_roles_out(project: Project) -> list[dict]:
    return [
        {
            "id": role.id,
            "title": role.title,
            "commitment": role.commitment or None,
            "slots": role.slots,
            "skills": [
                {
                    "skill_id": rs.skill_id,
                    "name": rs.skill.name if rs.skill else "",
                    "category": rs.skill.category if rs.skill else "",
                    "priority": rs.priority,
                    "min_proficiency": rs.min_proficiency,
                }
                for rs in role.skills
            ],
        }
        for role in project.roles
    ]


def project_safety_flags(project: Project) -> list[str]:
    """Non-blocking safety signals shown on cards and detail pages."""
    flags: list[str] = []
    if project.post_type == PostType.STARTUP and not (project.compensation or "").strip():
        flags.append("missing_compensation")
    return flags


def project_out(
    project: Project,
    db: Session,
    viewer: User | None = None,
) -> dict:
    team_filled = db.execute(
        select(func.count(Match.id)).where(
            Match.project_id == project.id, Match.status == MatchStatus.TEAMMATE
        )
    ).scalar_one()
    interested = db.execute(
        select(func.count(Swipe.id)).where(
            Swipe.project_id == project.id, Swipe.direction == "right"
        )
    ).scalar_one()
    owner = db.get(User, project.owner_id)
    return {
        "id": project.id,
        "owner_id": project.owner_id,
        "owner_name": owner.name if owner else "",
        "title": project.title,
        "description": project.description,
        "pitch": project.pitch,
        "domain": project.domain,
        "post_type": project.post_type or PostType.PROJECT,
        "stage": project.stage,
        "deadline": project.deadline,
        "team_size": project.team_size,
        "hours_per_week": project.hours_per_week,
        "mode": project.mode,
        "status": project.status,
        "external_link": project.external_link,
        "event_name": project.event_name or "",
        "event_url": project.event_url or "",
        "start_date": project.start_date,
        "end_date": project.end_date,
        "registration_deadline": project.registration_deadline,
        "location": project.location or "",
        "track_or_theme": project.track_or_theme or "",
        "max_team_size": project.max_team_size,
        "industry": project.industry or "",
        "commitment": project.commitment or None,
        "compensation": project.compensation or "",
        "compensation_notes": project.compensation_notes or "",
        "looking_for_role": project.looking_for_role or "",
        "created_at": project.created_at,
        "skills": project_skills_out(project),
        "roles": project_roles_out(project),
        "safety_flags": project_safety_flags(project),
        "team_size_filled": team_filled,
        "interested_count": interested,
    }


def chat_out(chat: Chat, db: Session, viewer: User) -> dict:
    members = chat.members
    muted = any(
        m.user_id == viewer.id and m.muted for m in members
    )
    member_ids = [m.user_id for m in members if m.left_at is None]

    # Title: other participant for direct chats, project title for group chats
    title = ""
    if chat.type == "group":
        project = db.get(Project, chat.project_id) if chat.project_id else None
        title = project.title if project else "Team chat"
    else:
        others = [db.get(User, uid) for uid in member_ids if uid != viewer.id]
        # NFR-10: never fall back to an email in a chat title.
        title = ", ".join((o.name or "Teammate") for o in others if o)

    last = db.execute(
        select(Message).where(Message.chat_id == chat.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    ).scalars().first()

    project_title = ""
    external_link = chat.external_link
    if chat.project_id:
        project = db.get(Project, chat.project_id)
        if project:
            project_title = project.title
            external_link = external_link or project.external_link

    return {
        "id": chat.id,
        "type": chat.type,
        "project_id": chat.project_id,
        "project_title": project_title,
        "external_link": external_link,
        "title": title,
        "members": member_ids,
        "muted": muted,
        "last_message": message_out(last, db) if last else None,
    }


def message_out(message: Message, db: Session) -> dict:
    sender = db.get(User, message.sender_id)
    return {
        "id": message.id,
        "chat_id": message.chat_id,
        "sender_id": message.sender_id,
        "sender_name": sender.name if sender else "",
        "text": message.text,
        "created_at": message.created_at,
    }


def match_out(match: Match, db: Session, include_contact: bool = False) -> dict:
    """include_contact=True only from the match participants' own view (NFR-10)."""
    project = db.get(Project, match.project_id)
    candidate = db.get(User, match.candidate_id)
    owner = db.get(User, project.owner_id) if project else None

    chat = db.execute(
        select(Chat).where(Chat.match_id == match.id)
    ).scalars().first()

    data = {
        "id": match.id,
        "project_id": match.project_id,
        "project_title": project.title if project else "",
        "candidate_id": match.candidate_id,
        "candidate_name": candidate.name if candidate else "",
        "owner_id": project.owner_id if project else 0,
        "owner_name": owner.name if owner else "",
        "status": match.status,
        "chat_id": chat.id if chat else None,
        "created_at": match.created_at,
        "last_activity_at": match.last_activity_at,
    }
    if include_contact:
        # NFR-10: contact details only after a match exists
        data["candidate_email"] = candidate.email if candidate else ""
        data["owner_email"] = owner.email if owner else ""
    return data


def interested_count(db: Session, project_id: int) -> int:
    return db.execute(
        select(func.count(Swipe.id)).where(
            Swipe.project_id == project_id, Swipe.direction == "right"
        )
    ).scalar_one()


def has_decision(db: Session, project_id: int, candidate_id: int) -> str | None:
    row = db.execute(
        select(OwnerDecision).where(
            OwnerDecision.project_id == project_id,
            OwnerDecision.candidate_id == candidate_id,
        )
        .order_by(OwnerDecision.created_at.desc())
        .limit(1)
    ).scalars().first()
    return row.decision if row else None


def skill_inference_out(row) -> dict:
    """Public projection of a staged AI skill suggestion (step 6)."""
    return {
        "id": row.id,
        "entity_type": row.entity_type,
        "entity_id": row.entity_id,
        "skill_id": row.skill_id,
        "name": row.skill.name if row.skill else "",
        "category": row.skill.category if row.skill else "",
        "confidence": round(row.confidence or 0.0, 3),
        "source": row.source or "",
        "model": row.model or "",
        "status": row.status,
        "created_at": row.created_at,
    }

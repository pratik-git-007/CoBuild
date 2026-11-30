"""ORM models — mapped from SRS section 6.1 (Main Entities) plus the
tables required by functional requirements (notifications, chat, prefs).
"""
from __future__ import annotations

import datetime as dt
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


# --------------------------------------------------------------------------- #
# Enums (stored as strings for schema flexibility — NFR-18)
# --------------------------------------------------------------------------- #
class Proficiency:
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"
    ALL = [BEGINNER, INTERMEDIATE, ADVANCED]
    VALUE = {BEGINNER: 1, INTERMEDIATE: 2, ADVANCED: 3}


class Priority:
    MUST = "must"
    NICE = "nice"


class ProjectStage:
    IDEA = "idea"
    PROTOTYPE = "prototype"
    IN_PROGRESS = "in_progress"
    ALL = [IDEA, PROTOTYPE, IN_PROGRESS]


class ProjectMode:
    REMOTE = "remote"
    ON_CAMPUS = "on_campus"
    EITHER = "either"
    ALL = [REMOTE, ON_CAMPUS, EITHER]


class ProjectStatus:
    OPEN = "open"
    PAUSED = "paused"
    CLOSED = "closed"
    FULL = "full"
    COMPLETED = "completed"


class SwipeDirection:
    RIGHT = "right"
    LEFT = "left"
    SAVED = "saved"


class Decision:
    ACCEPT = "accept"
    DECLINE = "decline"
    INVITE = "invite"  # FR-5.5 owner invites a suggested candidate


class MatchStatus:
    ACTIVE = "active"
    TEAMMATE = "teammate"
    EXPIRED = "expired"
    ENDED = "ended"


class UserStatus:
    ACTIVE = "active"
    SUSPENDED = "suspended"
    BANNED = "banned"


# --------------------------------------------------------------------------- #
# User / profile (FR-1, FR-2)
# --------------------------------------------------------------------------- #
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(512))  # None for OAuth
    google_id: Mapped[str | None] = mapped_column(String(64), unique=True)

    name: Mapped[str] = mapped_column(String(120), default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    college: Mapped[str] = mapped_column(String(200), default="")
    year: Mapped[str] = mapped_column(String(60), default="")

    availability_hours: Mapped[int] = mapped_column(Integer, default=0)     # FR-2.5
    availability_timeline: Mapped[str] = mapped_column(String(60), default="flexible")
    interests: Mapped[list] = mapped_column(JSON, default=list)             # FR-2.6

    reputation: Mapped[float] = mapped_column(Float, default=0.6)           # neutral default
    response_rate: Mapped[float] = mapped_column(Float, default=0.0)        # FR-9.3
    completed_projects: Mapped[int] = mapped_column(Integer, default=0)     # FR-9.3

    # Auth lifecycle (FR-1.x)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)       # FR-1.2
    verification_token: Mapped[str | None] = mapped_column(String(64))
    reset_token: Mapped[str | None] = mapped_column(String(64))
    reset_token_expires: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default=UserStatus.ACTIVE)

    # Privacy (NFR-9): which fields are visible to other users
    visibility: Mapped[dict] = mapped_column(JSON, default=dict)
    # Notification preferences (FR-7.3): {type: {in_app: bool, email: bool}}
    notification_prefs: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    skills: Mapped[list["UserSkill"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    proof_links: Mapped[list["ProofLink"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(80), default="", index=True)
    # Related skills give partial credit (FR-4.4), e.g. React <-> frontend development
    related_skill_ids: Mapped[list] = mapped_column(JSON, default=list)
    # FR-2.3 / FR-10.3: free-text skills are pending until normalised
    is_approved: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class UserSkill(Base):
    __tablename__ = "user_skills"
    __table_args__ = (UniqueConstraint("user_id", "skill_id", name="uq_user_skill"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), index=True)
    proficiency: Mapped[str] = mapped_column(String(20), default=Proficiency.INTERMEDIATE)
    wants_to_learn: Mapped[bool] = mapped_column(Boolean, default=False)  # FR-2.6 / learning component

    user: Mapped[User] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship()


class ProofLink(Base):
    __tablename__ = "proof_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(20), default="github")  # github | portfolio | project
    url: Mapped[str] = mapped_column(String(500), default="")
    title: Mapped[str] = mapped_column(String(200), default="")      # past project description

    user: Mapped[User] = relationship(back_populates="proof_links")


# --------------------------------------------------------------------------- #
# Projects (FR-3)
# --------------------------------------------------------------------------- #
class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    pitch: Mapped[str] = mapped_column(String(240), default="")      # one-line pitch for swipe card
    domain: Mapped[str] = mapped_column(String(80), default="", index=True)
    stage: Mapped[str] = mapped_column(String(20), default=ProjectStage.IDEA)
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)  # FR-3.1

    team_size: Mapped[int] = mapped_column(Integer, default=1)          # FR-3.3
    hours_per_week: Mapped[int] = mapped_column(Integer, default=5)
    mode: Mapped[str] = mapped_column(String(20), default=ProjectMode.EITHER)
    status: Mapped[str] = mapped_column(String(20), default=ProjectStatus.OPEN, index=True)

    # FR-6.5: share WhatsApp / Discord link instead of in-app chat
    external_link: Mapped[str] = mapped_column(String(500), default="")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    owner: Mapped[User] = relationship()
    skills: Mapped[list["ProjectSkill"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class ProjectSkill(Base):
    __tablename__ = "project_skills"
    __table_args__ = (UniqueConstraint("project_id", "skill_id", name="uq_project_skill"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), index=True)
    priority: Mapped[str] = mapped_column(String(10), default=Priority.MUST)   # FR-3.2
    min_proficiency: Mapped[str] = mapped_column(String(20), default=Proficiency.INTERMEDIATE)

    project: Mapped[Project] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship()


# --------------------------------------------------------------------------- #
# Swipes / decisions / matches (FR-5, FR-6)
# --------------------------------------------------------------------------- #
class Swipe(Base):
    __tablename__ = "swipes"
    __table_args__ = (UniqueConstraint("user_id", "project_id", name="uq_user_project_swipe"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    direction: Mapped[str] = mapped_column(String(10))                 # right | left | saved
    is_super: Mapped[bool] = mapped_column(Boolean, default=False)     # FR-5.9
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class OwnerDecision(Base):
    __tablename__ = "owner_decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    decision: Mapped[str] = mapped_column(String(10))                  # accept | decline | invite
    reason: Mapped[str] = mapped_column(String(240), default="")       # FR-5.10
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (UniqueConstraint("project_id", "candidate_id", name="uq_project_candidate"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default=MatchStatus.ACTIVE, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)  # FR-6.4

    project: Mapped[Project] = relationship()
    candidate: Mapped[User] = relationship()


# --------------------------------------------------------------------------- #
# Chat (FR-6)
# --------------------------------------------------------------------------- #
class Chat(Base):
    __tablename__ = "chats"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(10), default="direct")    # direct | group
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    match_id: Mapped[int | None] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), nullable=True, index=True
    )
    external_link: Mapped[str] = mapped_column(String(500), default="")  # FR-6.5
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    members: Mapped[list["ChatMember"]] = relationship(
        back_populates="chat", cascade="all, delete-orphan"
    )


class ChatMember(Base):
    __tablename__ = "chat_members"
    __table_args__ = (UniqueConstraint("chat_id", "user_id", name="uq_chat_member"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    muted: Mapped[bool] = mapped_column(Boolean, default=False)        # FR-6.3
    left_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    chat: Mapped[Chat] = relationship(back_populates="members")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id", ondelete="CASCADE"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    sender: Mapped[User] = relationship()


# --------------------------------------------------------------------------- #
# Ratings (FR-9)
# --------------------------------------------------------------------------- #
class Rating(Base):
    __tablename__ = "ratings"
    __table_args__ = (
        UniqueConstraint("project_id", "rater_id", "ratee_id", name="uq_rating"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    rater_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    ratee_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    reliability: Mapped[int] = mapped_column(Integer, default=3)       # 1..5
    communication: Mapped[int] = mapped_column(Integer, default=3)
    skill: Mapped[int] = mapped_column(Integer, default=3)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --------------------------------------------------------------------------- #
# Moderation (FR-10)
# --------------------------------------------------------------------------- #
class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    target_type: Mapped[str] = mapped_column(String(20))               # profile | project | message
    target_id: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)  # open | reviewed | dismissed | actioned
    resolution: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --------------------------------------------------------------------------- #
# Notifications (FR-7)
# --------------------------------------------------------------------------- #
class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(40), index=True)          # match | interest | message | reminder | ...
    title: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(String(600), default="")
    link: Mapped[str] = mapped_column(String(300), default="")
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

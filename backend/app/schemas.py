"""Pydantic request/response schemas."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from .models import (
    Compensation,
    HackathonMode,
    PostType,
    Proficiency,
    ProjectMode,
    ProjectStage,
    StartupCommitment,
    StartupStage,
)


# --------------------------------------------------------------------------- #
# Auth (FR-1)
# --------------------------------------------------------------------------- #
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str
    password: str = Field(min_length=8, max_length=128)


class VerifyEmailIn(BaseModel):
    token: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


# --------------------------------------------------------------------------- #
# User / profile (FR-2)
# --------------------------------------------------------------------------- #
class UserSkillIn(BaseModel):
    skill_id: int
    proficiency: str = Proficiency.INTERMEDIATE
    wants_to_learn: bool = False

    @field_validator("proficiency")
    @classmethod
    def _valid_prof(cls, v: str) -> str:
        if v not in Proficiency.ALL:
            raise ValueError("proficiency must be beginner, intermediate or advanced")
        return v


class UserSkillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    skill_id: int
    name: str = ""
    category: str = ""
    proficiency: str
    wants_to_learn: bool


class ProofLinkIn(BaseModel):
    type: str = "github"  # github | portfolio | project
    url: str = ""
    title: str = ""


class ProofLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: str
    url: str
    title: str


class ProfileUpdate(BaseModel):
    name: str | None = None
    bio: str | None = None
    college: str | None = None
    year: str | None = None
    availability_hours: int | None = Field(default=None, ge=0, le=168)
    availability_timeline: str | None = None
    interests: list[str] | None = None
    open_to: list[str] | None = None
    startup_commitment: str | None = None
    hackathon_experience: bool | None = None
    visibility: dict | None = None
    notification_prefs: dict | None = None

    @field_validator("open_to")
    @classmethod
    def _valid_open_to(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        cleaned = list(dict.fromkeys(v))
        invalid = [item for item in cleaned if item not in PostType.ALL]
        if invalid:
            raise ValueError(
                "open_to values must be project, hackathon or startup"
            )
        return cleaned

    @field_validator("startup_commitment")
    @classmethod
    def _valid_startup_commitment(cls, v: str | None) -> str | None:
        if v in (None, ""):
            return v
        if v not in StartupCommitment.ALL:
            raise ValueError(
                "startup_commitment must be part_time, full_time or flexible"
            )
        return v



class PublicUserOut(BaseModel):
    """FR-9/NFR-9: contact details never included (NFR-10)."""

    id: int
    name: str
    bio: str = ""
    college: str = ""
    year: str = ""
    availability_hours: int = 0
    availability_timeline: str = "flexible"
    interests: list[str] = []
    reputation: float = 0.6
    response_rate: float = 0.0
    completed_projects: int = 0
    created_at: dt.datetime | None = None
    skills: list[UserSkillOut] = []
    proof_links: list[ProofLinkOut] = []


class UserOut(PublicUserOut):
    email: str = ""
    is_verified: bool = False
    is_admin: bool = False
    status: str = "active"
    open_to: list[str] = []
    startup_commitment: str = ""
    hackathon_experience: bool = False
    visibility: dict = {}
    notification_prefs: dict = {}


class ProfileCompleteness(BaseModel):
    percent: int
    missing: list[str]


# --------------------------------------------------------------------------- #
# Skills (FR-2.2/2.3, FR-10.3)
# --------------------------------------------------------------------------- #
class SkillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    category: str = ""
    is_approved: bool = True


class SkillCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = ""


# --------------------------------------------------------------------------- #
# Projects (FR-3)
# --------------------------------------------------------------------------- #
class ProjectSkillIn(BaseModel):
    skill_id: int
    priority: str = "must"  # must | nice
    min_proficiency: str = Proficiency.INTERMEDIATE

    @field_validator("priority")
    @classmethod
    def _valid_prio(cls, v: str) -> str:
        if v not in ("must", "nice"):
            raise ValueError("priority must be must or nice")
        return v

    @field_validator("min_proficiency")
    @classmethod
    def _valid_prof(cls, v: str) -> str:
        if v not in Proficiency.ALL:
            raise ValueError("min_proficiency must be beginner, intermediate or advanced")
        return v


class ProjectSkillOut(BaseModel):
    skill_id: int
    name: str = ""
    category: str = ""
    priority: str
    min_proficiency: str


class ProjectRoleIn(BaseModel):
    """One role a post is hiring for, with its own must/nice skills."""

    title: str = Field(min_length=1, max_length=120)
    commitment: str | None = None
    slots: int = Field(default=1, ge=1, le=100)
    skills: list[ProjectSkillIn] = []

    @field_validator("commitment")
    @classmethod
    def _valid_commitment(cls, v: str | None) -> str | None:
        if v in (None, ""):
            return v
        if v not in StartupCommitment.ALL:
            raise ValueError("commitment must be part_time, full_time or flexible")
        return v

    @model_validator(mode="after")
    def _role_has_skills(self):
        if not self.skills:
            raise ValueError("each role needs at least one skill")
        return self


class ProjectRoleOut(BaseModel):
    id: int
    title: str = ""
    commitment: str | None = None
    slots: int = 1
    skills: list[ProjectSkillOut] = []


class ProjectIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    description: str = ""
    pitch: str = ""
    domain: str = ""
    post_type: str = PostType.PROJECT
    stage: str = "idea"
    deadline: dt.date | None = None
    team_size: int = Field(default=1, ge=1, le=100)
    hours_per_week: int = Field(default=5, ge=0, le=168)
    mode: str = "either"
    external_link: str = ""
    skills: list[ProjectSkillIn] = []
    roles: list[ProjectRoleIn] = []

    # --- hackathon fields -------------------------------------------------- #
    event_name: str = ""
    event_url: str = ""
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    registration_deadline: dt.date | None = None
    location: str = ""
    track_or_theme: str = ""
    max_team_size: int | None = Field(default=None, ge=1, le=1000)

    # --- startup fields ---------------------------------------------------- #
    industry: str = ""
    commitment: str | None = None
    compensation: str = ""
    compensation_notes: str = ""
    looking_for_role: str = ""

    @model_validator(mode="after")
    def _validate_type_fields(self):
        if self.post_type not in PostType.ALL:
            raise ValueError("post_type must be project, hackathon or startup")

        if self.post_type == PostType.HACKATHON:
            if self.mode not in HackathonMode.ALL:
                raise ValueError("hackathon mode must be online, offline or hybrid")
            if self.stage not in ProjectStage.ALL:
                raise ValueError("hackathon stage must be idea, prototype or in_progress")
            if not self.event_name.strip():
                raise ValueError("event_name is required for hackathons")
            if self.start_date is None or self.end_date is None:
                raise ValueError("start_date and end_date are required for hackathons")
            if self.end_date <= self.start_date:
                raise ValueError("end_date must be after start_date")
            if (
                self.registration_deadline is not None
                and self.registration_deadline >= self.start_date
            ):
                raise ValueError("registration_deadline must be before start_date")
            if self.max_team_size is not None and self.team_size > self.max_team_size:
                raise ValueError("team_size cannot exceed max_team_size")

        elif self.post_type == PostType.STARTUP:
            if self.stage not in StartupStage.ALL:
                raise ValueError(
                    "startup stage must be idea, mvp, early_traction or revenue"
                )
            if self.mode not in ProjectMode.ALL:
                raise ValueError("startup mode must be remote, on_campus or either")
            # Compensation may be left blank so early founders can post while
            # they decide; the API flags such posts instead of rejecting them.
            if self.compensation and self.compensation not in Compensation.ALL:
                raise ValueError(
                    "compensation must be equity, paid, unpaid or negotiable"
                )
            if self.commitment not in (None, "") and self.commitment not in StartupCommitment.ALL:
                raise ValueError(
                    "commitment must be part_time, full_time or flexible"
                )

        else:
            if self.stage not in ProjectStage.ALL:
                raise ValueError("stage must be idea, prototype or in_progress")
            if self.mode not in ProjectMode.ALL:
                raise ValueError("mode must be remote, on_campus or either")

        return self


class ProjectUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    pitch: str | None = None
    domain: str | None = None
    post_type: str | None = None
    stage: str | None = None
    deadline: dt.date | None = None
    team_size: int | None = Field(default=None, ge=1, le=100)
    hours_per_week: int | None = Field(default=None, ge=0, le=168)
    mode: str | None = None
    status: str | None = None
    external_link: str | None = None
    skills: list[ProjectSkillIn] | None = None
    roles: list[ProjectRoleIn] | None = None

    event_name: str | None = None
    event_url: str | None = None
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    registration_deadline: dt.date | None = None
    location: str | None = None
    track_or_theme: str | None = None
    max_team_size: int | None = Field(default=None, ge=1, le=1000)

    industry: str | None = None
    commitment: str | None = None
    compensation: str | None = None
    compensation_notes: str | None = None
    looking_for_role: str | None = None

    @model_validator(mode="after")
    def _validate_known_values(self):
        if self.post_type is not None and self.post_type not in PostType.ALL:
            raise ValueError("post_type must be project, hackathon or startup")
        if self.stage is not None and self.stage not in (
            ProjectStage.ALL + StartupStage.ALL
        ):
            raise ValueError("invalid stage")
        if self.mode is not None and self.mode not in (
            ProjectMode.ALL + HackathonMode.ALL
        ):
            raise ValueError("invalid mode")
        if self.commitment not in (None, "") and self.commitment not in StartupCommitment.ALL:
            raise ValueError("commitment must be part_time, full_time or flexible")
        if self.compensation not in (None, "") and self.compensation not in Compensation.ALL:
            raise ValueError("invalid compensation")
        return self


class ProjectOut(BaseModel):
    id: int
    owner_id: int
    owner_name: str = ""
    title: str
    description: str = ""
    pitch: str = ""
    domain: str = ""
    post_type: str = "project"
    stage: str = "idea"
    deadline: dt.date | None = None
    team_size: int = 1
    hours_per_week: int = 5
    mode: str = "either"
    status: str = "open"
    external_link: str = ""

    event_name: str = ""
    event_url: str = ""
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    registration_deadline: dt.date | None = None
    location: str = ""
    track_or_theme: str = ""
    max_team_size: int | None = None

    industry: str = ""
    commitment: str | None = None
    compensation: str = ""
    compensation_notes: str = ""
    looking_for_role: str = ""

    created_at: dt.datetime | None = None
    skills: list[ProjectSkillOut] = []
    roles: list[ProjectRoleOut] = []
    safety_flags: list[str] = []
    team_size_filled: int = 0
    interested_count: int = 0


# --------------------------------------------------------------------------- #
# Suggestions / scoring (FR-4)
# --------------------------------------------------------------------------- #
class SkillMatchOut(BaseModel):
    """One project requirement and how the candidate covers it (step 6)."""

    name: str
    priority: str = "must"            # must | nice
    status: str = "missing"           # matched | partial | related | missing
    coverage: float = 0.0             # 0..1, proficiency-aware
    have: str | None = None           # candidate level (or the related skill's)
    need: str = "intermediate"        # required minimum
    via: str | None = None            # related skill that supplied the credit


class ScoreBreakdown(BaseModel):
    score: float
    components: dict
    reasons: list[str] = []
    must_have_coverage: float = 1.0


class SuggestedProjectOut(BaseModel):
    project: ProjectOut
    score: float
    components: dict
    reasons: list[str] = []
    matched_skill_ids: list[int] = []
    # Step 6: full, explainable breakdown. Empty for the legacy engine.
    weights: dict = {}
    matched: list[SkillMatchOut] = []
    partial: list[SkillMatchOut] = []
    related: list[SkillMatchOut] = []
    missing: list[SkillMatchOut] = []
    matched_skills: list[str] = []
    missing_skills: list[str] = []
    flags: list[str] = []
    # Step 5: type-aware role scoring.
    post_type: str = "project"
    best_role: dict | None = None
    role_scores: list[dict] = []


class SuggestedCandidateOut(BaseModel):
    user: PublicUserOut
    score: float
    components: dict
    reasons: list[str] = []
    matched_skill_ids: list[int] = []
    # Step 6: full, explainable breakdown. Empty for the legacy engine.
    weights: dict = {}
    matched: list[SkillMatchOut] = []
    partial: list[SkillMatchOut] = []
    related: list[SkillMatchOut] = []
    missing: list[SkillMatchOut] = []
    matched_skills: list[str] = []
    missing_skills: list[str] = []
    flags: list[str] = []
    # Step 5: type-aware role scoring.
    post_type: str = "project"
    best_role: dict | None = None
    role_scores: list[dict] = []


# --------------------------------------------------------------------------- #
# Swipes / decisions (FR-5)
# --------------------------------------------------------------------------- #
class SwipeIn(BaseModel):
    project_id: int
    direction: str  # right | left | saved
    is_super: bool = False

    @field_validator("direction")
    @classmethod
    def _valid_dir(cls, v: str) -> str:
        if v not in ("right", "left", "saved"):
            raise ValueError("direction must be right, left or saved")
        return v


class SwipeOut(BaseModel):
    id: int
    project_id: int
    direction: str
    is_super: bool
    match: "MatchOut | None" = None


class DecisionIn(BaseModel):
    candidate_id: int
    decision: str  # accept | decline | invite
    reason: str = ""

    @field_validator("decision")
    @classmethod
    def _valid_dec(cls, v: str) -> str:
        if v not in ("accept", "decline", "invite"):
            raise ValueError("decision must be accept, decline or invite")
        return v


class InterestedCandidateOut(BaseModel):
    user: PublicUserOut
    score: float
    components: dict
    reasons: list[str] = []
    is_super: bool = False
    has_interest: bool = True   # False for suggested candidates (FR-5.5)
    decision: str | None = None
    matched_skill_ids: list[int] = []
    # Step 6: full, explainable breakdown. Empty for the legacy engine.
    weights: dict = {}
    matched: list[SkillMatchOut] = []
    partial: list[SkillMatchOut] = []
    related: list[SkillMatchOut] = []
    missing: list[SkillMatchOut] = []
    matched_skills: list[str] = []
    missing_skills: list[str] = []
    flags: list[str] = []


# --------------------------------------------------------------------------- #
# AI skill suggestions (step 5 storage, exposed in step 6)
# --------------------------------------------------------------------------- #
class SkillSuggestionOut(BaseModel):
    id: int
    entity_type: str = "user"        # user | project
    entity_id: int = 0
    skill_id: int
    name: str = ""
    category: str = ""
    confidence: float = 0.0
    source: str = ""                 # llm | keyword
    model: str = ""
    status: str = "suggested"        # suggested | accepted | rejected
    created_at: dt.datetime | None = None


class SkillSuggestionAccept(BaseModel):
    """Optional tuning when accepting a suggestion.

    ``proficiency`` is used for profile skills; ``priority`` /
    ``min_proficiency`` are used for project requirements.
    """

    proficiency: str = Proficiency.INTERMEDIATE
    priority: str = "nice"
    min_proficiency: str = Proficiency.INTERMEDIATE

    @field_validator("proficiency", "min_proficiency")
    @classmethod
    def _valid_prof(cls, v: str) -> str:
        if v not in Proficiency.ALL:
            raise ValueError("proficiency must be beginner, intermediate or advanced")
        return v

    @field_validator("priority")
    @classmethod
    def _valid_priority(cls, v: str) -> str:
        if v not in ("must", "nice"):
            raise ValueError("priority must be must or nice")
        return v


# --------------------------------------------------------------------------- #
# Matches / chat (FR-6)
# --------------------------------------------------------------------------- #
class MatchOut(BaseModel):
    id: int
    project_id: int
    project_title: str = ""
    candidate_id: int
    candidate_name: str = ""
    owner_id: int = 0
    owner_name: str = ""
    status: str = "active"
    chat_id: int | None = None
    created_at: dt.datetime | None = None
    last_activity_at: dt.datetime | None = None
    # NFR-10: populated only for the match participants' own view
    candidate_email: str | None = None
    owner_email: str | None = None


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class MessageOut(BaseModel):
    id: int
    chat_id: int
    sender_id: int
    sender_name: str = ""
    text: str
    created_at: dt.datetime | None = None


class ChatOut(BaseModel):
    id: int
    type: str = "direct"
    project_id: int | None = None
    project_title: str = ""
    external_link: str = ""
    title: str = ""
    members: list[int] = []
    muted: bool = False
    last_message: MessageOut | None = None


# --------------------------------------------------------------------------- #
# Ratings (FR-9)
# --------------------------------------------------------------------------- #
class RatingIn(BaseModel):
    project_id: int
    ratee_id: int
    reliability: int = Field(default=3, ge=1, le=5)
    communication: int = Field(default=3, ge=1, le=5)
    skill: int = Field(default=3, ge=1, le=5)


class RatingAggregate(BaseModel):
    count: int = 0
    reliability: float = 0.0
    communication: float = 0.0
    skill: float = 0.0
    average: float = 0.0


# --------------------------------------------------------------------------- #
# Moderation (FR-10)
# --------------------------------------------------------------------------- #
class ReportIn(BaseModel):
    target_type: str  # profile | project | message
    target_id: int
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("target_type")
    @classmethod
    def _valid_target(cls, v: str) -> str:
        if v not in ("profile", "project", "message"):
            raise ValueError("target_type must be profile, project or message")
        return v


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reporter_id: int
    target_type: str
    target_id: int
    reason: str
    status: str
    resolution: str = ""
    created_at: dt.datetime | None = None


class ReportAction(BaseModel):
    action: str  # dismiss | remove_content | suspend | ban
    resolution: str = ""


class MergeSkillsIn(BaseModel):
    source_skill_id: int
    target_skill_id: int


# --------------------------------------------------------------------------- #
# Notifications (FR-7)
# --------------------------------------------------------------------------- #
class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: str
    title: str
    body: str
    link: str
    read_at: dt.datetime | None = None
    created_at: dt.datetime | None = None


class AdminStats(BaseModel):
    users: int
    verified_users: int
    projects: int
    open_projects: int
    matches: int
    messages: int
    reports_open: int
    skills: int

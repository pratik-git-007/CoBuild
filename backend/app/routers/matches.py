"""FR-6: Matches; FR-8: team management from the member's side;
FR-6.4 inactivity reminders/expiry handled by the maintenance loop.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_verified_user
from ..models import Chat, ChatMember, Match, MatchStatus, User
from ..notify import notify
from ..schemas import MatchOut
from ..serializers import match_out

router = APIRouter(prefix="/api/matches", tags=["matches"])
settings = get_settings()


def _accessible(match: Match, user: User, db: Session) -> tuple[Match, bool]:
    """Returns (match, is_owner); 404s when the user is not a participant."""
    project = None
    from ..models import Project

    project = db.get(Project, match.project_id)
    is_owner = project is not None and project.owner_id == user.id
    if not is_owner and match.candidate_id != user.id and not user.is_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    return match, is_owner


@router.get("", response_model=list[MatchOut])
def list_matches(
    status_filter: str | None = None,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    from ..models import Project

    own_project_ids = [
        row[0]
        for row in db.execute(
            select(Project.id).where(Project.owner_id == user.id)
        ).all()
    ]
    stmt = select(Match).where(
        (Match.candidate_id == user.id) | (Match.project_id.in_(own_project_ids or [-1]))
    )
    if status_filter:
        stmt = stmt.where(Match.status == status_filter)
    matches = db.execute(stmt.order_by(Match.created_at.desc())).scalars().all()
    return [match_out(m, db, include_contact=True) for m in matches]


@router.get("/{match_id}", response_model=MatchOut)
def get_match(
    match_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    _, is_owner = _accessible(match, user, db)
    # NFR-10: only the two participants get each other's contact details —
    # an admin viewing the match for moderation does not.
    is_participant = is_owner or match.candidate_id == user.id
    return match_out(match, db, include_contact=is_participant)


@router.post("/{match_id}/promote")
def become_teammate(
    match_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-8.1/FR-8.4: candidate confirms joining; owner promotes via projects."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    _accessible(match, user, db)
    match.status = MatchStatus.TEAMMATE
    db.commit()
    return {"status": "teammate"}


@router.post("/{match_id}/leave")
def leave_match(
    match_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-8.3: member leaves the team (also used to decline a match)."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    _, is_owner = _accessible(match, user, db)
    if is_owner:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Owners close the project instead of leaving it.",
        )
    match.status = MatchStatus.ENDED
    db.commit()
    return {"status": "left"}


@router.post("/{match_id}/expire")
def expire_match(
    match_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    _accessible(match, user, db)
    match.status = MatchStatus.EXPIRED
    db.commit()
    return {"status": "expired"}


# --------------------------------------------------------------------------- #
# FR-6.3: mute / leave chat / block — chat-level actions live with matches
# --------------------------------------------------------------------------- #
@router.post("/{match_id}/mute")
def mute_match_chat(
    match_id: int,
    muted: bool = True,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    _accessible(match, user, db)
    chat = db.execute(select(Chat).where(Chat.match_id == match.id)).scalar_one_or_none()
    if chat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    member = db.execute(
        select(ChatMember).where(
            ChatMember.chat_id == chat.id, ChatMember.user_id == user.id
        )
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not a chat member")
    member.muted = muted
    db.commit()
    return {"muted": member.muted}


@router.post("/{match_id}/external-link")
def set_external_link(
    match_id: int,
    payload: dict,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-6.5: share a WhatsApp / Discord link instead of in-app chat."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Match not found")
    _, is_owner = _accessible(match, user, db)
    link = str(payload.get("link", "")).strip()[:500]
    if not link.startswith(("http://", "https://")):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Provide an http(s) link")
    chat = db.execute(select(Chat).where(Chat.match_id == match.id)).scalar_one_or_none()
    if chat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    chat.external_link = link
    db.commit()
    return {"status": "saved", "link": link, "is_owner": is_owner}

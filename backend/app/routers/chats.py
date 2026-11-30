"""FR-6: In-app chat — direct chats on match (FR-6.1), group chat for the
whole team (FR-6.2), mute/leave/block (FR-6.3), message reporting hooks.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_verified_user
from ..models import (
    Chat,
    ChatMember,
    Match,
    MatchStatus,
    Message,
    Project,
    User,
    UserStatus,
)
from ..notify import notify
from ..ratelimit import limit_message
from ..schemas import ChatOut, MessageIn, MessageOut
from ..serializers import chat_out, message_out
from ..ws import manager

router = APIRouter(prefix="/api/chats", tags=["chat"])


def _member_chat(chat_id: int, user: User, db: Session) -> Chat:
    chat = db.get(Chat, chat_id)
    if chat is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    membership = db.execute(
        select(ChatMember).where(
            ChatMember.chat_id == chat_id, ChatMember.user_id == user.id
        )
    ).scalar_one_or_none()
    if membership is None or membership.left_at is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not a member of this chat")
    return chat


@router.get("", response_model=list[ChatOut])
def list_chats(
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    memberships = db.execute(
        select(ChatMember).where(
            ChatMember.user_id == user.id, ChatMember.left_at.is_(None)
        )
    ).scalars().all()
    chats = []
    for m in memberships:
        chat = db.get(Chat, m.chat_id)
        if chat:
            chats.append(chat_out(chat, db, user))
    # Most recent activity first
    chats.sort(
        key=lambda c: c["last_message"]["created_at"] if c["last_message"] else "",
        reverse=True,
    )
    return chats


@router.post("", response_model=ChatOut, status_code=status.HTTP_201_CREATED)
def create_group_chat(
    payload: dict,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-6.2: group chat among all accepted teammates for a project."""
    project_id = payload.get("project_id")
    project = db.get(Project, project_id) if project_id else None
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    is_member = db.execute(
        select(Match).where(
            Match.project_id == project.id,
            Match.status.in_([MatchStatus.TEAMMATE, MatchStatus.ACTIVE]),
            (Match.candidate_id == user.id) | (project.owner_id == user.id),
        )
    ).first()
    if project.owner_id != user.id and is_member is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not on this team")

    existing = db.execute(
        select(Chat).where(Chat.project_id == project.id, Chat.type == "group")
    ).scalar_one_or_none()
    if existing:
        return chat_out(existing, db, user)

    chat = Chat(type="group", project_id=project.id)
    db.add(chat)
    db.flush()
    teammates = db.execute(
        select(Match).where(
            Match.project_id == project.id,
            Match.status.in_([MatchStatus.TEAMMATE, MatchStatus.ACTIVE]),
        )
    ).scalars().all()
    member_ids = {project.owner_id, user.id} | {m.candidate_id for m in teammates}
    db.add_all([ChatMember(chat_id=chat.id, user_id=uid) for uid in member_ids])
    db.commit()
    db.refresh(chat)
    return chat_out(chat, db, user)


@router.get("/{chat_id}", response_model=ChatOut)
def get_chat(
    chat_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    chat = _member_chat(chat_id, user, db)
    return chat_out(chat, db, user)


@router.get("/{chat_id}/messages", response_model=list[MessageOut])
def list_messages(
    chat_id: int,
    before: int | None = None,
    limit: int = 50,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    chat = _member_chat(chat_id, user, db)
    stmt = select(Message).where(Message.chat_id == chat.id)
    if before:
        stmt = stmt.where(Message.id < before)
    messages = db.execute(
        stmt.order_by(Message.id.desc()).limit(min(limit, 200))
    ).scalars().all()
    return [message_out(m, db) for m in reversed(messages)]


@router.post("/{chat_id}/messages", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
def send_message(
    chat_id: int,
    payload: MessageIn,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    limit_message(user.id)
    chat = _member_chat(chat_id, user, db)

    message = Message(chat_id=chat.id, sender_id=user.id, text=payload.text.strip())
    db.add(message)

    # Keep match activity fresh (FR-6.4)
    if chat.match_id:
        match = db.get(Match, chat.match_id)
        if match:
            match.last_activity_at = dt.datetime.now(dt.timezone.utc)
    db.commit()
    db.refresh(message)

    out = message_out(message, db)

    # Real-time push to every other chat member (FR-6.1 / NFR chat)
    for member in chat.members:
        if member.user_id != user.id and member.left_at is None and not member.muted:
            import asyncio

            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                asyncio.run(
                    manager.send_to_user(
                        member.user_id, {"type": "message", "message": out}
                    )
                )
            else:
                loop.create_task(
                    manager.send_to_user(
                        member.user_id, {"type": "message", "message": out}
                    )
                )

    # In-app notification for offline members (FR-7.1)
    for member in chat.members:
        if member.user_id != user.id and member.left_at is None:
            notify(
                db,
                member.user_id,
                "message",
                f"New message from {user.name}",
                payload.text[:120],
                link=f"/matches/{chat.match_id}" if chat.match_id else f"/chats/{chat.id}",
                push=False,  # already pushed as a message event
            )
    db.commit()
    return out


@router.post("/{chat_id}/leave")
def leave_chat(
    chat_id: int,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-6.3: leave a chat."""
    chat = _member_chat(chat_id, user, db)
    member = db.execute(
        select(ChatMember).where(
            ChatMember.chat_id == chat.id, ChatMember.user_id == user.id
        )
    ).scalar_one()
    member.left_at = dt.datetime.now(dt.timezone.utc)
    db.commit()
    return {"status": "left"}


@router.post("/{chat_id}/block")
def block_user(
    chat_id: int,
    payload: dict,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """FR-6.3: block another user in this chat (leaves the chat too)."""
    chat = _member_chat(chat_id, user, db)
    target_id = payload.get("user_id")
    target = db.get(User, target_id) if target_id else None
    if target is None or target.id == user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid user")

    member = db.execute(
        select(ChatMember).where(
            ChatMember.chat_id == chat.id, ChatMember.user_id == user.id
        )
    ).scalar_one()
    member.left_at = dt.datetime.now(dt.timezone.utc)

    # Block list stored on the user record (JSON list)
    blocked = list(user.visibility.get("blocked") or [])
    if target.id not in blocked:
        blocked.append(target.id)
    visibility = dict(user.visibility or {})
    visibility["blocked"] = blocked
    user.visibility = visibility
    db.commit()
    return {"status": "blocked", "user_id": target.id}

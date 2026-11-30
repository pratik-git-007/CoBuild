"""Notification service (FR-7): in-app records + optional email + WebSocket push.

FR-7.2 in-app and email; FR-7.3 per-type preferences; FR-7.4 daily cap on
suggestion notifications. With no SMTP configured emails are logged, so the
MVP runs with zero external services.
"""
from __future__ import annotations

import datetime as dt
import logging
import smtplib
from email.mime.text import MIMEText

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Notification, User
from .ws import manager

logger = logging.getLogger("teammatefinder.email")
settings = get_settings()


# Types that count against the daily suggestion cap (FR-7.4)
SUGGESTION_TYPES = {"suggestion"}


def send_email(to: str, subject: str, body: str) -> None:
    if not settings.smtp_host:
        logger.info("[EMAIL:dev] to=%s subject=%s\n%s", to, subject, body)
        return
    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = settings.email_from
        msg["To"] = to
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    except Exception:  # pragma: no cover
        logger.exception("Failed to send email to %s", to)


def _pref_enabled(user: User, ntype: str, channel: str) -> bool:
    """FR-7.3: user-configurable notification preferences (default on)."""
    prefs = (user.notification_prefs or {}).get(ntype)
    if prefs is None:
        return True
    return bool(prefs.get(channel, True))


def _daily_suggestion_count(db: Session, user_id: int) -> int:
    start = dt.datetime.now(dt.timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return db.execute(
        select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.type.in_(SUGGESTION_TYPES),
            Notification.created_at >= start,
        )
    ).scalar_one()


def notify(
    db: Session,
    user: User | int,
    ntype: str,
    title: str,
    body: str = "",
    link: str = "",
    email_subject: str | None = None,
    push: bool = True,
) -> Notification | None:
    """Create an in-app notification, push it over WebSocket, maybe email.

    Returns the stored Notification, or None when suppressed by preferences
    or the daily suggestion cap.
    """
    if isinstance(user, int):
        target = db.get(User, user)
        if target is None:
            return None
    else:
        target = user

    # FR-7.4: cap suggestion notifications per day
    if ntype in SUGGESTION_TYPES:
        if _daily_suggestion_count(db, target.id) >= settings.suggestion_notifications_per_day:
            return None
        if not _pref_enabled(target, ntype, "in_app"):
            return None

    notification = None
    if _pref_enabled(target, ntype, "in_app"):
        notification = Notification(
            user_id=target.id, type=ntype, title=title, body=body, link=link
        )
        db.add(notification)
        db.flush()

    if push:
        asyncio_run_safely(
            manager.send_to_user(
                target.id,
                {
                    "type": "notification",
                    "notification": {
                        "id": notification.id if notification else None,
                        "ntype": ntype,
                        "title": title,
                        "body": body,
                        "link": link,
                    },
                },
            )
        )

    if _pref_enabled(target, ntype, "email") and target.is_verified:
        send_email(target.email, email_subject or title, f"{title}\n\n{body}")

    return notification


def asyncio_run_safely(coro) -> None:
    """Push a WebSocket message from sync code (no loop running)."""
    import asyncio

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(coro)
        return
    loop.create_task(coro)

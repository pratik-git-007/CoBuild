"""FR-7: Notifications — in-app list, read state, preferences, daily caps."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Notification, User
from ..schemas import NotificationOut

router = APIRouter(prefix="/api/notifications", tags=["notifications"])

DEFAULT_PREFS = {
    "match": {"in_app": True, "email": True},
    "interest": {"in_app": True, "email": True},
    "message": {"in_app": True, "email": False},
    "reminder": {"in_app": True, "email": True},
    "suggestion": {"in_app": True, "email": False},
    "rating": {"in_app": True, "email": True},
}


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    unread_only: bool = False,
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = db.execute(
        stmt.order_by(Notification.created_at.desc()).limit(min(limit, 200))
    ).scalars().all()
    return [NotificationOut.model_validate(r) for r in rows]


@router.get("/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from sqlalchemy import func

    count = db.execute(
        select(func.count(Notification.id)).where(
            Notification.user_id == user.id, Notification.read_at.is_(None)
        )
    ).scalar_one()
    return {"count": count}


@router.post("/{notification_id}/read")
def mark_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    if n.read_at is None:
        import datetime as dt

        n.read_at = dt.datetime.now(dt.timezone.utc)
        db.commit()
    return {"status": "read"}


@router.post("/read-all")
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    import datetime as dt

    db.query(Notification).filter(
        Notification.user_id == user.id, Notification.read_at.is_(None)
    ).update({"read_at": dt.datetime.now(dt.timezone.utc)}, synchronize_session=False)
    db.commit()
    return {"status": "read"}


@router.get("/preferences")
def get_prefs(user: User = Depends(get_current_user)):
    """FR-7.3: which notifications a user receives."""
    merged = dict(DEFAULT_PREFS)
    merged.update(user.notification_prefs or {})
    return merged


@router.put("/preferences")
def set_prefs(
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prefs = dict(user.notification_prefs or {})
    for ntype, value in payload.items():
        if ntype in DEFAULT_PREFS and isinstance(value, dict):
            prefs[ntype] = {
                "in_app": bool(value.get("in_app", True)),
                "email": bool(value.get("email", False)),
            }
    user.notification_prefs = prefs
    db.commit()
    merged = dict(DEFAULT_PREFS)
    merged.update(prefs)
    return merged

"""FR-10.1: users report profiles, projects, and messages."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_verified_user
from ..models import Message, Project, Report, User
from ..schemas import ReportIn, ReportOut

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportIn,
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    # Validate the target exists
    if payload.target_type == "profile":
        target = db.get(User, payload.target_id)
    elif payload.target_type == "project":
        target = db.get(Project, payload.target_id)
    else:
        target = db.get(Message, payload.target_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report target not found")
    if payload.target_type == "profile" and target.id == user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot report yourself")

    existing = db.execute(
        select(Report).where(
            Report.reporter_id == user.id,
            Report.target_type == payload.target_type,
            Report.target_id == payload.target_id,
            Report.status == "open",
        )
    ).first()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "You already reported this")

    report = Report(
        reporter_id=user.id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        reason=payload.reason.strip(),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return ReportOut.model_validate(report)


@router.get("/mine", response_model=list[ReportOut])
def my_reports(
    user: User = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Report)
        .where(Report.reporter_id == user.id)
        .order_by(Report.created_at.desc())
    ).scalars().all()
    return [ReportOut.model_validate(r) for r in rows]

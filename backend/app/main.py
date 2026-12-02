"""Teammate Finder Platform — FastAPI entry point.

Run:  uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .database import SessionLocal, init_db
from .models import Chat, ChatMember, Match, MatchStatus, Notification, User
from .routers import (
    admin,
    auth,
    chats,
    matches,
    notifications,
    profiles,
    projects,
    ratings,
    reports,
    skills,
    suggestions,
    swipes,
)
from .security import decode_access_token
from .ws import manager

logging.basicConfig(level=logging.INFO)
settings = get_settings()

app = FastAPI(title=settings.app_name, version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    from .seed import ensure_seed

    ensure_seed()
    # Spread canonical alias lists onto the skill rows (idempotent).
    from .matching.seed_aliases import ensure_skill_aliases

    ensure_skill_aliases()
    # Step 4: background worker owns score writes; the API only reads.
    from .matching.recompute import start_worker

    app.state.match_worker = start_worker()
    app.state.maintenance_task = asyncio.get_event_loop().create_task(
        maintenance_loop()
    )


@app.on_event("shutdown")
async def on_shutdown() -> None:
    from .matching.recompute import stop_worker

    stop_worker()
    task = getattr(app.state, "maintenance_task", None)
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


# --------------------------------------------------------------------------- #
# Real-time channel (FR-6 / FR-7): chat messages + notifications
# --------------------------------------------------------------------------- #
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    token = websocket.query_params.get("token") or ""
    user_id = decode_access_token(token)
    if user_id is None:
        await websocket.close(code=4401)
        return
    await manager.connect(user_id, websocket)
    try:
        while True:
            # Keep-alive; client messages (typing etc.) are ignored for MVP
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(user_id, websocket)


# --------------------------------------------------------------------------- #
# FR-6.4: 48h inactivity reminder + configurable match expiry
# --------------------------------------------------------------------------- #
async def maintenance_loop() -> None:
    while True:
        try:
            await asyncio.sleep(60)
            _run_maintenance()
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover
            logging.exception("maintenance tick failed")


def _run_maintenance() -> None:
    from .notify import notify

    now = dt.datetime.now(dt.timezone.utc)
    db = SessionLocal()
    try:
        matches = db.execute(
            __import__("sqlalchemy").select(Match).where(
                Match.status == MatchStatus.ACTIVE
            )
        ).scalars().all()
        for match in matches:
            last = match.last_activity_at or match.created_at
            if last.tzinfo is None:
                last = last.replace(tzinfo=dt.timezone.utc)
            idle_hours = (now - last).total_seconds() / 3600

            # 48-hour no-message reminder
            if 48 <= idle_hours < 72:
                already = db.query(Notification).filter(
                    Notification.user_id == match.candidate_id,
                    Notification.type == "reminder",
                    Notification.link == f"/matches/{match.id}",
                ).first()
                if already is None:
                    project_title = match.project.title if match.project else "your match"
                    notify(
                        db, match.candidate_id, "reminder",
                        "Your match is waiting",
                        f"No messages on “{project_title}” for 48 hours — say hello!",
                        link=f"/matches/{match.id}",
                    )
                    owner = match.project.owner_id if match.project else None
                    if owner:
                        notify(
                            db, owner, "reminder",
                            "Your match is waiting",
                            f"No messages on “{project_title}” for 48 hours — say hello!",
                            link=f"/matches/{match.id}",
                        )
                    db.commit()

            # Expiry after configurable inactivity (default 7 days)
            if idle_hours >= settings.match_inactivity_expire_hours:
                match.status = MatchStatus.EXPIRED
                db.commit()
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Routers
# --------------------------------------------------------------------------- #
for router in (
    auth.router,
    profiles.router,
    skills.router,
    projects.router,
    suggestions.router,
    swipes.router,
    matches.router,
    chats.router,
    notifications.router,
    ratings.router,
    reports.router,
    admin.router,
):
    app.include_router(router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name}

"""FR-1: User accounts and authentication.

FR-1.1 email/password + Google OAuth, FR-1.2 email verification before
swiping/posting, FR-1.3 login/logout/password reset, FR-1.4 account & data
deletion, FR-1.5 optional college-email-domain restriction.
"""
from __future__ import annotations

import datetime as dt

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import User, UserStatus
from ..notify import send_email
from ..ratelimit import limit_auth, limit_signup
from ..schemas import (
    ForgotPasswordIn,
    LoginIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    VerifyEmailIn,
)
from ..security import (
    create_access_token,
    hash_password,
    random_token,
    verify_password,
)
from ..serializers import self_out

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_college_domain(email: str) -> None:
    """FR-1.5: optionally restrict a community to a college email domain."""
    domain = settings.college_email_domain.strip().lower()
    if domain and not email.lower().endswith(domain):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"This community is restricted to {domain} addresses.",
        )


def _send_verification(user: User, db: Session) -> str | None:
    user.verification_token = random_token()
    db.add(user)
    db.commit()
    link = f"http://localhost:3000/verify-email?token={user.verification_token}"
    send_email(
        user.email,
        "Verify your Teammate Finder email",
        f"Hi {user.name},\n\nVerify your email to start swiping:\n{link}\n\n"
        f"(Dev token: {user.verification_token})",
    )
    return user.verification_token


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)):
    limit_signup(_client_ip(request))
    limit_auth(_client_ip(request))

    _check_college_domain(payload.email)
    existing = db.execute(
        select(User).where(User.email == payload.email.lower())
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        name=payload.name.strip(),
        is_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Dev convenience: return the token so the flow is testable without SMTP
    token = create_access_token(user.id)
    _send_verification(user, db)
    return TokenOut(access_token=token, user=self_out(user))


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)):
    limit_auth(_client_ip(request))
    user = db.execute(
        select(User).where(User.email == payload.email.lower())
    ).scalar_one_or_none()
    if user is None or not user.password_hash or not verify_password(
        payload.password, user.password_hash
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if user.status == UserStatus.BANNED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account banned")
    if user.status == UserStatus.SUSPENDED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account suspended")
    return TokenOut(access_token=create_access_token(user.id), user=self_out(user))


@router.post("/verify-email", response_model=TokenOut)
def verify_email(payload: VerifyEmailIn, db: Session = Depends(get_db)):
    user = db.execute(
        select(User).where(User.verification_token == payload.token)
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid verification token")
    user.is_verified = True
    user.verification_token = None
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(user.id), user=self_out(user))


@router.post("/resend-verification")
def resend_verification(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.is_verified:
        return {"status": "already_verified"}
    _send_verification(user, db)
    return {"status": "sent", "dev_token": user.verification_token}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    user = db.execute(
        select(User).where(User.email == payload.email.lower())
    ).scalar_one_or_none()
    # Always return the same shape to avoid account enumeration
    if user is not None and user.password_hash:
        user.reset_token = random_token()
        user.reset_token_expires = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)
        db.commit()
        link = f"http://localhost:3000/reset-password?token={user.reset_token}"
        send_email(
            user.email,
            "Reset your Teammate Finder password",
            f"Reset your password:\n{link}\n\n(Dev token: {user.reset_token})",
        )
    return {"status": "sent"}


@router.post("/reset-password", response_model=TokenOut)
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    user = db.execute(
        select(User).where(User.reset_token == payload.token)
    ).scalar_one_or_none()
    if user is None or user.reset_token_expires is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid reset token")
    expires = user.reset_token_expires
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=dt.timezone.utc)
    if expires < dt.datetime.now(dt.timezone.utc):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Reset token expired")
    user.password_hash = hash_password(payload.password)
    user.reset_token = None
    user.reset_token_expires = None
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(user.id), user=self_out(user))


# --------------------------------------------------------------------------- #
# Google OAuth (FR-1.1)
# --------------------------------------------------------------------------- #
@router.get("/google")
def google_start():
    if not settings.google_client_id:
        raise HTTPException(
            status.HTTP_501_NOT_IMPLEMENTED,
            "Google OAuth is not configured. Set GOOGLE_CLIENT_ID / "
            "GOOGLE_CLIENT_SECRET in backend/.env",
        )
    url = (
        "https://accounts.google.com/o/oauth2/v2/auth"
        f"?client_id={settings.google_client_id}"
        f"&redirect_uri={settings.google_redirect_uri}"
        "&response_type=code&scope=openid%20email%20profile"
        "&access_type=online&prompt=select_account"
    )
    return RedirectResponse(url)


@router.get("/google/callback", response_model=TokenOut)
def google_callback(code: str = "", db: Session = Depends(get_db)):
    if not settings.google_client_id or not code:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "OAuth not configured")
    with httpx.Client(timeout=15) as client:
        tokens = client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if tokens.status_code != 200:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Google sign-in failed")
        info = client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {tokens.json()['access_token']}"},
        )
        if info.status_code != 200:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Google sign-in failed")
        profile = info.json()

    _check_college_domain(profile.get("email", ""))
    user = db.execute(
        select(User).where(User.google_id == profile.get("sub"))
    ).scalar_one_or_none()
    if user is None:
        email = (profile.get("email") or "").lower()
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user is None:
            user = User(
                email=email,
                google_id=profile.get("sub"),
                name=profile.get("name") or email.split("@")[0],
                is_verified=bool(profile.get("email_verified")),
            )
            db.add(user)
        else:
            user.google_id = profile.get("sub")
            if profile.get("email_verified"):
                user.is_verified = True
        db.commit()
        db.refresh(user)
    return TokenOut(access_token=create_access_token(user.id), user=self_out(user))


# --------------------------------------------------------------------------- #
# FR-1.4 account deletion / NFR-11 data export
# --------------------------------------------------------------------------- #
@router.delete("/account")
def delete_account(
    password: str = "",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete the account and associated personal data (FR-1.4 / NFR-11).

    OAuth accounts delete without a password; password accounts must confirm.
    """
    if user.password_hash and not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password incorrect")

    from ..models import (
        ChatMember,
        Message,
        OwnerDecision,
        ProofLink,
        Rating,
        Report,
        Swipe,
        UserSkill,
    )

    # Anonymise content authored by the user, remove personal data
    db.query(Message).filter(Message.sender_id == user.id).update(
        {"text": "[removed]"}, synchronize_session=False
    )
    db.query(Report).filter(Report.reporter_id == user.id).update(
        {"reporter_id": 0}, synchronize_session=False
    )
    db.query(ChatMember).filter(ChatMember.user_id == user.id).delete(
        synchronize_session=False
    )
    db.query(Rating).filter(
        (Rating.rater_id == user.id) | (Rating.ratee_id == user.id)
    ).delete(synchronize_session=False)
    db.query(OwnerDecision).filter(OwnerDecision.candidate_id == user.id).delete(
        synchronize_session=False
    )
    db.query(Swipe).filter(Swipe.user_id == user.id).delete(synchronize_session=False)
    db.query(ProofLink).filter(ProofLink.user_id == user.id).delete(
        synchronize_session=False
    )
    db.query(UserSkill).filter(UserSkill.user_id == user.id).delete(
        synchronize_session=False
    )

    db.delete(user)  # cascades to their projects
    db.commit()
    return {"status": "deleted"}

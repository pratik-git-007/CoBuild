"""Password hashing (NFR-5: strong salted hash) and JWT helpers.

Uses hashlib.scrypt from the stdlib — memory-hard, no extra dependency.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from .config import get_settings

settings = get_settings()

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_KEY_LEN = 32


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=_KEY_LEN
    )
    return f"scrypt${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_b64, digest_b64 = stored.split("$")
        if algo != "scrypt":
            return False
        digest = hashlib.scrypt(
            password.encode(),
            salt=_unb64(salt_b64),
            n=_SCRYPT_N,
            r=_SCRYPT_R,
            p=_SCRYPT_P,
            dklen=_KEY_LEN,
        )
        return hmac.compare_digest(digest, _unb64(digest_b64))
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# Minimal HS256 JWT
# --------------------------------------------------------------------------- #
def _sign(payload: dict) -> str:
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    msg = f"{header}.{body}".encode()
    sig = hmac.new(settings.secret_key.encode(), msg, hashlib.sha256).digest()
    return f"{header}.{body}.{_b64(sig)}"


def create_access_token(user_id: int, expires_minutes: int | None = None) -> str:
    minutes = expires_minutes or settings.access_token_expire_minutes
    now = int(time.time())
    return _sign({"sub": str(user_id), "iat": now, "exp": now + minutes * 60})


def decode_access_token(token: str) -> int | None:
    try:
        header, body, sig = token.split(".")
        msg = f"{header}.{body}".encode()
        expected = hmac.new(settings.secret_key.encode(), msg, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(sig)):
            return None
        payload = json.loads(_unb64(body))
        if payload.get("exp", 0) < time.time():
            return None
        return int(payload["sub"])
    except Exception:
        return None


def random_token() -> str:
    return secrets.token_hex(24)

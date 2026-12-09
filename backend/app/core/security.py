"""
Password hashing (stdlib scrypt) and session tokens (HS256 JWT).
"""
import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt

from app.core.config import settings

# scrypt cost: n=2**14 ≈ 16 MB RAM, ~50 ms — fine for the Render free tier.
_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return "scrypt${}${}".format(
        base64.b64encode(salt).decode(), base64.b64encode(digest).decode()
    )


def verify_password(password: str, stored: Optional[str]) -> bool:
    if not stored:
        return False
    try:
        scheme, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(
            password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=len(expected)
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user_id: int, token_version: int = 0) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "tv": token_version,
        "iat": now,
        "exp": now + timedelta(days=settings.JWT_EXPIRE_DAYS),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def decode_access_token(token: str) -> Optional[tuple[int, int]]:
    """Returns (user id, token version), or None if invalid/expired."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
        if "pur" in payload:  # single-purpose email tokens are never sessions
            return None
        return int(payload["sub"]), int(payload.get("tv", 0))
    except Exception:
        return None


# ---- Single-purpose tokens for emailed links (verify email, reset password) ----

def create_email_token(purpose: str, user_id: int, minutes: int, **claims) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "pur": purpose,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
        **claims,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def decode_email_token(token: str, purpose: str) -> Optional[dict]:
    """Payload if the token is valid, unexpired and made for `purpose`, else None."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except Exception:
        return None
    if payload.get("pur") != purpose or "sub" not in payload:
        return None
    return payload


def password_fingerprint(password_hash: Optional[str]) -> str:
    """Changes whenever the password does, which makes a reset link single-use."""
    return hashlib.sha256((password_hash or "none").encode()).hexdigest()[:16]

"""Auth primitives: argon2id password hashing, short-lived JWT access tokens, rotating refresh
tokens (hashed at rest, reuse detection), httpOnly cookies, Redis rate limiting."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Response
from redis import Redis
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from isnad.config import get_settings
from isnad.db.models import RefreshToken

ACCESS_COOKIE, REFRESH_COOKIE = "isnad_access", "isnad_refresh"
_ph = PasswordHasher()  # argon2id with library defaults (OWASP-recommended parameters)


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return _ph.verify(hashed, pw)
    except VerificationError:
        return False


def create_access_token(user_id: str, role: str) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    return jwt.encode({"sub": user_id, "role": role, "iat": now, "type": "access",
                       "exp": now + timedelta(minutes=s.access_token_minutes)}, s.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        claims = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        return claims if claims.get("type") == "access" else None
    except jwt.PyJWTError:
        return None


def _sha256(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_refresh_token(db: Session, user_id: str, family: str | None = None) -> str:
    raw = secrets.token_urlsafe(48)
    db.add(RefreshToken(id=str(uuid.uuid4()), user_id=user_id, family=family or str(uuid.uuid4()),
                        token_hash=_sha256(raw),
                        expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days)))
    return raw


def rotate_refresh_token(db: Session, raw: str) -> tuple[str, str] | None:
    """Return (user_id, new_raw_token), or None. Reusing a revoked token revokes its whole family
    (a stolen refresh token gets the attacker and the victim logged out, limiting damage)."""
    tok = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == _sha256(raw)))
    if tok is None:
        return None
    if tok.revoked or tok.expires_at < datetime.now(UTC):
        if tok.revoked:
            db.execute(update(RefreshToken).where(RefreshToken.family == tok.family).values(revoked=True))
        return None
    tok.revoked = True
    return tok.user_id, issue_refresh_token(db, tok.user_id, tok.family)


def revoke_refresh_token(db: Session, raw: str) -> None:
    db.execute(update(RefreshToken).where(RefreshToken.token_hash == _sha256(raw)).values(revoked=True))


def set_auth_cookies(resp: Response, access: str, refresh: str) -> None:
    s = get_settings()
    common = {"httponly": True, "secure": s.cookie_secure, "samesite": "lax"}
    resp.set_cookie(ACCESS_COOKIE, access, max_age=s.access_token_minutes * 60, path="/", **common)
    resp.set_cookie(REFRESH_COOKIE, refresh, max_age=s.refresh_token_days * 86400, path="/api/auth", **common)


def clear_auth_cookies(resp: Response) -> None:
    resp.delete_cookie(ACCESS_COOKIE, path="/")
    resp.delete_cookie(REFRESH_COOKIE, path="/api/auth")


@lru_cache
def redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, decode_responses=True)


def rate_limit(key: str, limit: int, window_s: int) -> tuple[bool, int]:
    """Fixed-window counter. Returns (allowed, remaining). Fails open if Redis is down."""
    bucket = f"rl:{key}:{int(datetime.now(UTC).timestamp()) // window_s}"
    try:
        pipe = redis().pipeline()
        pipe.incr(bucket)
        pipe.expire(bucket, window_s)
        count = pipe.execute()[0]
    except Exception:  # noqa: BLE001
        return True, limit
    return count <= limit, max(0, limit - count)

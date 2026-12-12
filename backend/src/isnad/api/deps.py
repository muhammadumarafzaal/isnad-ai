from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from isnad.api.security import ACCESS_COOKIE, decode_access_token, rate_limit
from isnad.config import get_settings
from isnad.db.models import User
from isnad.db.session import get_sessionmaker


def get_db() -> Iterator[Session]:
    with get_sessionmaker()() as s:
        yield s


@dataclass
class Principal:
    user_id: str | None  # None == guest
    role: str = "guest"

    @property
    def is_guest(self) -> bool:
        return self.user_id is None


def _token(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:]
    return request.cookies.get(ACCESS_COOKIE)


def get_principal(request: Request) -> Principal:
    tok = _token(request)
    claims = decode_access_token(tok) if tok else None
    return Principal(claims["sub"], claims.get("role", "user")) if claims else Principal(None)


def require_user(p: Principal = Depends(get_principal), db: Session = Depends(get_db)) -> User:
    if p.is_guest:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required")
    user = db.get(User, p.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found")
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return user


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def chat_quota(request: Request, p: Principal = Depends(get_principal)) -> Principal:
    """Daily question quota (guests by IP, users by id) + burst limit of 10/minute."""
    s = get_settings()
    who = f"u:{p.user_id}" if p.user_id else f"ip:{client_ip(request)}"
    ok_burst, _ = rate_limit(f"burst:{who}", 10, 60)
    ok_day, remaining = rate_limit(f"day:{who}", s.guest_daily_limit if p.is_guest else s.user_daily_limit, 86400)
    if not (ok_burst and ok_day):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Daily limit reached. Sign in for more questions." if p.is_guest and not ok_day
                            else "Too many requests, please slow down.")
    request.state.quota_remaining = remaining
    return p


def auth_rate_limit(request: Request) -> None:
    """Brute-force protection for login/register: 10 attempts per IP per 15 minutes."""
    ok, _ = rate_limit(f"auth:{client_ip(request)}", 10, 900)
    if not ok:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts, try again later.")

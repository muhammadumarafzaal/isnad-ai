from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from isnad.api.deps import auth_rate_limit, get_db, require_user
from isnad.api.security import (
    REFRESH_COOKIE,
    clear_auth_cookies,
    create_access_token,
    hash_password,
    issue_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
    set_auth_cookies,
    verify_password,
)
from isnad.config import get_settings
from isnad.db.models import User

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class GoogleIn(BaseModel):
    credential: str  # ID token from Google Identity Services


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    role: str
    provider: str


def _session(resp: Response, db: Session, user: User) -> UserOut:
    db.flush()  # the user row must exist before its refresh token (FK; no ORM relationship orders them)
    refresh = issue_refresh_token(db, user.id)
    db.commit()
    set_auth_cookies(resp, create_access_token(user.id, user.role), refresh)
    return UserOut(id=user.id, email=user.email, name=user.name, role=user.role, provider=user.provider)


def _find(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


@router.post("/register", response_model=UserOut, dependencies=[Depends(auth_rate_limit)])
def register(body: RegisterIn, resp: Response, db: Session = Depends(get_db)) -> UserOut:
    if _find(db, body.email):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(id=str(uuid.uuid4()), email=body.email.lower(), name=body.name.strip(),
                password_hash=hash_password(body.password), provider="password")
    db.add(user)
    return _session(resp, db, user)


@router.post("/login", response_model=UserOut, dependencies=[Depends(auth_rate_limit)])
def login(body: LoginIn, resp: Response, db: Session = Depends(get_db)) -> UserOut:
    user = _find(db, body.email)
    # same error for unknown email and wrong password: no account enumeration
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return _session(resp, db, user)


@router.post("/google", response_model=UserOut, dependencies=[Depends(auth_rate_limit)])
def google(body: GoogleIn, resp: Response, db: Session = Depends(get_db)) -> UserOut:
    client_id = get_settings().google_client_id
    if not client_id:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google sign-in is not configured")
    from google.auth.transport import requests as g_requests
    from google.oauth2 import id_token

    try:
        info = id_token.verify_oauth2_token(body.credential, g_requests.Request(), client_id)
    except ValueError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google credential") from e
    if not info.get("email_verified"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google email not verified")
    user = _find(db, info["email"])
    if user is None:
        user = User(id=str(uuid.uuid4()), email=info["email"].lower(), name=info.get("name") or info["email"],
                    provider="google")
        db.add(user)
    return _session(resp, db, user)


@router.post("/refresh", response_model=UserOut)
def refresh(request: Request, resp: Response, db: Session = Depends(get_db)) -> UserOut:
    raw = request.cookies.get(REFRESH_COOKIE)
    rotated = rotate_refresh_token(db, raw) if raw else None
    if not rotated:
        db.commit()  # persist family revocation on reuse
        clear_auth_cookies(resp)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    user_id, new_raw = rotated
    user = db.get(User, user_id)
    db.commit()
    set_auth_cookies(resp, create_access_token(user.id, user.role), new_raw)
    return UserOut(id=user.id, email=user.email, name=user.name, role=user.role, provider=user.provider)


@router.post("/logout", status_code=204)
def logout(request: Request, resp: Response, db: Session = Depends(get_db)) -> None:
    if raw := request.cookies.get(REFRESH_COOKIE):
        revoke_refresh_token(db, raw)
        db.commit()
    clear_auth_cookies(resp)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(require_user)) -> UserOut:
    return UserOut(id=user.id, email=user.email, name=user.name, role=user.role, provider=user.provider)

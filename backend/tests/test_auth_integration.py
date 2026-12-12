"""Auth flow against the real Postgres + Redis (docker compose). Skipped if they're not running.
TestClient is used WITHOUT a context manager, so the app lifespan (model warm-up) doesn't run."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from isnad.api.security import REFRESH_COOKIE
from isnad.db.session import get_engine


def _db_up() -> bool:
    try:
        with get_engine().connect() as c:
            c.execute(text("select 1 from users limit 1"))
        return True
    except Exception:  # noqa: BLE001
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="Postgres not running / not migrated")


@pytest.fixture
def client():
    from isnad.api.main import app

    return TestClient(app, headers={"x-forwarded-for": f"10.0.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}"})


def test_register_me_refresh_reuse_logout(client):
    email = f"test-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "name": "Test", "password": "s3cure-passw0rd"})
    assert r.status_code == 200, r.text
    assert r.json()["email"] == email
    assert client.get("/api/auth/me").json()["email"] == email

    old_refresh = client.cookies.get(REFRESH_COOKIE)
    assert client.post("/api/auth/refresh").status_code == 200  # rotation
    new_refresh = client.cookies.get(REFRESH_COOKIE)
    assert new_refresh and new_refresh != old_refresh

    # replaying the rotated-out token = theft signal -> whole family revoked
    attacker = TestClient(client.app)
    attacker.cookies.set(REFRESH_COOKIE, old_refresh, path="/api/auth")
    assert attacker.post("/api/auth/refresh").status_code == 401
    client.cookies.set(REFRESH_COOKIE, new_refresh, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401  # legit session was revoked too

    assert client.post("/api/auth/logout").status_code == 204


def test_duplicate_email_and_bad_password(client):
    email = f"dup-{uuid.uuid4().hex[:8]}@example.com"
    body = {"email": email, "name": "A", "password": "s3cure-passw0rd"}
    assert client.post("/api/auth/register", json=body).status_code == 200
    assert client.post("/api/auth/register", json=body).status_code == 409
    r = client.post("/api/auth/login", json={"email": email, "password": "wrong-password"})
    assert r.status_code == 401 and r.json()["detail"] == "Invalid email or password"


def test_protected_routes_require_auth(client):
    assert client.get("/api/conversations").status_code == 401
    assert client.get("/api/bookmarks").status_code == 401


def test_weak_password_rejected(client):
    r = client.post("/api/auth/register", json={"email": "x@example.com", "name": "x", "password": "short"})
    assert r.status_code == 422

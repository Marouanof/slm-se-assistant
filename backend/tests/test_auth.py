"""Auth tests: bcrypt hashing, JWT issuing and route-level enforcement."""

from __future__ import annotations

import base64
import hashlib
import os

from api.auth import _verify_pbkdf2, hash_password, verify_password
from config import settings


def test_hash_password_is_bcrypt():
    hashed = hash_password("password")
    assert hashed.startswith("$2")
    assert verify_password("password", hashed)
    assert not verify_password("wrong", hashed)


def test_verify_password_accepts_legacy_pbkdf2():
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", b"legacy", salt, 120_000)
    stored = base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()
    assert _verify_pbkdf2("legacy", stored)
    assert verify_password("legacy", stored)
    assert not verify_password("nope", stored)


def test_verify_password_rejects_bad_format():
    assert verify_password("x", "not-a-valid-format") is False


def test_login_returns_jwt(client):
    resp = client.post(
        "/api/auth/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert resp.status_code == 200
    assert resp.json()["token"]
    assert resp.json()["user"]["email"] == settings.admin_email


def test_login_rejects_wrong_password(client):
    resp = client.post(
        "/api/auth/login",
        json={"email": settings.admin_email, "password": "wrong"},
    )
    assert resp.status_code == 401


def test_login_rejects_unknown_user(client):
    resp = client.post("/api/auth/login", json={"email": "nobody@test.local", "password": "x"})
    assert resp.status_code == 401


def test_me_requires_token(client):
    # The shared test client carries a valid token by default; an explicit
    # empty header overrides it and must be rejected.
    assert client.get("/api/auth/me", headers={"Authorization": ""}).status_code == 401


def test_protected_routes_require_token(client):
    assert client.get("/api/repos", headers={"Authorization": ""}).status_code == 401
    assert client.get("/api/settings/github", headers={"Authorization": ""}).status_code == 401


def test_me_returns_user_with_token(client, auth_headers):
    resp = client.get("/api/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["email"] == settings.admin_email


def test_me_rejects_invalid_token(client):
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_logout(client):
    assert client.post("/api/auth/logout").json() == {"ok": True}


def test_login_writes_audit_row(client, auth_headers):
    from sqlmodel import Session, select

    from db.models import AuditLog
    from db.session import engine

    with Session(engine) as session:
        row = session.exec(select(AuditLog).where(AuditLog.action == "login")).first()
    assert row is not None

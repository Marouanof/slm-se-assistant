"""Auth tests: local-first onboarding setup, salted bcrypt hashing, recovery keys, and JWT guards."""

from __future__ import annotations

import base64
import hashlib
import os

from fastapi.testclient import TestClient

from api import auth as auth_api
from api.auth import _verify_pbkdf2, hash_password, normalize_recovery_key, verify_password
from tests.conftest import TEST_LOCAL_SECRET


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


def test_normalize_recovery_key():
    assert normalize_recovery_key(" dslm-ab12-cd34 ") == "DSLMAB12CD34"


def test_legacy_email_login_removed(client):
    resp = client.post("/api/auth/login", json={"email": "admin@devslm.local", "password": "x"})
    assert resp.status_code in (404, 405)


def test_status_after_setup(client):
    resp = client.get("/api/auth/status", headers={"Authorization": ""})
    assert resp.status_code == 200
    body = resp.json()
    assert body["setupRequired"] is False
    assert body["onboardingCompleted"] is True
    assert body["authMode"] == "password"
    assert body["recoveryKeyConfigured"] is True


def test_setup_cannot_overwrite_existing_lock(client):
    resp = client.post(
        "/api/auth/setup",
        json={"mode": "password", "secret": "new-password-123", "confirmSecret": "new-password-123"},
    )
    assert resp.status_code == 409


def test_unlock_returns_jwt(client):
    auth_api._reset_failed_attempts()
    resp = client.post("/api/auth/unlock", json={"secret": TEST_LOCAL_SECRET})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token"]
    assert body["onboardingCompleted"] is True
    assert body["authMode"] == "password"


def test_unlock_rejects_wrong_secret(client):
    auth_api._reset_failed_attempts()
    resp = client.post("/api/auth/unlock", json={"secret": "definitely-wrong"})
    assert resp.status_code == 401
    auth_api._reset_failed_attempts()


def test_unlock_rate_limits_after_repeated_failures(client):
    auth_api._reset_failed_attempts()
    for _ in range(auth_api._MAX_FAILED_ATTEMPTS):
        r = client.post("/api/auth/unlock", json={"secret": "wrong"})
        assert r.status_code == 401
    blocked = client.post("/api/auth/unlock", json={"secret": TEST_LOCAL_SECRET})
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["error"]["code"] == "TOO_MANY_ATTEMPTS"
    auth_api._reset_failed_attempts()


def test_me_requires_token(client):
    assert client.get("/api/auth/me", headers={"Authorization": ""}).status_code == 401


def test_protected_routes_require_token(client):
    assert client.get("/api/repos", headers={"Authorization": ""}).status_code == 401
    assert client.get("/api/settings/github", headers={"Authorization": ""}).status_code == 401


def test_me_returns_local_profile(client, auth_headers):
    resp = client.get("/api/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["authMode"] == "password"
    assert body["recoveryKeyConfigured"] is True


def test_me_rejects_invalid_token(client):
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_logout(client):
    assert client.post("/api/auth/logout").json() == {"ok": True}


def test_onboarding_restart_and_complete(client):
    r1 = client.post("/api/auth/restart-onboarding")
    assert r1.status_code == 200
    assert r1.json()["onboardingCompleted"] is False

    status = client.get("/api/auth/status").json()
    assert status["onboardingCompleted"] is False
    assert status["setupRequired"] is False

    r2 = client.post("/api/auth/complete-onboarding")
    assert r2.status_code == 200
    assert r2.json()["onboardingCompleted"] is True


def test_change_credential_mode_and_token_rotation(client):
    auth_api._reset_failed_attempts()
    old_token = client.headers["Authorization"]

    # Switch from password to PIN.
    r_bad = client.post(
        "/api/auth/change-password",
        json={"currentPassword": TEST_LOCAL_SECRET, "newPassword": "abcd", "mode": "pin"},
    )
    assert r_bad.status_code == 400

    r = client.post(
        "/api/auth/change-password",
        json={"currentPassword": TEST_LOCAL_SECRET, "newPassword": "4829", "mode": "pin"},
    )
    assert r.status_code == 200
    assert r.json()["authMode"] == "pin"
    new_token = f"Bearer {r.json()['token']}"

    # Previous JWT is revoked by the auth epoch bump.
    assert client.get("/api/auth/me", headers={"Authorization": old_token}).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": new_token}).status_code == 200

    # Restore original test password so other tests stay unaffected.
    restore = client.post(
        "/api/auth/change-password",
        headers={"Authorization": new_token},
        json={"currentPassword": "4829", "newPassword": TEST_LOCAL_SECRET, "mode": "password"},
    )
    assert restore.status_code == 200
    client.headers["Authorization"] = f"Bearer {restore.json()['token']}"


def test_regenerate_and_reset_with_recovery_key(client):
    auth_api._reset_failed_attempts()
    regen = client.post(
        "/api/auth/regenerate-recovery-key",
        json={"currentPassword": TEST_LOCAL_SECRET},
    )
    assert regen.status_code == 200
    key = regen.json()["recoveryKey"]
    assert key.startswith("DSLM-")

    bad = client.post(
        "/api/auth/reset-with-recovery",
        json={
            "recoveryKey": "DSLM-0000-0000-0000-0000",
            "mode": "password",
            "newSecret": "replacement-pass",
            "confirmSecret": "replacement-pass",
        },
    )
    assert bad.status_code == 401
    auth_api._reset_failed_attempts()

    ok = client.post(
        "/api/auth/reset-with-recovery",
        json={
            "recoveryKey": key,
            "mode": "password",
            "newSecret": "replacement-pass",
            "confirmSecret": "replacement-pass",
        },
    )
    assert ok.status_code == 200
    new_key = ok.json()["recoveryKey"]
    assert new_key != key
    new_token = f"Bearer {ok.json()['token']}"

    # Old recovery key is single-use and cannot be reused.
    reuse = client.post(
        "/api/auth/reset-with-recovery",
        json={
            "recoveryKey": key,
            "mode": "password",
            "newSecret": "another-pass",
            "confirmSecret": "another-pass",
        },
    )
    assert reuse.status_code == 401
    auth_api._reset_failed_attempts()

    # Restore original password on the shared test client.
    restore = client.post(
        "/api/auth/change-password",
        headers={"Authorization": new_token},
        json={"currentPassword": "replacement-pass", "newPassword": TEST_LOCAL_SECRET, "mode": "password"},
    )
    assert restore.status_code == 200
    client.headers["Authorization"] = f"Bearer {restore.json()['token']}"


def test_reset_local_clears_credentials_and_allows_fresh_setup(client):
    from main import app

    fresh = TestClient(app)
    assert fresh.post("/api/auth/reset-local", json={"confirm": "NO"}).status_code == 400

    res = fresh.post("/api/auth/reset-local", json={"confirm": "RESET"})
    assert res.status_code == 200
    assert res.json()["setupRequired"] is True

    status = fresh.get("/api/auth/status").json()
    assert status["setupRequired"] is True
    assert status["onboardingCompleted"] is False

    # Re-setup works cleanly with a new PIN.
    bad_pin = fresh.post(
        "/api/auth/setup",
        json={"mode": "pin", "secret": "12", "confirmSecret": "12"},
    )
    assert bad_pin.status_code == 400

    setup = fresh.post(
        "/api/auth/setup",
        json={"mode": "password", "secret": TEST_LOCAL_SECRET, "confirmSecret": TEST_LOCAL_SECRET},
    )
    assert setup.status_code == 200
    client.headers["Authorization"] = f"Bearer {setup.json()['token']}"
    client.post("/api/auth/complete-onboarding")
    client.app_recovery_key = setup.json()["recoveryKey"]


def test_unlock_writes_audit_row_without_secret(client):
    from sqlmodel import Session, select

    from db.models import AuditLog
    from db.session import engine

    auth_api._reset_failed_attempts()
    client.post("/api/auth/unlock", json={"secret": TEST_LOCAL_SECRET})

    with Session(engine) as session:
        rows = session.exec(select(AuditLog).where(AuditLog.action == "unlock")).all()
    assert rows
    assert all(TEST_LOCAL_SECRET not in (r.detail or "") for r in rows)

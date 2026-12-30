"""Local-first authentication and onboarding API.

DevSLM runs locally without online accounts or remote authentication.
On first launch the user creates a mandatory local password or PIN, which is
hashed with per-password salted bcrypt and stored on the single local ``User``
record. A single-use recovery key is generated during setup (also stored
bcrypt-hashed) so users can recover access non-destructively offline.

Metadata lives in the existing ``Setting`` table so existing SQLite and
PostgreSQL schemas require no migrations.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

import bcrypt
import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlmodel import Session, select

from config import settings
from db.models import Setting, User
from db.session import get_session
from integrations import github_secrets
from security import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])

_LEGACY_PBKDF2_ITERATIONS = 120_000  # kept only to verify pre-existing hashes
_MAX_FAILED_ATTEMPTS = 5
_LOCKOUT_SECONDS = 30
_MIN_PASSWORD_LEN = 8
_MAX_PASSWORD_BYTES = 72  # bcrypt input limit
_MIN_PIN_LEN = 4
_MAX_PIN_LEN = 12
_PIN_RE = re.compile(r"^[0-9]+$")
_RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I ambiguity
_LOCAL_USER_EMAIL = "local@devslm.local"
_LOCAL_USER_NAME = "Local User"

# Setting table keys (avoids schema migrations on existing databases).
KEY_AUTH_CONFIGURED = "local_auth_configured"
KEY_AUTH_MODE = "local_auth_mode"
KEY_ONBOARDING_COMPLETED = "onboarding_completed"
KEY_RECOVERY_HASH = "local_auth_recovery_hash"
KEY_RECOVERY_CREATED_AT = "local_auth_recovery_created_at"
KEY_AUTH_UPDATED_AT = "local_auth_updated_at"
KEY_AUTH_EPOCH = "local_auth_epoch"

# Lightweight in-process brute-force backoff for unlock & recovery attempts.
_FAILED_ATTEMPTS = 0
_LOCKED_UNTIL: datetime | None = None

AuthMode = Literal["password", "pin"]


def _api_error(status_code: int, code: str, message: str, **extra) -> HTTPException:
    payload: dict = {"code": code, "message": message}
    payload.update(extra)
    return HTTPException(status_code=status_code, detail={"error": payload})


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_setting(session: Session, key: str) -> str | None:
    row = session.get(Setting, key)
    return row.value if row is not None else None


def _set_setting(session: Session, key: str, value: str) -> None:
    row = session.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=value)
    else:
        row.value = value
    session.add(row)


def _delete_setting(session: Session, key: str) -> None:
    row = session.get(Setting, key)
    if row is not None:
        session.delete(row)


def _auth_epoch(session: Session) -> int:
    raw = _get_setting(session, KEY_AUTH_EPOCH)
    try:
        return int(raw) if raw else 1
    except ValueError:
        return 1


def _bump_auth_epoch(session: Session) -> int:
    nxt = _auth_epoch(session) + 1
    _set_setting(session, KEY_AUTH_EPOCH, str(nxt))
    return nxt


def _check_lockout() -> None:
    global _FAILED_ATTEMPTS, _LOCKED_UNTIL
    if _LOCKED_UNTIL is None:
        return
    now = datetime.now(timezone.utc)
    if now < _LOCKED_UNTIL:
        retry_after_ms = int((_LOCKED_UNTIL - now).total_seconds() * 1000)
        raise _api_error(
            429,
            "TOO_MANY_ATTEMPTS",
            f"Too many incorrect attempts. Try again in {max(1, (retry_after_ms + 999) // 1000)}s.",
            retryAfterMs=retry_after_ms,
        )
    _LOCKED_UNTIL = None
    _FAILED_ATTEMPTS = 0


def _record_failed_attempt() -> None:
    global _FAILED_ATTEMPTS, _LOCKED_UNTIL
    _FAILED_ATTEMPTS += 1
    if _FAILED_ATTEMPTS >= _MAX_FAILED_ATTEMPTS:
        _LOCKED_UNTIL = datetime.now(timezone.utc) + timedelta(seconds=_LOCKOUT_SECONDS)


def _reset_failed_attempts() -> None:
    global _FAILED_ATTEMPTS, _LOCKED_UNTIL
    _FAILED_ATTEMPTS = 0
    _LOCKED_UNTIL = None


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def _verify_pbkdf2(password: str, stored: str) -> bool:
    """Legacy format `base64(salt)$base64(dk)` — still verified so old rows work."""
    try:
        salt_b64, dk_b64 = stored.split("$")
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        base64.b64decode(salt_b64),
        _LEGACY_PBKDF2_ITERATIONS,
    )
    return hmac.compare_digest(dk, base64.b64decode(dk_b64))


def verify_password(password: str, stored: str) -> bool:
    if not stored:
        return False
    if stored.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored.encode("utf-8"))
        except ValueError:
            return False
    return _verify_pbkdf2(password, stored)


def generate_recovery_key() -> str:
    groups = [
        "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(4))
        for _ in range(4)
    ]
    return "DSLM-" + "-".join(groups)


def normalize_recovery_key(raw: str) -> str:
    cleaned = re.sub(r"[\s\-]+", "", raw.strip().upper())
    return cleaned


def _validate_secret(mode: AuthMode, secret: str, confirm_secret: str | None = None) -> None:
    if confirm_secret is not None and secret != confirm_secret:
        raise _api_error(400, "SECRET_MISMATCH", "Confirmation does not match.")
    if mode == "pin":
        if not _PIN_RE.match(secret):
            raise _api_error(400, "PIN_INVALID", "PIN must contain digits only.")
        if len(secret) < _MIN_PIN_LEN or len(secret) > _MAX_PIN_LEN:
            raise _api_error(
                400,
                "PIN_INVALID",
                f"PIN must be between {_MIN_PIN_LEN} and {_MAX_PIN_LEN} digits.",
            )
    else:
        if len(secret) < _MIN_PASSWORD_LEN:
            raise _api_error(
                400,
                "PASSWORD_TOO_SHORT",
                f"Password must be at least {_MIN_PASSWORD_LEN} characters.",
            )
        if len(secret.encode("utf-8")) > _MAX_PASSWORD_BYTES:
            raise _api_error(
                400,
                "PASSWORD_TOO_LONG",
                f"Password must be at most {_MAX_PASSWORD_BYTES} bytes.",
            )


def _get_local_user(session: Session) -> User | None:
    user = session.exec(select(User).where(User.email == _LOCAL_USER_EMAIL)).first()
    if user is not None:
        return user
    # Fallback for databases upgraded from the legacy single-admin seed.
    return session.exec(select(User).order_by(User.id)).first()


def _is_configured(session: Session) -> bool:
    if _get_setting(session, KEY_AUTH_CONFIGURED) != "true":
        return False
    user = _get_local_user(session)
    return user is not None and bool(user.password_hash)


def _onboarding_completed(session: Session) -> bool:
    return _get_setting(session, KEY_ONBOARDING_COMPLETED) == "true"


def _current_auth_mode(session: Session) -> AuthMode | None:
    mode = _get_setting(session, KEY_AUTH_MODE)
    if mode in ("password", "pin"):
        return mode  # type: ignore[return-value]
    return "password" if _is_configured(session) else None


def _recovery_configured(session: Session) -> bool:
    return bool(_get_setting(session, KEY_RECOVERY_HASH))


def _user_payload(user: User, session: Session) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "authMode": _current_auth_mode(session),
        "onboardingCompleted": _onboarding_completed(session),
        "recoveryKeyConfigured": _recovery_configured(session),
    }


def create_token(user: User, session: Session | None = None) -> str:
    epoch = _auth_epoch(session) if session is not None else 1
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "epoch": epoch,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def current_user(
    authorization: str = Header(default=""),
    access_token: str | None = Query(default=None),
    session: Session = Depends(get_session),
) -> User:
    # EventSource (SSE GET streams) cannot set headers, so those callers pass
    # ?access_token=…; fetch-based calls use the Authorization header.
    token = authorization.removeprefix("Bearer ").strip() or (access_token or "").strip()
    if not token:
        raise _api_error(401, "UNAUTHORIZED", "Authentication required.")
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise _api_error(401, "INVALID_TOKEN", "Session expired or invalid.")
    if not _is_configured(session):
        raise _api_error(401, "SETUP_REQUIRED", "Local security setup is required.")
    token_epoch = payload.get("epoch")
    if token_epoch is not None and int(token_epoch) != _auth_epoch(session):
        raise _api_error(401, "SESSION_REVOKED", "Credentials were changed. Please unlock again.")
    user = session.get(User, int(payload["sub"]))
    if user is None:
        raise _api_error(401, "UNKNOWN_USER", "Local account not found.")
    return user


# --- Public onboarding & unlock endpoints -------------------------------------------


@router.get("/status")
def auth_status(session: Session = Depends(get_session)):
    configured = _is_configured(session)
    return {
        "setupRequired": not configured,
        "onboardingCompleted": _onboarding_completed(session) if configured else False,
        "authMode": _current_auth_mode(session) if configured else None,
        "recoveryKeyConfigured": _recovery_configured(session) if configured else False,
    }


class SetupBody(BaseModel):
    mode: AuthMode = "password"
    secret: str
    confirmSecret: str


@router.post("/setup")
def setup_local_auth(body: SetupBody, session: Session = Depends(get_session)):
    if _is_configured(session):
        raise _api_error(
            409,
            "ALREADY_CONFIGURED",
            "Local security is already configured. Unlock DevSLM to manage it.",
        )

    _validate_secret(body.mode, body.secret, body.confirmSecret)

    user = _get_local_user(session)
    if user is None:
        user = User(
            email=_LOCAL_USER_EMAIL,
            name=_LOCAL_USER_NAME,
            password_hash=hash_password(body.secret),
        )
    else:
        user.password_hash = hash_password(body.secret)
        if not user.name:
            user.name = _LOCAL_USER_NAME
    session.add(user)
    session.commit()
    session.refresh(user)

    recovery_key = generate_recovery_key()
    now_iso = _now_iso()
    _set_setting(session, KEY_AUTH_CONFIGURED, "true")
    _set_setting(session, KEY_AUTH_MODE, body.mode)
    _set_setting(session, KEY_ONBOARDING_COMPLETED, "false")
    _set_setting(session, KEY_RECOVERY_HASH, hash_password(normalize_recovery_key(recovery_key)))
    _set_setting(session, KEY_RECOVERY_CREATED_AT, now_iso)
    _set_setting(session, KEY_AUTH_UPDATED_AT, now_iso)
    _bump_auth_epoch(session)
    session.commit()

    _reset_failed_attempts()
    audit.log("local_setup", user.email, "auth", {"mode": body.mode})

    return {
        "token": create_token(user, session),
        "user": _user_payload(user, session),
        "authMode": body.mode,
        "recoveryKey": recovery_key,
        "onboardingCompleted": False,
    }


class UnlockBody(BaseModel):
    secret: str


@router.post("/unlock")
def unlock(body: UnlockBody, session: Session = Depends(get_session)):
    _check_lockout()

    if not _is_configured(session):
        raise _api_error(
            409,
            "SETUP_REQUIRED",
            "No local password or PIN is configured yet. Complete onboarding first.",
        )

    user = _get_local_user(session)
    if user is None or not verify_password(body.secret, user.password_hash):
        _record_failed_attempt()
        audit.log("unlock_failed", user.email if user else _LOCAL_USER_EMAIL, "auth", {})
        mode = _current_auth_mode(session) or "password"
        label = "PIN" if mode == "pin" else "password"
        raise _api_error(401, "BAD_CREDENTIALS", f"Incorrect {label}. Please try again.")

    if not user.password_hash.startswith(("$2a$", "$2b$", "$2y$")):
        user.password_hash = hash_password(body.secret)
        session.add(user)
        session.commit()

    _reset_failed_attempts()
    audit.log("unlock", user.email, "auth", {"mode": _current_auth_mode(session)})

    return {
        "token": create_token(user, session),
        "user": _user_payload(user, session),
        "authMode": _current_auth_mode(session),
        "onboardingCompleted": _onboarding_completed(session),
    }


class ResetWithRecoveryBody(BaseModel):
    recoveryKey: str
    mode: AuthMode = "password"
    newSecret: str
    confirmSecret: str


@router.post("/reset-with-recovery")
def reset_with_recovery(body: ResetWithRecoveryBody, session: Session = Depends(get_session)):
    _check_lockout()

    if not _is_configured(session):
        raise _api_error(409, "SETUP_REQUIRED", "Local security is not configured yet.")

    stored_recovery = _get_setting(session, KEY_RECOVERY_HASH)
    if not stored_recovery:
        raise _api_error(
            400,
            "NO_RECOVERY_KEY",
            "No recovery key is configured. Use local security reset instead.",
        )

    normalized = normalize_recovery_key(body.recoveryKey)
    if not normalized or not verify_password(normalized, stored_recovery):
        _record_failed_attempt()
        audit.log("recovery_failed", _LOCAL_USER_EMAIL, "auth", {})
        raise _api_error(401, "INVALID_RECOVERY_KEY", "Recovery key is incorrect.")

    _validate_secret(body.mode, body.newSecret, body.confirmSecret)

    user = _get_local_user(session)
    if user is None:
        raise _api_error(409, "SETUP_REQUIRED", "Local account not found.")

    user.password_hash = hash_password(body.newSecret)
    session.add(user)

    new_recovery_key = generate_recovery_key()
    now_iso = _now_iso()
    _set_setting(session, KEY_AUTH_MODE, body.mode)
    _set_setting(session, KEY_RECOVERY_HASH, hash_password(normalize_recovery_key(new_recovery_key)))
    _set_setting(session, KEY_RECOVERY_CREATED_AT, now_iso)
    _set_setting(session, KEY_AUTH_UPDATED_AT, now_iso)
    _bump_auth_epoch(session)
    session.commit()

    _reset_failed_attempts()
    audit.log("credential_reset_recovery", user.email, "auth", {"mode": body.mode})

    return {
        "token": create_token(user, session),
        "user": _user_payload(user, session),
        "authMode": body.mode,
        "recoveryKey": new_recovery_key,
        "onboardingCompleted": _onboarding_completed(session),
    }


class ResetLocalBody(BaseModel):
    confirm: str


@router.post("/reset-local")
def reset_local_security(body: ResetLocalBody, session: Session = Depends(get_session)):
    """Destructive local reset when both password/PIN and recovery key are lost.

    Clears local authentication credentials and encrypted GitHub secrets so
    nobody without the password can inherit stored tokens, then returns the app
    to first-launch onboarding.
    """
    if body.confirm.strip() != "RESET":
        raise _api_error(400, "CONFIRMATION_REQUIRED", 'Type "RESET" to confirm local security reset.')

    github_secrets.clear_github_connection(session)
    github_secrets.load_runtime_secrets()

    user = _get_local_user(session)
    if user is not None:
        user.password_hash = ""
        session.add(user)

    for key in (
        KEY_AUTH_CONFIGURED,
        KEY_AUTH_MODE,
        KEY_ONBOARDING_COMPLETED,
        KEY_RECOVERY_HASH,
        KEY_RECOVERY_CREATED_AT,
        KEY_AUTH_UPDATED_AT,
    ):
        _delete_setting(session, key)

    _bump_auth_epoch(session)
    session.commit()
    _reset_failed_attempts()
    audit.log("local_security_reset", _LOCAL_USER_EMAIL, "auth", {})

    return {"ok": True, "setupRequired": True, "onboardingCompleted": False}


# --- Authenticated session & settings endpoints -------------------------------------


@router.get("/me")
def me(user: User = Depends(current_user), session: Session = Depends(get_session)):
    return _user_payload(user, session)


@router.post("/logout")
def logout():
    return {"ok": True}


@router.post("/complete-onboarding")
def complete_onboarding(
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    _set_setting(session, KEY_ONBOARDING_COMPLETED, "true")
    session.commit()
    audit.log("onboarding_completed", user.email, "auth", {})
    return {"ok": True, "onboardingCompleted": True}


@router.post("/restart-onboarding")
def restart_onboarding(
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    _set_setting(session, KEY_ONBOARDING_COMPLETED, "false")
    session.commit()
    audit.log("onboarding_restarted", user.email, "auth", {})
    return {"ok": True, "onboardingCompleted": False}


class ChangePasswordBody(BaseModel):
    currentPassword: str
    newPassword: str
    mode: AuthMode | None = None


@router.post("/change-password")
def change_password(
    body: ChangePasswordBody,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    if not verify_password(body.currentPassword, user.password_hash):
        raise _api_error(400, "CURRENT_PASSWORD_INCORRECT", "Current password or PIN is incorrect.")

    target_mode: AuthMode = body.mode or _current_auth_mode(session) or "password"
    _validate_secret(target_mode, body.newPassword)

    user.password_hash = hash_password(body.newPassword)
    session.add(user)
    _set_setting(session, KEY_AUTH_MODE, target_mode)
    _set_setting(session, KEY_AUTH_UPDATED_AT, _now_iso())
    _bump_auth_epoch(session)
    session.commit()

    audit.log("credential_change", user.email, "auth", {"mode": target_mode})
    return {
        "ok": True,
        "authMode": target_mode,
        "token": create_token(user, session),
        "user": _user_payload(user, session),
    }


class RegenerateRecoveryBody(BaseModel):
    currentPassword: str


@router.post("/regenerate-recovery-key")
def regenerate_recovery_key(
    body: RegenerateRecoveryBody,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    if not verify_password(body.currentPassword, user.password_hash):
        raise _api_error(400, "CURRENT_PASSWORD_INCORRECT", "Current password or PIN is incorrect.")

    recovery_key = generate_recovery_key()
    _set_setting(session, KEY_RECOVERY_HASH, hash_password(normalize_recovery_key(recovery_key)))
    _set_setting(session, KEY_RECOVERY_CREATED_AT, _now_iso())
    session.commit()

    audit.log("recovery_key_regenerated", user.email, "auth", {})
    return {"recoveryKey": recovery_key}

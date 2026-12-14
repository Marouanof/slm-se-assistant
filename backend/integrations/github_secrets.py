"""Runtime GitHub secrets connected from the Settings UI.

The admin can connect a GitHub PAT (and webhook secret) at runtime — no env
edit or rebuild needed. Values are Fernet-encrypted with a key derived from
``JWT_SECRET`` and stored in the ``Setting`` table alongside the safeguard
flags. On startup the decrypted values are pushed into
``integrations.github_app`` as runtime overrides; the environment variables
remain the fallback when nothing is stored here.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from sqlmodel import Session

from config import settings
from db.models import Setting
from db.session import engine

KEY_TOKEN = "github_token_enc"
KEY_WEBHOOK_SECRET = "github_webhook_secret_enc"
KEY_LOGIN = "github_login"
KEY_SCOPES = "github_scopes"
KEY_CONNECTED_AT = "github_connected_at"
KEY_LAST_SYNC = "github_last_sync"


def _fernet() -> Fernet:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"devslm-github-secrets-v1",
        iterations=600_000,
    )
    key = kdf.derive(settings.jwt_secret.encode())
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_value(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_value(ciphertext: str) -> str | None:
    """Decrypt, returning ``None`` when the value cannot be read (e.g. the
    JWT secret rotated since it was stored) instead of failing the request."""
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except (InvalidToken, ValueError):
        return None


def mask_token(token: str) -> str:
    if len(token) <= 8:
        return "••••••••"
    return f"{token[:4]}•••{token[-4:]}"


def get_setting(session: Session, key: str) -> str | None:
    row = session.get(Setting, key)
    return row.value if row is not None else None


def set_setting(session: Session, key: str, value: str) -> None:
    row = session.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=value)
    else:
        row.value = value
    session.add(row)


def stored_github_token(session: Session) -> str | None:
    enc = get_setting(session, KEY_TOKEN)
    return decrypt_value(enc) if enc else None


def stored_webhook_secret(session: Session) -> str | None:
    enc = get_setting(session, KEY_WEBHOOK_SECRET)
    return decrypt_value(enc) if enc else None


def save_github_connection(
    session: Session,
    *,
    token: str,
    login: str,
    scopes: list[str],
    webhook_secret: str | None = None,
) -> None:
    set_setting(session, KEY_TOKEN, encrypt_value(token))
    set_setting(session, KEY_LOGIN, login)
    set_setting(session, KEY_SCOPES, ",".join(scopes))
    set_setting(session, KEY_CONNECTED_AT, datetime.now(timezone.utc).isoformat())
    if webhook_secret:
        set_setting(session, KEY_WEBHOOK_SECRET, encrypt_value(webhook_secret))
    session.commit()


def clear_github_connection(session: Session) -> None:
    for key in (KEY_TOKEN, KEY_WEBHOOK_SECRET, KEY_LOGIN, KEY_SCOPES, KEY_CONNECTED_AT):
        row = session.get(Setting, key)
        if row is not None:
            session.delete(row)
    session.commit()


def load_runtime_secrets() -> None:
    """Push stored secrets into ``github_app``'s runtime overrides (startup
    and after connect/disconnect)."""
    from integrations import github_app

    with Session(engine) as session:
        github_app.set_runtime_github_token(stored_github_token(session))
        github_app.set_runtime_webhook_secret(stored_webhook_secret(session))

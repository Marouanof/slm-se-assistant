"""Settings: runtime GitHub connection (no env edit / rebuild needed) and
system/Inference status for the Settings screen.

The stored token is encrypted at rest (see integrations/github_secrets.py),
never returned to the client — only masked status metadata. When nothing is
stored, the ``GITHUB_TOKEN`` env var remains the fallback source.
"""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from api.auth import current_user
from config import settings
from db.models import User
from db.session import get_session
from integrations import github_app, github_secrets
from security import audit

router = APIRouter(prefix="/api/settings", tags=["settings"])


async def _status(session: Session) -> dict:
    webhooks_stored = github_secrets.stored_webhook_secret(session)
    webhook_source = "settings" if webhooks_stored else ("env" if settings.github_webhook_secret else "none")

    token = github_secrets.stored_github_token(session)
    if token:
        scopes_raw = github_secrets.get_setting(session, github_secrets.KEY_SCOPES) or ""
        return {
            "connected": True,
            "source": "settings",
            "login": github_secrets.get_setting(session, github_secrets.KEY_LOGIN) or None,
            "scopes": [s for s in scopes_raw.split(",") if s],
            "maskedToken": github_secrets.mask_token(token),
            "connectedAt": github_secrets.get_setting(session, github_secrets.KEY_CONNECTED_AT),
            "lastSyncAt": github_secrets.get_setting(session, github_secrets.KEY_LAST_SYNC),
            "webhookSecretConfigured": webhook_source != "none",
            "webhookSecretSource": webhook_source,
        }

    if settings.github_token:
        login = None
        scopes: list[str] = []
        try:
            info = await github_app.validate_token(settings.github_token)
            login, scopes = info["login"], info["scopes"]
        except Exception:
            pass  # status stays honest-but-partial; GitHub errors surface on sync
        return {
            "connected": True,
            "source": "env",
            "login": login,
            "scopes": scopes,
            "maskedToken": github_secrets.mask_token(settings.github_token),
            "connectedAt": None,
            "lastSyncAt": github_secrets.get_setting(session, github_secrets.KEY_LAST_SYNC),
            "webhookSecretConfigured": webhook_source != "none",
            "webhookSecretSource": webhook_source,
        }

    return {
        "connected": False,
        "source": "none",
        "login": None,
        "scopes": [],
        "maskedToken": None,
        "connectedAt": None,
        "lastSyncAt": github_secrets.get_setting(session, github_secrets.KEY_LAST_SYNC),
        "webhookSecretConfigured": webhook_source != "none",
        "webhookSecretSource": webhook_source,
    }


@router.get("/github")
async def github_status(session: Session = Depends(get_session)):
    return await _status(session)


class ConnectBody(BaseModel):
    token: str
    webhookSecret: str | None = None


@router.post("/github/connect")
async def github_connect(
    body: ConnectBody,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    token = body.token.strip()
    if not token:
        raise HTTPException(
            status_code=400,
            detail={"error": {"code": "GITHUB_TOKEN_REQUIRED", "message": "Paste a GitHub personal access token."}},
        )
    try:
        info = await github_app.validate_token(token)
    except github_app.GitHubTokenInvalid:
        raise HTTPException(
            status_code=400,
            detail={"error": {"code": "GITHUB_TOKEN_INVALID", "message": "GitHub rejected this token. Check it was copied fully and has not expired."}},
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail={"error": {"code": "GITHUB_UNREACHABLE", "message": f"GitHub validation failed ({exc.response.status_code})"}},
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail={"error": {"code": "GITHUB_UNREACHABLE", "message": f"Could not reach GitHub: {exc}"}},
        )

    github_secrets.save_github_connection(
        session,
        token=token,
        login=info["login"],
        scopes=info["scopes"],
        webhook_secret=(body.webhookSecret or "").strip() or None,
    )
    github_secrets.load_runtime_secrets()
    audit.log("github_connect", user.email, "settings", {"login": info["login"], "scopes": info["scopes"]})
    return await _status(session)


@router.post("/github/disconnect")
async def github_disconnect(
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    github_secrets.clear_github_connection(session)
    github_secrets.load_runtime_secrets()
    audit.log("github_disconnect", user.email, "settings", {})
    return await _status(session)


@router.get("/system")
async def system_status(session: Session = Depends(get_session)):
    inference = {"reachable": False, "models": [], "defaultModel": settings.default_model}
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            resp = await client.get(f"{settings.llm_base_url}/v1/models")
            resp.raise_for_status()
            data = resp.json()
        models = [m.get("id") or m.get("name") for m in data.get("models", [])]
        inference = {
            "reachable": True,
            "models": [m for m in models if m],
            "defaultModel": settings.default_model,
        }
    except (httpx.HTTPError, ValueError):
        pass

    has_stored = github_secrets.stored_github_token(session) is not None
    return {
        "inference": inference,
        "github": {
            "connected": has_stored or bool(settings.github_token),
            "source": "settings" if has_stored else ("env" if settings.github_token else "none"),
        },
    }

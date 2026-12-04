"""Auth: seeded single-user login issuing a JWT. No registration by design."""

from __future__ import annotations

import base64
import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from config import settings
from db.models import User
from db.session import get_session
from security import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])

_ITERATIONS = 120_000  # legacy pbkdf2 cost, kept only to verify pre-existing hashes


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _verify_pbkdf2(password: str, stored: str) -> bool:
    """Legacy format `base64(salt)$base64(dk)` — still verified so old rows work."""
    try:
        salt_b64, dk_b64 = stored.split("$")
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), _ITERATIONS)
    return hmac.compare_digest(dk, base64.b64decode(dk_b64))


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            return bcrypt.checkpw(password.encode(), stored.encode())
        except ValueError:
            return False
    return _verify_pbkdf2(password, stored)


def create_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


class LoginBody(BaseModel):
    email: str
    password: str


def current_user(
    authorization: str = Header(default=""),
    session: Session = Depends(get_session),
) -> User:
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(status_code=401, detail={"error": {"code": "UNAUTHORIZED"}})
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail={"error": {"code": "INVALID_TOKEN"}})
    user = session.get(User, int(payload["sub"]))
    if user is None:
        raise HTTPException(status_code=401, detail={"error": {"code": "UNKNOWN_USER"}})
    return user


@router.post("/login")
def login(body: LoginBody, session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.email == body.email)).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail={"error": {"code": "BAD_CREDENTIALS"}})
    if not user.password_hash.startswith(("$2a$", "$2b$", "$2y$")):
        # Opportunistically upgrade a legacy hash to bcrypt on successful login.
        user.password_hash = hash_password(body.password)
        session.add(user)
        session.commit()
    audit.log("login", user.email, "auth", {"email": user.email})
    return {"token": create_token(user), "user": {"id": user.id, "email": user.email, "name": user.name}}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "name": user.name}


@router.post("/logout")
def logout():
    return {"ok": True}

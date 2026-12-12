"""Idempotent startup seed for production.

Only platform configuration is seeded:
  * the admin login user (from ADMIN_EMAIL / ADMIN_PASSWORD),
  * the six runtime safeguard flags,
  * the deployment environment rows (real health URLs from env).

Repository, pull-request, threat, trace, test, CI and evaluation data are never
seeded — they are created by real integrations at runtime.
"""

from __future__ import annotations

from sqlmodel import Session, select

from config import settings
from db.models import Environment, User
from db.session import engine
from security.flags import seed_flags


def _seed_admin() -> None:
    with Session(engine) as session:
        existing = session.exec(select(User).where(User.email == settings.admin_email)).first()
        if existing is not None:
            return
        # Lazy import keeps this module free of auth/password dependencies at import time.
        from api.auth import hash_password

        session.add(
            User(
                email=settings.admin_email,
                name="Administrator",
                password_hash=hash_password(settings.admin_password),
            )
        )
        session.commit()


def _seed_environments() -> None:
    configured = {
        "staging": settings.deploy_staging_url,
        "canary": settings.deploy_canary_url,
        "production": settings.deploy_production_url,
    }
    with Session(engine) as session:
        for name, url in configured.items():
            row = session.get(Environment, name)
            if row is None:
                session.add(Environment(name=name, url=url or ""))
            elif row.url != (url or ""):
                row.url = url or ""
                session.add(row)
        session.commit()


def seed_all() -> None:
    seed_flags()
    _seed_admin()
    _seed_environments()

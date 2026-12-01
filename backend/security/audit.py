"""Append-only audit log. Every tool call, filter hit and approval writes a row."""

from __future__ import annotations

import json

from sqlmodel import Session

from db.models import AuditLog
from db.session import engine


def log(action: str, agent_id: str = "", tool_name: str = "", detail="", user_id: str = "") -> None:
    if not isinstance(detail, str):
        detail = json.dumps(detail, default=str)
    with Session(engine) as session:
        session.add(AuditLog(action=action, agent_id=agent_id, tool_name=tool_name,
                             detail=detail, user_id=user_id))
        session.commit()

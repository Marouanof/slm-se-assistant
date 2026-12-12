"""Append-only audit log. Every tool call, filter hit and approval writes a row."""

from __future__ import annotations

import json

from sqlmodel import Session

from db.models import AuditLog, ThreatEvent
from db.session import engine


def log(action: str, agent_id: str = "", tool_name: str = "", detail="", user_id: str = "") -> None:
    if not isinstance(detail, str):
        detail = json.dumps(detail, default=str)
    with Session(engine) as session:
        session.add(AuditLog(action=action, agent_id=agent_id, tool_name=tool_name,
                             detail=detail, user_id=user_id))
        session.commit()


def record_threat(category: str, severity: str, detector: str, detail: str,
                  raw_input: str = "", action: str = "", agent_id: str = "") -> None:
    """Write a row to the live threat feed (Security screen reads this table)."""
    with Session(engine) as session:
        session.add(ThreatEvent(category=category, severity=severity, detector=detector,
                                detail=detail, raw_input=raw_input, action=action or category,
                                agent_id=agent_id))
        session.commit()

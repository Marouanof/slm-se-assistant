"""Human-in-the-loop approvals for destructive tools.

Creates an Approval row and (optionally) blocks until it is resolved or times out.
"""

from __future__ import annotations

import asyncio
import json
import time

from sqlmodel import Session

from db.models import Approval
from db.session import engine


def create(agent_id: str, tool_name: str, payload: dict) -> Approval:
    row = Approval(agent_id=agent_id, tool_name=tool_name, payload=json.dumps(payload, default=str))
    with Session(engine) as session:
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def get(approval_id: int) -> Approval | None:
    with Session(engine) as session:
        return session.get(Approval, approval_id)


def resolve(approval_id: int, status: str, resolved_by: str = "alex@devslm.app") -> Approval | None:
    with Session(engine) as session:
        row = session.get(Approval, approval_id)
        if row is None:
            return None
        row.status = status
        row.resolved_by = resolved_by
        from db.models import utcnow

        row.resolved_at = utcnow()
        session.add(row)
        session.commit()
        session.refresh(row)
        return row


async def wait_for_resolution(approval_id: int, timeout: int = 300) -> Approval | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        row = get(approval_id)
        if row and row.status != "pending":
            return row
        await asyncio.sleep(0.5)
    return resolve(approval_id, "timeout")

"""The secure tool-call pipeline.

Every agent tool call flows through:
  input_filter -> allowlist -> approval (if destructive) -> sandbox ->
  output_filter -> audit

Each stage is gated by its runtime safeguard flag (security/flags.py), which is
what makes the six toggles on the Security screen observable.
"""

from __future__ import annotations

import json

from fastapi import HTTPException

from security import allowlist, approval, audit, input_filter, output_filter, sandbox
from security.flags import get_flag


async def secure_tool_call(
    agent_id: str, tool_name: str, payload: dict, user_id: str = "", wait_timeout: float = 300.0
) -> dict:
    # 1. input filter
    if get_flag("input_validation"):
        threats = input_filter.scan(json.dumps(payload, default=str))
        if threats:
            first = threats[0]
            audit.log("input_blocked", agent_id, tool_name, threats, user_id)
            audit.record_threat("input_blocked", first.get("severity", "warning"),
                                first.get("detector", ""),
                                f"Blocked malicious input on {tool_name}",
                                raw_input=first.get("snippet", ""), agent_id=agent_id)
            raise HTTPException(400, detail={"error": {"code": "INPUT_BLOCKED", "threats": threats}})

    # 2. allowlist
    if get_flag("tool_allowlist") and not allowlist.is_allowed(agent_id, tool_name):
        audit.log("tool_blocked", agent_id, tool_name, payload, user_id)
        audit.record_threat("tool_blocked", "warning", "allowlist",
                            f"Tool {tool_name} not allowed for {agent_id}",
                            raw_input=json.dumps(payload, default=str), agent_id=agent_id)
        raise HTTPException(403, detail={"error": {"code": "TOOL_BLOCKED"}})

    # 3. human-in-the-loop for destructive tools
    if get_flag("human_in_loop") and allowlist.is_destructive(tool_name):
        record = approval.create(agent_id, tool_name, payload)
        audit.log("approval_created", agent_id, tool_name, {"approval": record.id}, user_id)
        if wait_timeout <= 0:
            # Caller wants the gate to answer immediately (the Security demo): the
            # approval stays pending for a human to resolve on the Security screen.
            raise HTTPException(
                409,
                detail={"error": {"code": "APPROVAL_REQUIRED", "approvalId": record.id, "tool": tool_name}},
            )
        resolved = await approval.wait_for_resolution(record.id, timeout=wait_timeout)
        if resolved and resolved.status != "approved":
            raise HTTPException(
                403,
                detail={"error": {"code": "APPROVAL_DENIED", "status": resolved.status, "approvalId": record.id}},
            )

    # 4. sandbox execution
    if get_flag("sandbox_execution"):
        result = await sandbox.run(tool_name, payload)
    else:
        result = {"tool": tool_name, "ok": True, "sandboxed": False, "warning": "sandbox disabled"}

    # 5. output filter
    if get_flag("output_filter"):
        dumped = json.dumps(result, default=str)
        secrets = output_filter.find_secrets(dumped)
        result = json.loads(output_filter.redact(dumped))
        if secrets:
            first = secrets[0]
            audit.log("secret_detected", agent_id, tool_name, secrets, user_id)
            audit.record_threat("output_redacted", first.get("severity", "critical"),
                                first.get("type", ""),
                                f"Secret {first.get('type')} redacted from {tool_name} output",
                                raw_input=first.get("snippet", ""), agent_id=agent_id)

    # 6. audit
    if get_flag("audit_logging"):
        audit.log("tool_success", agent_id, tool_name, {"result": "ok"}, user_id)

    return result

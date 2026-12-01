"""Agent routes: registry, status polling, MCP tools and the streaming chat proxy."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select
from sse_starlette.sse import EventSourceResponse

from agents import graph as agent_graph
from agents.graph import AGENTS_BY_ID, AGENTS
from agents.llm_client import stream_chat
from db.models import AgentRun
from db.session import get_session
from llmops import tracing
from security import audit, input_filter
from security import allowlist as allowlist_mod
from security.flags import get_flag

router = APIRouter(prefix="/api/agents", tags=["agents"])


class Message(BaseModel):
    role: str
    content: str


class ChatBody(BaseModel):
    threadId: str = "default"
    messages: list[Message] = []
    model: str = "qwen-7b-lora"


class WorkflowBody(BaseModel):
    repo: str
    pr: int


@router.get("")
def list_agents():
    return [agent_graph.agent_public(a) for a in AGENTS]


@router.get("/status")
def status(session: Session = Depends(get_session)):
    """Per-agent status derived from the most recent `AgentRun` row."""
    runs = session.exec(select(AgentRun).order_by(AgentRun.updated_at.desc())).all()
    latest: dict[str, AgentRun] = {}
    for run in runs:
        latest.setdefault(run.agent_id, run)

    out = []
    for agent in AGENTS:
        run = latest.get(agent["id"])
        state = "running" if run and run.status == "running" else "idle"
        out.append({
            "id": agent["id"],
            "status": state,
            "lastSeen": run.updated_at.isoformat() if run else None,
        })
    return out


@router.post("/workflow/run")
async def workflow_run(body: WorkflowBody):
    async def gen():
        async for event in agent_graph.run_workflow(body.repo, body.pr):
            yield {"data": json.dumps(event)}
        yield {"data": "[DONE]"}

    return EventSourceResponse(gen())


@router.get("/{agent_id}/tools")
def agent_tools(agent_id: str):
    if agent_id not in AGENTS_BY_ID:
        raise HTTPException(status_code=404, detail={"error": {"code": "AGENT_NOT_FOUND"}})
    return {"agentId": agent_id, "allowlist": allowlist_mod.tools_for(agent_id)}


@router.post("/{agent_id}/chat")
async def chat(agent_id: str, body: ChatBody):
    agent = AGENTS_BY_ID.get(agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "AGENT_NOT_FOUND"}})

    user_text = body.messages[-1].content if body.messages else ""
    threats = input_filter.scan(user_text) if get_flag("input_validation") else []

    messages = [{"role": "system", "content": agent["system_prompt"]}]
    messages += [{"role": m.role, "content": m.content} for m in body.messages]

    async def gen():
        if threats:
            audit.log("input_blocked", agent_id, "chat", threats)
            yield {"data": json.dumps({"blocked": True, "threats": threats})}
            yield {"data": "[DONE]"}
            return

        text_parts: list[str] = []
        usage: dict = {}
        async for kind, value in stream_chat(messages, model=body.model):
            if kind == "token":
                text_parts.append(value)
                yield {"data": json.dumps({"delta": value})}
            else:
                usage = value
        if get_flag("audit_logging"):
            audit.log("chat", agent_id, "chat", {"thread": body.threadId})
        tracing.record(body.model, body.threadId, user_text, "".join(text_parts), usage)
        yield {"data": json.dumps({"usage": usage})}
        yield {"data": "[DONE]"}

    return EventSourceResponse(gen())

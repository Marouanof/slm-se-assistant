"""Target module exercised by the generated suites inside the sandbox.

This mirrors the `/users` endpoint the test generator writes assertions against.
It lives only inside the sandbox image — the host app is never imported here.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query

app = FastAPI(title="devslm-sandbox-target")

_EMAILS = ["a@b.com", "c@d.com", "e@f.com"]


@app.get("/users")
def list_users(email: str | None = Query(default=None)):
    if email is not None:
        if any(ch in email for ch in ("'", "--", ";")):
            raise HTTPException(status_code=422, detail="invalid email")
        return [{"email": email}]
    return [{"email": e} for e in _EMAILS]

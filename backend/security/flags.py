"""Runtime safeguard flags backed by the Setting table.

The toggle endpoint writes here; middleware reads here per request. This is what
makes the six-toogle demo actually change backend behaviour.
"""

from __future__ import annotations

from sqlmodel import Session, select

from config import settings as app_settings
from db.models import Setting
from db.session import engine

FLAG_NAMES = [
    "input_validation",
    "output_filter",
    "sandbox_execution",
    "tool_allowlist",
    "human_in_loop",
    "audit_logging",
]

_DEFAULTS = {name: getattr(app_settings, name) for name in FLAG_NAMES}


def seed_flags() -> None:
    with Session(engine) as session:
        for name, value in _DEFAULTS.items():
            if not session.get(Setting, name):
                session.add(Setting(key=name, value="1" if value else "0"))
        session.commit()


def get_flag(name: str) -> bool:
    with Session(engine) as session:
        row = session.get(Setting, name)
    if row is None:
        return bool(_DEFAULTS.get(name, True))
    return row.value == "1"


def set_flag(name: str, value: bool) -> bool:
    with Session(engine) as session:
        row = session.get(Setting, name)
        if row is None:
            row = Setting(key=name, value="1" if value else "0")
        else:
            row.value = "1" if value else "0"
        session.add(row)
        session.commit()
    return value


def all_flags() -> dict[str, bool]:
    return {name: get_flag(name) for name in FLAG_NAMES}

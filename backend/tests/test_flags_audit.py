"""Tests for the safeguard flags and the append-only audit / threat tables."""

from __future__ import annotations

from sqlmodel import Session, select

from db.models import AuditLog, ThreatEvent
from db.session import engine
from security import audit
from security.flags import FLAG_NAMES, all_flags, get_flag, set_flag


def test_flag_roundtrip(client):
    set_flag("input_validation", False)
    assert get_flag("input_validation") is False
    set_flag("input_validation", True)
    assert get_flag("input_validation") is True


def test_get_flag_defaults_when_missing(client):
    # An unknown flag falls back to the configured default (True).
    assert get_flag("totally_unknown_flag") is True


def test_all_flags_shape(client):
    flags = all_flags()
    assert set(flags) == set(FLAG_NAMES)
    assert all(isinstance(v, bool) for v in flags.values())


def test_audit_log_and_threat_rows(client):
    audit.log("unit_test_action", "tester", "tool", {"k": "v"})
    audit.record_threat("input_blocked", "warning", "unit-detector", "unit detail",
                        raw_input="x", agent_id="tester")
    with Session(engine) as session:
        logged = session.exec(select(AuditLog).where(AuditLog.action == "unit_test_action")).first()
        threat = session.exec(select(ThreatEvent).where(ThreatEvent.detector == "unit-detector")).first()
    assert logged is not None
    assert threat is not None
    assert threat.action == "input_blocked"


def test_audit_log_serialises_non_string_detail(client):
    audit.log("unit_serialise", "tester", "tool", ["a", "b"])
    with Session(engine) as session:
        row = session.exec(select(AuditLog).where(AuditLog.action == "unit_serialise")).first()
    assert row is not None
    assert '["a", "b"]' == row.detail

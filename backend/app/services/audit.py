"""Tamper-evident audit trail: each event hashes the previous one (SRS 10.6)."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AuditEvent

GENESIS = "0" * 64


def _digest(prev: str, actor: str, action: str, etype: str, eid: str, reason: str | None, detail: dict[str, Any]) -> str:
    blob = json.dumps([prev, actor, action, etype, eid, reason, detail], sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


def add_audit(
    db: Session, actor: str, action: str, entity_type: str, entity_id: str,
    reason: str | None = None, detail: dict[str, Any] | None = None,
) -> AuditEvent:
    detail = detail or {}
    last = db.execute(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(1)).scalar_one_or_none()
    prev = last.hash if last else GENESIS
    ev = AuditEvent(
        actor=actor, action=action, entity_type=entity_type, entity_id=entity_id, reason=reason,
        detail=detail, prev_hash=prev, hash=_digest(prev, actor, action, entity_type, entity_id, reason, detail),
    )
    db.add(ev)
    db.flush()
    return ev


def verify_chain(db: Session) -> dict[str, Any]:
    prev = GENESIS
    count = 0
    for ev in db.execute(select(AuditEvent).order_by(AuditEvent.id)).scalars():
        expected = _digest(prev, ev.actor, ev.action, ev.entity_type, ev.entity_id, ev.reason, ev.detail)
        if ev.prev_hash != prev or ev.hash != expected:
            return {"ok": False, "broken_at": ev.id, "checked": count}
        prev = ev.hash
        count += 1
    return {"ok": True, "checked": count}

"""Hash-chained audit trail: append + verify helpers.

Each :class:`AuditLog` row commits to the previous row's ``entry_hash`` via a
SHA-256 digest over ``(prev_hash, ts, entity_type, entity_id, action, actor,
detail)``. Editing or deleting any row therefore breaks verification of every
subsequent row, which is what lets the UI call the trail *tamper-evident*.
"""

from __future__ import annotations

import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AuditLog, utcnow

GENESIS_HASH = "0" * 64


def _digest(prev_hash: str, entry: AuditLog) -> str:
    """SHA-256 over the entry's committed fields and its predecessor's hash."""
    payload = "|".join(
        [
            prev_hash or GENESIS_HASH,
            entry.ts.isoformat() if entry.ts else "",
            entry.entity_type or "",
            entry.entity_id or "",
            entry.action or "",
            entry.actor or "",
            json.dumps(entry.detail or {}, sort_keys=True, default=str),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _last_entry(db: Session) -> AuditLog | None:
    return db.scalar(
        select(AuditLog).order_by(AuditLog.ts.desc(), AuditLog.id.desc()).limit(1)
    )


def record(
    db: Session,
    *,
    entity_type: str,
    entity_id: str,
    action: str,
    actor: str | None = None,
    detail: dict | None = None,
) -> AuditLog:
    """Append a hash-chained audit entry to the session (caller commits)."""
    last = _last_entry(db)
    prev_hash = (last.entry_hash if last is not None else None) or GENESIS_HASH
    entry = AuditLog(
        id=uuid.uuid4().hex,
        ts=utcnow(),
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        actor=actor,
        detail=detail or {},
        prev_hash=prev_hash,
    )
    entry.entry_hash = _digest(prev_hash, entry)
    db.add(entry)
    return entry


def verify_chain(db: Session) -> dict:
    """Walk the chain and report whether every link is intact."""
    rows = list(
        db.scalars(select(AuditLog).order_by(AuditLog.ts.asc(), AuditLog.id.asc())).all()
    )
    prev = GENESIS_HASH
    broken: list[str] = []
    for row in rows:
        if (row.prev_hash or GENESIS_HASH) != prev:
            broken.append(row.id)
        elif row.entry_hash != _digest(row.prev_hash or GENESIS_HASH, row):
            broken.append(row.id)
        prev = row.entry_hash or prev
    return {
        "ok": not broken,
        "total": len(rows),
        "broken": len(broken),
        "broken_ids": broken[:20],
    }


def backfill_chain(db: Session) -> int:
    """Assign hashes to any legacy rows lacking them, in chronological order."""
    rows = list(
        db.scalars(select(AuditLog).order_by(AuditLog.ts.asc(), AuditLog.id.asc())).all()
    )
    prev = GENESIS_HASH
    updated = 0
    for row in rows:
        expected_prev = prev
        expected_hash = _digest(expected_prev, row)
        if row.prev_hash != expected_prev or row.entry_hash != expected_hash:
            row.prev_hash = expected_prev
            row.entry_hash = expected_hash
            updated += 1
        prev = expected_hash
    if updated:
        db.commit()
    return updated

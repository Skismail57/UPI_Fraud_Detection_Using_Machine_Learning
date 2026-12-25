"""Audit-trail endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditLog
from ..schemas import AuditOut, AuditVerifyOut
from ..services.audit import verify_chain

router = APIRouter(tags=["audit"])


@router.get("/audit", response_model=list[AuditOut])
def list_audit(
    limit: int = Query(default=100, ge=1, le=500),
    entity_type: str | None = Query(default=None),
    action: str | None = Query(default=None),
    actor: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    """List audit-log entries, newest first, with optional filters."""
    stmt = select(AuditLog).order_by(AuditLog.ts.desc()).limit(limit)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if actor:
        stmt = stmt.where(AuditLog.actor == actor)
    return list(db.scalars(stmt).all())


@router.get("/audit/verify", response_model=AuditVerifyOut)
def verify_audit(db: Session = Depends(get_db)) -> AuditVerifyOut:
    """Recompute the hash chain and report whether the trail is intact."""
    return AuditVerifyOut(**verify_chain(db))

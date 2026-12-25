"""Alert endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Alert
from ..schemas import AlertOut
from ..services.audit import record

router = APIRouter(tags=["alerts"])


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(
    acknowledged: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[Alert]:
    """List alerts, newest first."""
    stmt = select(Alert).order_by(Alert.ts.desc()).limit(limit)
    if acknowledged is not None:
        stmt = stmt.where(Alert.acknowledged.is_(acknowledged))
    return list(db.scalars(stmt).all())


@router.post("/alerts/{alert_id}/ack", response_model=AlertOut)
def acknowledge_alert(
    alert_id: str,
    actor: str = Query(default="analyst"),
    db: Session = Depends(get_db),
) -> Alert:
    """Acknowledge an alert and record an audit-trail entry."""
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.acknowledged = True
    record(
        db,
        entity_type="alert",
        entity_id=alert.id,
        action="acknowledge",
        actor=actor,
        detail={"severity": alert.severity},
    )
    db.commit()
    db.refresh(alert)
    return alert

"""Threat-intelligence endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ThreatIndicator, utcnow
from ..schemas import (
    ThreatCreate,
    ThreatListOut,
    ThreatOut,
    ThreatSummary,
    ThreatUpdate,
)
from ..security import require_admin
from ..services.audit import record
from ..services.threats import INDICATOR_TYPES, count_hits

router = APIRouter(tags=["threats"])


def _to_out(db: Session, indicator: ThreatIndicator) -> ThreatOut:
    """Serialize an indicator together with its transaction hit count."""
    return ThreatOut(
        id=indicator.id,
        type=indicator.type,
        value=indicator.value,
        risk=indicator.risk,
        source=indicator.source,
        first_seen=indicator.first_seen,
        last_seen=indicator.last_seen,
        hits=count_hits(db, indicator),
        active=indicator.active,
    )


@router.get("/threats", response_model=ThreatListOut)
def list_threats(
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> ThreatListOut:
    """List threat indicators (newest risk first) with an aggregate summary."""
    all_indicators = list(db.scalars(select(ThreatIndicator).order_by(ThreatIndicator.risk.desc())).all())
    rows = [_to_out(db, indicator) for indicator in all_indicators[:limit]]

    types: dict[str, int] = {}
    for indicator in all_indicators:
        types[indicator.type] = types.get(indicator.type, 0) + 1

    summary = ThreatSummary(
        total=len(all_indicators),
        active=sum(1 for i in all_indicators if i.active),
        high_risk=sum(1 for i in all_indicators if i.risk >= 0.7),
        total_hits=sum(row.hits for row in rows),
        types=types,
    )
    return ThreatListOut(indicators=rows, summary=summary)


@router.post(
    "/threats",
    response_model=ThreatOut,
    status_code=201,
    dependencies=[Depends(require_admin)],
)
def create_threat(payload: ThreatCreate, db: Session = Depends(get_db)) -> ThreatOut:
    """Register a new threat indicator."""
    if payload.type not in INDICATOR_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"type must be one of {sorted(INDICATOR_TYPES)}",
        )
    now = utcnow()
    indicator = ThreatIndicator(
        id=uuid.uuid4().hex,
        type=payload.type,
        value=payload.value,
        risk=float(payload.risk),
        source=payload.source,
        first_seen=now,
        last_seen=now,
        active=True,
    )
    db.add(indicator)
    record(
        db,
        entity_type="threat",
        entity_id=indicator.id,
        action="create",
        actor=payload.source,
        detail={"type": payload.type, "value": payload.value, "risk": float(payload.risk)},
    )
    db.commit()
    db.refresh(indicator)
    return _to_out(db, indicator)


@router.patch(
    "/threats/{threat_id}",
    response_model=ThreatOut,
    dependencies=[Depends(require_admin)],
)
def update_threat(
    threat_id: str,
    payload: ThreatUpdate,
    actor: str = Query(default="analyst"),
    db: Session = Depends(get_db),
) -> ThreatOut:
    """Toggle an indicator's active flag and/or risk, recording an audit entry."""
    indicator = db.get(ThreatIndicator, threat_id)
    if indicator is None:
        raise HTTPException(status_code=404, detail="Threat indicator not found")

    changes: dict = {}
    if payload.active is not None:
        indicator.active = payload.active
        changes["active"] = payload.active
    if payload.risk is not None:
        indicator.risk = float(payload.risk)
        changes["risk"] = float(payload.risk)
    indicator.last_seen = utcnow()

    record(
        db,
        entity_type="threat",
        entity_id=indicator.id,
        action="update",
        actor=actor,
        detail=changes,
    )
    db.commit()
    db.refresh(indicator)
    return _to_out(db, indicator)

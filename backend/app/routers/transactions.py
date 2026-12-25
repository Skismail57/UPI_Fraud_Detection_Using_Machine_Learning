"""Transaction ingest and query endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..ml.scorer import analyze_transaction
from ..models import Transaction, utcnow
from ..schemas import IngestRequest, TransactionDetail, TransactionSummary
from ..services.audit import record
from ..services.rules import build_alert_for_transaction, get_enabled_rules
from ..services.threats import active_indicators
from ..timeutil import ist_hour
import uuid

router = APIRouter(tags=["transactions"])


@router.post("/transactions/ingest", response_model=TransactionDetail, status_code=201)
async def ingest_transaction(
    payload: IngestRequest, request: Request, db: Session = Depends(get_db)
) -> Transaction:
    """Score, persist and broadcast a single transaction."""
    state = request.app.state
    data = payload.model_dump()
    data["ts"] = utcnow()
    # Hour-of-day is stored in IST (the fraud desk's timezone) while ts stays
    # UTC. Deriving it from the authoritative timestamp here keeps the night
    # rule and the hour-of-day chart consistent regardless of the caller's
    # clock (the browser sends its own local hour).
    data["hour"] = ist_hour(data["ts"])

    rules = get_enabled_rules(db)
    indicators = active_indicators(db)
    analysis = analyze_transaction(state.registry, state.settings, rules, data, indicators)
    row = Transaction.from_analysis(data, analysis)
    db.add(row)

    alert = build_alert_for_transaction(row)
    if alert is not None:
        db.add(alert)

    record(
        db,
        entity_type="transaction",
        entity_id=row.id,
        action="ingest",
        actor=payload.upi_id,
        detail={"decision": row.decision, "risk_score": row.risk_score},
    )
    db.commit()
    db.refresh(row)

    payload_out = TransactionDetail.model_validate(row).model_dump(mode="json")
    await state.manager.broadcast({"type": "transaction", "data": payload_out})
    return row


@router.get("/transactions", response_model=list[TransactionSummary])
def list_transactions(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    decision: str | None = Query(default=None),
    min_risk: float | None = Query(default=None, ge=0, le=1),
    merchant: str | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[Transaction]:
    """List persisted transactions with optional filters."""
    stmt = select(Transaction).order_by(Transaction.ts.desc())
    if decision:
        stmt = stmt.where(Transaction.decision == decision.upper())
    if min_risk is not None:
        stmt = stmt.where(Transaction.risk_score >= min_risk)
    if merchant:
        stmt = stmt.where(Transaction.merchant == merchant)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                Transaction.id.like(like),
                Transaction.upi_id.like(like),
                Transaction.merchant.like(like),
                Transaction.location.like(like),
                Transaction.device_id.like(like),
            )
        )
    stmt = stmt.limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


@router.get("/transactions/{transaction_id}", response_model=TransactionDetail)
def get_transaction(transaction_id: str, db: Session = Depends(get_db)) -> Transaction:
    """Fetch a single transaction including its explanation waterfall."""
    row = db.get(Transaction, transaction_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return row
